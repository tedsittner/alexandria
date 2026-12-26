#!/usr/bin/env bash
# Move the Pi <-> Jetson link from the house network to a private cable: Jetson -> USB Ethernet adapter on the Pi.
# Run in WSL on the workbench, in this order:
#   bash gpu-link.sh jetson <jetson house address>   1. while the Jetson is still on the house network: adds a
#                                                       'alexandria-private' connection (10.43.0.2/24, no gateway) that
#                                                       takes over the next time its cable is plugged in somewhere
#   (move the Jetson's cable from the house router/switch to the USB adapter on the Pi)
#   bash gpu-link.sh pi                               2. on the Pi: an 'alexandria-gpu-link' connection on the USB
#                                                       adapter (10.43.0.1/24), 10.43.0.1 taken off eth0, then checks
#                                                       the Jetson answers; adds 'gpussh' to ~/.bashrc in WSL
#   bash gpu-link.sh status                           where things stand (through the Pi)
# Afterwards the Jetson has no internet and no house address. Reach it with: gpussh   (SSH through the Pi)
# To give it the house network again (for updates): plug its cable into the router, then on its console or through
# the Pi beforehand: sudo nmcli connection up "Wired connection 1"   (see the tracker, APP-09)
# Ask Alex falls back to the Pi's own model during the change, so nothing stops working.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
SSHJ="ssh -o HostKeyAlias=alexandria-gpu -o ServerAliveInterval=30"
SSHP="ssh -o HostKeyAlias=alexandria -o ServerAliveInterval=30"
SELF="$0"

piaddr() {
    powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" 2>/dev/null | tr -d '\r'
}

on_jetson() {      # runs ON the Jetson
dev=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="ethernet" && $1 !~ /^usb/ {print $1; exit}' || true)
[ -n "$dev" ] || { echo "STOP: no wired network device"; exit 1; }
names=$(nmcli -t -f NAME connection show)
case "$names" in
    *alexandria-private*) echo "  'alexandria-private' already exists" ;;
    *) sudo nmcli connection add type ethernet ifname "$dev" con-name alexandria-private \
           ipv4.method manual ipv4.addresses 10.43.0.2/24 ipv4.never-default yes ipv6.method disabled \
           connection.autoconnect yes connection.autoconnect-priority 10 >/dev/null
       echo "  added 'alexandria-private' on $dev: 10.43.0.2/24, no gateway, takes over at the next cable change" ;;
esac
radio=$(nmcli radio wifi)
echo "  Wi-Fi: $radio (keep it disabled)"
echo "  still on the house network as: $(ip -4 -o addr show dev "$dev" | awk '{print $4}' | tr '\n' ' ')"
}

on_pi() {          # runs ON the Pi
devs=$(nmcli -t -f DEVICE,TYPE device | awk -F: '$2=="ethernet" && $1!="eth0" {print $1}' || true)
dev=$(echo "$devs" | head -1)
[ -n "$dev" ] || { echo "STOP: no USB Ethernet adapter found (nmcli device shows only eth0). Is it plugged into a blue USB 3 port?"; exit 1; }
carrier=$(cat "/sys/class/net/$dev/carrier" 2>/dev/null || echo 0)
echo "  adapter: $dev, cable link: $carrier (1 = Jetson cable live)"
sudo -v
names=$(nmcli -t -f NAME connection show)
case "$names" in
    *alexandria-gpu-link*) echo "  'alexandria-gpu-link' already exists" ;;
    *) sudo nmcli connection add type ethernet ifname "$dev" con-name alexandria-gpu-link \
           ipv4.method manual ipv4.addresses 10.43.0.1/24 ipv4.never-default yes ipv6.method disabled \
           connection.autoconnect yes >/dev/null
       echo "  added 'alexandria-gpu-link' on $dev: 10.43.0.1/24" ;;
esac
con=$(nmcli -g GENERAL.CONNECTION device show eth0 2>/dev/null || true)
if [ -n "$con" ]; then
    have=$(nmcli -g ipv4.addresses connection show "$con" 2>/dev/null || true)
    case "$have" in *"10.43.0.1/"*) sudo nmcli connection modify "$con" -ipv4.addresses 10.43.0.1/24; echo "  removed 10.43.0.1 from '$con' (house network)" ;; esac
