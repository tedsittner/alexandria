#!/usr/bin/env bash
# System monitor and controls on the Pi (the Systems section on Home and the System page). Runs ON THE PI;
# sys-install.sh (WSL) copies it to ~/sys with sysd.py and the shared secret, then runs it with ssh -t.
#   bash ~/sys/sys-setup.sh              install or update (safe to re-run; history and the PIN are kept)
#   bash ~/sys/sys-setup.sh --set-pin    set or change the control PIN (asks twice)
#   bash ~/sys/sys-setup.sh --unlock     clear a lock after too many wrong PINs
#   bash ~/sys/sys-setup.sh --status     PIN state and the latest readings
#   bash ~/sys/sys-setup.sh --off        stop the service (the pages then show storage only); --on to start it
# Pieces:
#   alx-sys.service   user 'alxsys' (groups video for vcgencmd), 127.0.0.1:8097, Python standard library only
#   data              /srv/library/_system/sys (sys.sqlite: per-minute history 30 days, events, the PIN as scrypt)
#   sudo rules        /etc/sudoers.d/alx-sys: reboot, poweroff, restarting the listed library services, setting the clock
#   nginx             snippets/alx-sys.conf: /api/sys/ -> the service (passes X-Forwarded-Proto; actions need https)
#   secret            /etc/alexandria/sys-secret (root:alxsys 640), the same file as on the Jetson
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/local/lib/alexandria/sys
DATA=/srv/library/_system/sys
PORT=8097
UNITS="nginx kiwix pdfsearch ask llama weather post games"

as_sys() { sudo -u alxsys env SYS_DATA="$DATA" python3 "$DEST/sysd.py" "$@"; }

case "${1:-}" in
    --set-pin) as_sys setpin; exit 0 ;;
    --unlock) as_sys unlock; exit 0 ;;
    --status)
        as_sys pinstatus
        curl -s --max-time 5 http://127.0.0.1/api/sys/now | python3 -c '
import json, sys
d = json.load(sys.stdin); p, j = d["pi"], d["jetson"]
print("  Pi: CPU %s%%, %s C, memory %s%%, supply %s V" % (p.get("cpu"), p.get("temp"), p.get("mem_pct"), (p.get("pmic") or {}).get("supply_v")))
print("  Jetson: " + ("CPU %s%%, GPU %s%%, %s W, model %s" % (j.get("cpu"), (j.get("gpu") or {}).get("pct"), j.get("watts"), (j.get("llama") or {}).get("health")) if j.get("ok") else "not answering"))
for w in d["warnings"]: print("  " + w["level"] + ": " + w["text"])' || echo "  the service isn't answering through nginx"
        exit 0 ;;
    --off) sudo systemctl disable --now alx-sys.service; echo "  alx-sys stopped (history kept in $DATA)"; exit 0 ;;
    --on) sudo systemctl enable --now alx-sys.service; echo "  alx-sys started"; exit 0 ;;
    "") ;;
    *) sed -n '2,16p' "$0"; exit 1 ;;
esac

sudo -v || { echo "STOP: sudo needs your password; run this with ssh -t"; exit 1; }
[ -d /srv/library/_system ] || { echo "STOP: /srv/library isn't mounted"; exit 1; }
for f in sysd.py set-clock.py; do [ -f "$SRC/$f" ] || { echo "STOP: $f isn't beside this script"; exit 1; }; done

echo "== 1. user and program"
id alxsys >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin alxsys
getent group video >/dev/null && sudo usermod -aG video alxsys
sudo install -D -m 755 "$SRC/sysd.py" "$DEST/sysd.py"
sudo install -m 755 -o root -g root "$SRC/set-clock.py" /usr/local/sbin/alx-set-clock
sudo install -d -o alxsys -g alxsys -m 700 "$DATA"
command -v iw >/dev/null || echo "  note: 'iw' isn't installed, so WiFi clients are counted from DHCP leases instead"
command -v vcgencmd >/dev/null || echo "  note: vcgencmd is missing, so throttling and supply voltage won't show"

echo "== 2. shared secret for the Jetson"
sudo mkdir -p /etc/alexandria
if [ -f "$SRC/sys-secret.new" ]; then
    sudo install -o root -g alxsys -m 640 "$SRC/sys-secret.new" /etc/alexandria/sys-secret
    rm -f "$SRC/sys-secret.new"
    echo "  installed /etc/alexandria/sys-secret (the copy in ~/sys is removed)"
elif sudo test -f /etc/alexandria/sys-secret; then
    echo "  kept the existing /etc/alexandria/sys-secret"
else
    echo "  WARNING: no secret: the Jetson's buttons won't work until sys-install.sh runs from WSL"
fi

