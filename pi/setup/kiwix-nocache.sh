#!/usr/bin/env bash
# Make browsers re-check Kiwix pages with the Pi instead of keeping them for a long time, so one failed load can't
# stick on a tablet (31 Oct: the zimgit libraries showed broken logos and "No result" until the cache was cleared).
# Kiwix answers a re-check with "304 Not Modified" when nothing changed, so it costs almost nothing on the LAN.
# Run on the Pi: bash ~/kiwix-nocache.sh   Safe to re-run; rolls back if nginx rejects the change.
set -euo pipefail
SNIP=/etc/nginx/snippets/kiwix.conf
[ -f "$SNIP" ] || { echo "STOP: $SNIP not found (run kiwix-setup.sh first)"; exit 1; }
if grep -q 'alexandria: no-cache' "$SNIP"; then
    echo "== already in place"
else
    sudo cp -p "$SNIP" "$HOME/kiwix.conf-before-nocache"
    sudo sed -i '/proxy_read_timeout 300s;/a\    # alexandria: no-cache - browsers re-check every page and picture with the Pi\n    proxy_hide_header Cache-Control;\n    proxy_hide_header Expires;\n    add_header Cache-Control "no-cache" always;' "$SNIP"
    if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
        cat /tmp/nginx-t.txt
        sudo cp -p "$HOME/kiwix.conf-before-nocache" "$SNIP"
        echo "STOP: nginx rejected the change; the previous kiwix.conf is back in place"
        exit 1
    fi
    sudo systemctl reload nginx
fi
# reload is asynchronous: poll until the new header shows up
u=/kiwix/content/zimgit-medicine_en_2024-08/main-logo.png
for i in $(seq 1 15); do
    cc=$(curl -s -o /dev/null -D - "http://127.0.0.1$u" | tr -d '\r' | awk -F': ' 'tolower($1)=="cache-control"{print $2}')
    [ "$cc" = "no-cache" ] && break
    sleep 1
done
etag=$(curl -s -o /dev/null -D - "http://127.0.0.1$u" | tr -d '\r' | awk -F': ' 'tolower($1)=="etag"{print $2}')
re=$(curl -s -o /dev/null -w '%{http_code}' -H "If-None-Match: $etag" "http://127.0.0.1$u")
if [ "$cc" = "no-cache" ]; then
    echo "OK: Kiwix pages now say Cache-Control: no-cache; a re-check of an unchanged picture answers $re (304 = nothing re-sent)"
else
    echo "WRONG: Cache-Control is '$cc'"
fi
