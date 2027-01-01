#!/usr/bin/env bash
# Install or update the system monitor and controls on both machines. Run IN WSL from this folder:
#   cd ~/alexandria && bash pi/sys/sys-install.sh          the Pi, then the Jetson
#   bash sys-install.sh pi          the Pi only        bash sys-install.sh jetson     the Jetson only
# The Pi and the Jetson share one secret, kept in WSL at ~/alexandria-sys/sys-secret (made on the first run) and
# copied to both each time, so re-running either half keeps them matched. sudo asks for each machine's password.
# The Jetson is reached through the Pi (private link 10.43.0.x), the same way as gpussh.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
HERE="$(cd "$(dirname "$0")" && pwd)"
KEEP="$HOME/alexandria-sys"
SSHP="ssh -o HostKeyAlias=alexandria -o ServerAliveInterval=30"

piaddr() {
    powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" 2>/dev/null | tr -d '\r'
}

for f in sysd.py set-clock.py sys-setup.sh sysagent.py sys-jetson-setup.sh MD5SUMS; do
    [ -f "$HERE/$f" ] || { echo "STOP: $f is missing from $HERE"; exit 1; }
done
( cd "$HERE" && md5sum -c --quiet MD5SUMS ) || { echo "STOP: a file here doesn't match MD5SUMS; deliver the folder again"; exit 1; }

if [ ! -f "$KEEP/sys-secret" ]; then
    mkdir -p "$KEEP"; chmod 700 "$KEEP"
    ( umask 077; python3 -c 'import secrets; print(secrets.token_hex(32))' > "$KEEP/sys-secret" )
    echo "== made the shared secret in $KEEP/sys-secret (keep it; re-runs use it)"
fi

PI=$(piaddr); [ -n "$PI" ] || { echo "STOP: can't find alexandria.local - is the Pi on Ethernet?"; exit 1; }
VIA=(-o HostKeyAlias=alexandria-gpu -o ServerAliveInterval=30 -o "ProxyCommand=ssh -o HostKeyAlias=alexandria -W %h:%p $ALX_PI_USER@$PI")

what=${1:-both}
if [ "$what" = both ] || [ "$what" = pi ]; then
    echo "== Pi ($PI)"
    $SSHP "$ALX_PI_USER@$PI" "mkdir -p ~/sys"
    scp -q -o HostKeyAlias=alexandria "$HERE/sysd.py" "$HERE/set-clock.py" "$HERE/sys-setup.sh" "$ALX_PI_USER@$PI:sys/"
    $SSHP "$ALX_PI_USER@$PI" 'umask 077; cat > ~/sys/sys-secret.new' < "$KEEP/sys-secret"     # never readable by others, even briefly
    $SSHP -t "$ALX_PI_USER@$PI" "bash ~/sys/sys-setup.sh"
fi
if [ "$what" = both ] || [ "$what" = jetson ]; then
    echo "== Jetson (10.43.0.2, through the Pi)"
    if ! $SSHP "$ALX_PI_USER@$PI" "ping -c 1 -W 2 10.43.0.2 >/dev/null"; then
        echo "  The Jetson isn't answering on the private link; skipped. Run 'bash sys-install.sh jetson' when it's on."
    else
        ssh "${VIA[@]}" $ALX_JETSON_USER@10.43.0.2 'mkdir -p ~/sys'
        scp -q "${VIA[@]}" "$HERE/sysagent.py" "$HERE/sys-jetson-setup.sh" $ALX_JETSON_USER@10.43.0.2:sys/
        ssh "${VIA[@]}" $ALX_JETSON_USER@10.43.0.2 'umask 077; cat > ~/sys/sys-secret.new' < "$KEEP/sys-secret"
        ssh -t "${VIA[@]}" $ALX_JETSON_USER@10.43.0.2 'bash ~/sys/sys-jetson-setup.sh'
        echo "== the Pi reads the Jetson:"
        sleep 6
        $SSHP -t "$ALX_PI_USER@$PI" "bash ~/sys/sys-setup.sh --status"
    fi
fi
echo "== done."