fi
now=$(ip -4 -o addr show dev eth0 2>/dev/null || true)
case "$now" in *" 10.43.0.1/"*) sudo ip addr del 10.43.0.1/24 dev eth0; echo "  10.43.0.1 off eth0 now" ;; esac
sudo nmcli connection up alexandria-gpu-link >/dev/null && echo "  link up"
sudo ip neigh flush 10.43.0.2 2>/dev/null || true
ok=""
for i in $(seq 1 15); do
    if ping -c 1 -W 1 10.43.0.2 >/dev/null 2>&1; then ok=1; break; fi
    sleep 1
done
[ -n "$ok" ] || { echo "WRONG: no reply from the Jetson at 10.43.0.2. Check the cable is in the USB adapter and its light is on."; ip -4 -o addr show dev "$dev"; exit 1; }
echo "  Jetson answers ping: $(ip neigh show 10.43.0.2)"
echo "  route: $(ip route get 10.43.0.2 | head -1)"
code=$(curl -s -o /dev/null --max-time 5 -w '%{http_code}' http://10.43.0.2:8093/health || true)
echo "  Jetson model: $( [ "$code" = 200 ] && echo answering || echo "NOT answering (got $code)")"
m=$(curl -s --max-time 10 http://127.0.0.1/api/ask/status | python3 -c 'import json,sys; print(json.load(sys.stdin).get("model",""))' 2>/dev/null || true)
echo "  Ask Alex status: $m"
}

case "${1:-}" in
_on_jetson) on_jetson ;;
_on_pi) on_pi ;;
jetson)
    IP=${2:-}
    [ -n "$IP" ] || { echo "give the Jetson's house address: bash gpu-link.sh jetson 192.168.1.x"; exit 1; }
    echo "== Jetson ($IP): add the private connection (sudo asks for the Jetson password)"
    scp -q -o HostKeyAlias=alexandria-gpu "$SELF" "$ALX_JETSON_USER@$IP:gpu-link.sh"
    $SSHJ -t "$ALX_JETSON_USER@$IP" "bash ~/gpu-link.sh _on_jetson"
    echo "== done. Now move the Jetson's cable to the USB adapter on the Pi, then: bash gpu-link.sh pi"
    ;;
pi)
    PI=$(piaddr); [ -n "$PI" ] || { echo "STOP: can't find alexandria.local - is the Pi on Ethernet?"; exit 1; }
    echo "== Pi ($PI): private link on the USB adapter (sudo asks for the Pi password)"
    scp -q -o HostKeyAlias=alexandria "$SELF" "$ALX_PI_USER@$PI:gpu-link.sh"
    $SSHP -t "$ALX_PI_USER@$PI" "bash ~/gpu-link.sh _on_pi"
    if ! grep -q '^gpussh()' "$HOME/.bashrc" 2>/dev/null; then
        cat >> "$HOME/.bashrc" <<EOF
# SSH to the Jetson through the Pi (private link 10.43.0.x; gpu-link.sh, 7 Nov)
gpussh() { ssh -t -o HostKeyAlias=alexandria-gpu -o ServerAliveInterval=30 -o ProxyCommand="ssh -o HostKeyAlias=alexandria -W %h:%p $ALX_PI_USER@\$(piip)" $ALX_JETSON_USER@10.43.0.2 "\$@"; }
EOF
        echo "== added gpussh to ~/.bashrc (new WSL windows have it; in this one: source ~/.bashrc)"
    fi
    echo "== done. Ask a question on a tablet: the status should read '(Jetson)'."
    ;;
status)
    PI=$(piaddr); [ -n "$PI" ] || { echo "STOP: can't find alexandria.local"; exit 1; }
    $SSHP "$ALX_PI_USER@$PI" "ip -4 -o addr | grep 10.43 || echo 'no 10.43 address on the Pi'; ping -c 1 -W 1 10.43.0.2 >/dev/null && echo 'Jetson: answers ping' || echo 'Jetson: no reply'; curl -s --max-time 10 http://127.0.0.1/api/ask/status; echo"
    ;;
*)
    sed -n '2,17p' "$SELF"; exit 1 ;;
esac