echo "== 3. sudo rules (only these commands, nothing else)"
tmp=$(mktemp)
{
    echo "# Alexandria system controls (sys-setup.sh). The System page asks for the control PIN first."
    printf 'alxsys ALL=(root) NOPASSWD: /usr/bin/systemctl reboot, /usr/bin/systemctl poweroff'
    for u in $UNITS; do printf ', /usr/bin/systemctl restart %s.service' "$u"; done
    printf ', /usr/local/sbin/alx-set-clock ""'           # no arguments: the time goes in on standard input
    echo
} > "$tmp"
if sudo visudo -cf "$tmp" >/dev/null; then
    sudo install -o root -g root -m 440 "$tmp" /etc/sudoers.d/alx-sys
    echo "  /etc/sudoers.d/alx-sys written"
else
    rm -f "$tmp"; echo "STOP: visudo rejected the rules; nothing installed"; exit 1
fi
rm -f "$tmp"
chk=$(sudo -u alxsys sudo -n -l /usr/bin/systemctl reboot 2>&1 || true)
case "$chk" in */usr/bin/systemctl*) echo "  checked: alxsys may restart the Pi (not run)";; *) echo "WRONG: the sudo rule doesn't apply: $chk"; exit 1;; esac

echo "== 4. service"
sudo tee /etc/systemd/system/alx-sys.service >/dev/null <<EOF
[Unit]
Description=Alexandria system monitor and controls (Pi and Jetson)
After=network.target
RequiresMountsFor=/srv/library

[Service]
User=alxsys
Group=alxsys
SupplementaryGroups=video
Environment=SYS_DATA=$DATA
ExecStart=/usr/bin/python3 $DEST/sysd.py
Restart=always
RestartSec=5
Nice=5
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=full
ReadWritePaths=$DATA

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable alx-sys.service >/dev/null 2>&1
sudo systemctl restart alx-sys.service

echo "== 5. nginx /api/sys/"
# PIN routes: at most 30 tries a minute from one address (the services keep their own wrong-PIN locks as well)
sudo tee /etc/nginx/conf.d/alx-limits.conf >/dev/null <<'LIMITS'
# Alexandria: rate limit for the routes that take a PIN (written by post-setup.sh and sys-setup.sh, same content)
limit_req_zone $binary_remote_addr zone=alx_pin:1m rate=30r/m;
LIMITS
sudo tee /etc/nginx/snippets/alx-sys.conf >/dev/null <<EOF
# System monitor and controls (sys-setup.sh)
location = /api/sys/act {
    limit_req zone=alx_pin burst=10 nodelay;
    limit_req_status 429;
    proxy_pass http://127.0.0.1:$PORT;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-Proto \$scheme;
    proxy_set_header X-Real-IP \$remote_addr;
    client_max_body_size 4k;
    add_header Cache-Control "no-store" always;
}
location ^~ /api/sys/ {
    proxy_pass http://127.0.0.1:$PORT;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-Proto \$scheme;
    proxy_set_header X-Real-IP \$remote_addr;
    proxy_read_timeout 30s;
    client_max_body_size 4k;
    add_header Cache-Control "no-store" always;
}
EOF
if ! grep -q 'include snippets/alx-sys.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-sys.conf"
    ADDED=1
    if grep -q 'include snippets/post.conf;' "$SITE"; then
        sudo sed -i '/include snippets\/post.conf;/a\    include snippets/alx-sys.conf;' "$SITE"
    else
        sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/alx-sys.conf;' "$SITE"
    fi
fi
grep -q 'include snippets/alx-sys.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no post or kiwix include line)"; exit 1; }
[ -L /etc/nginx/sites-enabled/alexandria ] || echo "  WARNING: /etc/nginx/sites-enabled/alexandria is not a link to sites-available (see where-things-live)"
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-sys.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"; exit 1
fi
sudo systemctl reload nginx
code=""
for i in $(seq 1 20); do                 # reload is asynchronous: wait for the new route
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://127.0.0.1/api/sys/now || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "WRONG: /api/sys/now answered $code through nginx (journalctl -u alx-sys -n 30)"; exit 1; }
hc=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 3 -X POST -H 'Content-Type: application/json' \
     --data '{"target":"pi","action":"none"}' https://alexandria.lan/api/sys/act --resolve alexandria.lan:443:127.0.0.1 || true)
echo "  /api/sys/now answers through nginx; an https test action got $hc (400 = reached the service over https)"

echo "== 6. control PIN"
ps=$(as_sys pinstatus || true)
if [ "${ps#*no control PIN}" != "$ps" ]; then
    echo "  No PIN yet. Choose the PIN for restarting and shutting down (not the Mail PIN unless you want it to be)."
    as_sys setpin
else
    as_sys pinstatus
fi

echo "== 7. first readings (Jetson needs sys-jetson-setup.sh; sys-install.sh does both)"
sleep 6
bash "$0" --status
echo "== done. Home shows the Systems section after the catalog package catalog-systems-2026-11-08 is installed."
