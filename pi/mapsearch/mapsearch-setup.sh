#!/usr/bin/env bash
# Install the Alexandria map search service on the Pi. Safe to re-run.
#   service   mapsearch.service, user 'mapsearch', 127.0.0.1:8098, reads /srv/library/maps/search/places.sqlite read-only
#   web       nginx /api/mapsearch/ -> the service, on the library WiFi and on Ethernet
# The index comes over with additions-push.sh (bigmap-build.sh search lists it).
# Copy mapsearch.py and this script to the Pi's home first; run with: bash ~/mapsearch-setup.sh
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$HOME/mapsearch.py"
DEST=/usr/local/lib/alexandria/mapsearch.py

[ -f "$SRC" ] || { echo "STOP: $SRC is missing (copy mapsearch.py to the Pi's home first)"; exit 1; }
echo "== 1. checks"
fts=$(python3 -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('create virtual table t using fts5(x)'); print('ok')" 2>&1 || true)
[ "$fts" = ok ] || { echo "STOP: this Pi's Python SQLite has no FTS5: $fts"; exit 1; }
echo "  python3 $(python3 -c 'import sqlite3,sys;print(sys.version.split()[0], "sqlite", sqlite3.sqlite_version)') with FTS5"
if [ -f /srv/library/maps/search/places.sqlite ]; then
    echo "  index present: $(du -h /srv/library/maps/search/places.sqlite | cut -f1)"
else
    echo "  index not copied yet (the service starts anyway and says so until it arrives)"
fi

echo "== 2. program and user"
sudo install -D -m 755 "$SRC" "$DEST"
id mapsearch >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin mapsearch

echo "== 3. service"
sudo tee /etc/systemd/system/mapsearch.service >/dev/null <<'EOF'
[Unit]
Description=Alexandria PDF full-text search
After=local-fs.target
RequiresMountsFor=/srv/library

[Service]
User=mapsearch
Group=mapsearch
ExecStart=/usr/bin/python3 /usr/local/lib/alexandria/mapsearch.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/srv/library
MemoryMax=768M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable mapsearch.service >/dev/null 2>&1
sudo systemctl restart mapsearch.service
ok=""
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8098/api/mapsearch/info || true)
    if [ "$code" = 200 ] || [ "$code" = 503 ]; then ok=1; break; fi
    sleep 1
done
[ -n "$ok" ] || { echo "STOP: the service did not answer; journalctl -u mapsearch -n 20:"; sudo journalctl -u mapsearch -n 20 --no-pager; exit 1; }
echo "  mapsearch.service $(systemctl is-active mapsearch.service), answering ($code)"

echo "== 4. nginx route /api/mapsearch/"
sudo tee /etc/nginx/snippets/mapsearch.conf >/dev/null <<'EOF'
location /api/mapsearch/ {
    proxy_pass http://127.0.0.1:8098;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_read_timeout 60s;
}
EOF
if ! grep -q 'include snippets/mapsearch.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-mapsearch.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/mapsearch.conf;' "$SITE"
fi
grep -q 'include snippets/mapsearch.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-mapsearch.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"
    exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: wait for the new workers to route /api/mapsearch/
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/api/mapsearch/info || true)
    if [ "$code" = 200 ] || [ "$code" = 503 ]; then break; fi
    sleep 1
done
case "$code" in
    200) echo "  OK: http://alexandria.lan/api/mapsearch/info answers"
         curl -s http://127.0.0.1/api/mapsearch/info | python3 -c "import json,sys; d=json.load(sys.stdin); print('  index: {:,} entries, built {}'.format(d['items'], d['built']))"
         curl -s 'http://127.0.0.1/api/mapsearch/search?q=seattle' | python3 -c "import json,sys; d=json.load(sys.stdin); r=d.get('results') or [{}]; print('  test search \"seattle\": %s (%s) in %s s' % (r[0].get('n'), r[0].get('c'), d.get('took')))" ;;
    503) echo "  OK: route works; the index isn't on the Pi yet (additions-push.sh brings it)" ;;
    *)   echo "WRONG: /api/mapsearch/info answered $code through nginx" ;;
esac
