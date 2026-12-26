#!/usr/bin/env bash
# System agent on the Jetson: readings for the System page, and restart / shut down / restart the model when the
# Pi asks with a signed request. Runs ON THE JETSON; sys-install.sh (WSL) copies it to ~/sys with sysagent.py and
# the shared secret, then runs it over ssh -t through the Pi. Safe to re-run.
#   bash ~/sys/sys-jetson-setup.sh          install or update
#   bash ~/sys/sys-jetson-setup.sh --off    stop the agent (the System page then shows the Jetson as not answering)
# Pieces:
#   alx-sysagent.service  user 'alxsys', port 8098, Python standard library only
#   alx-sys-fw.service    nftables table alx_sys: port 8098 only from the Pi (10.43.0.1) and the Jetson itself
#   sudo rules            /etc/sudoers.d/alx-sys: reboot, poweroff, restart llama.service only
#   secret                /etc/alexandria/sys-secret (root:alxsys 640), the same file as on the Pi
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/local/lib/alexandria/sys
FW=/etc/alexandria/alx-sys.nft
PI=10.43.0.1
PORT=8098

if [ "${1:-}" = "--off" ]; then
    sudo systemctl disable --now alx-sysagent.service; echo "  alx-sysagent stopped"; exit 0
fi
sudo -v || { echo "STOP: sudo needs your password; run this with ssh -t"; exit 1; }
[ -f "$SRC/sysagent.py" ] || { echo "STOP: sysagent.py isn't beside this script"; exit 1; }

echo "== 1. user and program"
id alxsys >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin alxsys
for g in video render; do getent group "$g" >/dev/null && sudo usermod -aG "$g" alxsys; done
sudo install -D -m 755 "$SRC/sysagent.py" "$DEST/sysagent.py"

echo "== 2. shared secret"
sudo mkdir -p /etc/alexandria
if [ -f "$SRC/sys-secret.new" ]; then
    sudo install -o root -g alxsys -m 640 "$SRC/sys-secret.new" /etc/alexandria/sys-secret
    rm -f "$SRC/sys-secret.new"
    echo "  installed /etc/alexandria/sys-secret (the copy in ~/sys is removed)"
elif sudo test -f /etc/alexandria/sys-secret; then
    echo "  kept the existing secret"
else
    echo "  WARNING: no secret, so the Pi's buttons for the Jetson won't work (re-run sys-install.sh)"
fi

echo "== 3. sudo rules"
tmp=$(mktemp)
cat > "$tmp" <<'EOF'
# Alexandria system controls (sys-jetson-setup.sh). Only the Pi can ask, with the shared secret, after the PIN.
alxsys ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff, /usr/bin/systemctl restart llama.service
EOF
if sudo visudo -cf "$tmp" >/dev/null; then
    sudo install -o root -g root -m 440 "$tmp" /etc/sudoers.d/alx-sys; rm -f "$tmp"
else
    rm -f "$tmp"; echo "STOP: visudo rejected the rules"; exit 1
fi
chk=$(sudo -u alxsys sudo -n -l /usr/bin/systemctl reboot 2>&1 || true)
case "$chk" in */usr/bin/systemctl*) echo "  checked: alxsys may restart the Jetson (not run)";; *) echo "WRONG: the sudo rule doesn't apply: $chk"; exit 1;; esac

echo "== 4. firewall: port $PORT for the Pi only"
sudo tee "$FW" >/dev/null <<EOF
# Port $PORT (system agent) answers only the Pi ($PI) and the Jetson itself.
table inet alx_sys
delete table inet alx_sys
table inet alx_sys {
    chain input {
        type filter hook input priority -5; policy accept;
        tcp dport $PORT iif "lo" accept
        tcp dport $PORT ip saddr $PI accept
        tcp dport $PORT drop
    }
}
EOF
sudo tee /etc/systemd/system/alx-sys-fw.service >/dev/null <<EOF
[Unit]
Description=Alexandria: only the Pi may reach the system agent port
Before=alx-sysagent.service
After=nftables.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f $FW

[Install]
WantedBy=multi-user.target
EOF

echo "== 5. service"
sudo tee /etc/systemd/system/alx-sysagent.service >/dev/null <<EOF
[Unit]
Description=Alexandria system agent (readings and controls for the Pi)
After=network.target alx-sys-fw.service
Requires=alx-sys-fw.service

[Service]
User=alxsys
Group=alxsys
ExecStart=/usr/bin/python3 $DEST/sysagent.py
Restart=always
RestartSec=5
Nice=5
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable alx-sys-fw.service alx-sysagent.service >/dev/null 2>&1
sudo systemctl restart alx-sys-fw.service
rules=$(sudo nft list table inet alx_sys 2>&1 || true)
case "$rules" in *"saddr $PI"*) echo "  firewall: port $PORT open to $PI only" ;; *) echo "WRONG: the firewall table didn't load:"; echo "$rules"; exit 1 ;; esac
sudo systemctl restart alx-sysagent.service

echo "== 6. check"
out=""
for i in $(seq 1 15); do
    out=$(curl -s --max-time 8 http://127.0.0.1:$PORT/now || true)
    [ -n "$out" ] && break
    sleep 1
done
[ -n "$out" ] || { echo "WRONG: the agent isn't answering (journalctl -u alx-sysagent -n 30)"; exit 1; }
echo "$out" | python3 -c '
import json, sys
d = json.load(sys.stdin)
g = d.get("gpu") or {}
print("  CPU %s%%, GPU %s (%s), memory %s%%, power %s W, mode %s" % (d.get("cpu"), (str(g.get("pct")) + "%") if g else "not found", g.get("src", "-"),
      d.get("mem_pct"), d.get("watts"), d.get("power_mode")))
print("  temperatures: " + ", ".join("%s %s C" % kv for kv in sorted((d.get("temps") or {}).items())))
print("  model: %s, %s" % ((d.get("llama") or {}).get("model"), (d.get("llama") or {}).get("health")))
if not g: print("  note: no GPU load reading; send the output of: ls /sys/devices/platform/bus@0/ | grep -i gpu")
if d.get("watts") is None: print("  note: no power reading; send: grep . /sys/class/hwmon/hwmon*/name")'
echo "== done on the Jetson"
