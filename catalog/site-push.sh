#!/usr/bin/env bash
# Rebuild the Alexandria interface on the workbench and push it to the Pi over Ethernet.
#   bash catalog/site-push.sh            build, show what would change, push
#   bash catalog/site-push.sh --build    build only (no push)
# Only site/ is pushed. site/build (the scripts) and status/live.json + status/forecast.json (written on the Pi by alx-live) are left alone.
# Paths, the Pi's login and names come from site.local.env (see site.example.env and catalog/sitecfg.py).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
eval "$(python3 "$HERE/sitecfg.py" --sh)" || { echo "STOP: could not read the site settings"; exit 1; }
SITE="$ALX_STAGING/site/"

workbench check || exit 1
python3 "$HERE/build.py" || { echo "STOP: the build failed - nothing pushed"; exit 1; }
[ "${1:-}" = "--build" ] && exit 0

PI=$(powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('$ALX_MDNS_NAME') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" | tr -d '\r')
[ -n "$PI" ] || { echo "STOP: cannot find $ALX_MDNS_NAME on the network - is the Pi on Ethernet?"; exit 1; }
SSH="ssh -o HostKeyAlias=$ALX_PI_HOSTKEY_ALIAS -o BatchMode=yes"
DEST="$ALX_PI_USER@$PI:$ALX_PI_LIBRARY/site/"
RS=(rsync -a --delete-after --exclude=/build/ --exclude=/status/live.json --exclude=/status/forecast.json --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r -e "$SSH")

# Show anything that would be removed from the Pi before removing it.
gone=$("${RS[@]}" --dry-run --itemize-changes "$SITE" "$DEST" | grep '^\*deleting' | sed 's/^\*deleting *//')
if [ -n "$gone" ]; then
    echo "These pages are no longer generated and would be removed from the Pi:"
    echo "$gone" | sed 's/^/  /'
    read -r -p "Remove them? [y/N] " ok
    [ "$ok" = y ] || [ "$ok" = Y ] || RS=(rsync -a --exclude=/build/ --exclude=/status/live.json --exclude=/status/forecast.json --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r -e "$SSH")
fi
"${RS[@]}" --info=stats1 "$SITE" "$DEST" | tail -3
echo "== done: http://$PI/ on Ethernet, http://$ALX_HOSTNAME/ on the library WiFi"
