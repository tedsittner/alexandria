#!/usr/bin/env bash
# Make browsers re-check the library's own pages (home, shelves, items, calculators, map) with the Pi every time, so a
# tablet never shows an old copy after a site push (1 Nov: the home page's System card looked stale). Unchanged pages
# are answered "304 Not Modified" with no body, so it costs almost nothing on the LAN. Only `location /` changes:
# /files/, /kiwix/ and the other snippets keep their own settings, so big PDFs and map tiles still cache as before.
# Run on the Pi: bash ~/site-nocache.sh   Safe to re-run; puts the old file back if nginx rejects the change.
set -euo pipefail
CONF=/etc/nginx/sites-enabled/alexandria
[ -f "$CONF" ] || { echo "STOP: $CONF not found"; exit 1; }
if grep -q 'alexandria: site no-cache' "$CONF"; then
    echo "== already in place"
else
    n=$(grep -c 'try_files \$uri \$uri/ =404;' "$CONF" || true)
    [ "$n" = 1 ] || { echo "STOP: expected one 'try_files \$uri \$uri/ =404;' line in $CONF, found $n - nothing changed"; exit 1; }
    sudo cp -p "$CONF" "$HOME/alexandria-nginx-before-nocache"
    sudo sed -i --follow-symlinks '/try_files \$uri \$uri\/ =404;/a\        # alexandria: site no-cache - browsers re-check the library pages with the Pi\n        add_header Cache-Control "no-cache" always;' "$CONF"
    if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
        cat /tmp/nginx-t.txt
        sudo cp -p "$HOME/alexandria-nginx-before-nocache" "$CONF"
        echo "STOP: nginx rejected the change; the previous file is back in place"
        exit 1
    fi
    sudo systemctl reload nginx
fi
# reload is asynchronous: poll until the new header shows up
for i in $(seq 1 15); do
    cc=$(curl -s -o /dev/null -D - "http://127.0.0.1/" | tr -d '\r' | awk -F': ' 'tolower($1)=="cache-control"{print $2}')
    [ "$cc" = "no-cache" ] && break
    sleep 1
done
etag=$(curl -s -o /dev/null -D - "http://127.0.0.1/" | tr -d '\r' | awk -F': ' 'tolower($1)=="etag"{print $2}')
re=$(curl -s -o /dev/null -w '%{http_code}' -H "If-None-Match: $etag" "http://127.0.0.1/")
fc=$(curl -s -o /dev/null -D - "http://127.0.0.1/files/" | tr -d '\r' | awk -F': ' 'tolower($1)=="cache-control"{print $2}')
if [ "$cc" = "no-cache" ]; then
    echo "OK: library pages now say Cache-Control: no-cache; a re-check of the unchanged home page answers $re (304 = nothing re-sent); /files/ says '${fc:-nothing}' (unchanged)"
else
    echo "WRONG: Cache-Control on the home page is '$cc'"
fi
