#!/usr/bin/env bash
# Install the Alexandria PDF search service on the Pi. Safe to re-run.
#   service   pdfsearch.service, user 'pdfsearch', 127.0.0.1:8091, reads /srv/library/_system/search/pdf.sqlite read-only
#   web       nginx /api/pdfsearch/ -> the service, on the library WiFi and on Ethernet
# Copy pdfsearch.py and this script to the Pi's home first; run with: bash ~/pdfsearch-setup.sh
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$HOME/pdfsearch.py"
DEST=/usr/local/lib/alexandria/pdfsearch.py

[ -f "$SRC" ] || { echo "STOP: $SRC is missing (copy pdfsearch.py to the Pi's home first)"; exit 1; }
echo "== 1. checks"
fts=$(python3 -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('create virtual table t using fts5(x)'); print('ok')" 2>&1 || true)
[ "$fts" = ok ] || { echo "STOP: this Pi's Python SQLite has no FTS5: $fts"; exit 1; }
echo "  python3 $(python3 -c 'import sqlite3,sys;print(sys.version.split()[0], "sqlite", sqlite3.sqlite_version)') with FTS5"
if [ -f /srv/library/_system/search/pdf.sqlite ]; then
    echo "  index present: $(du -h /srv/library/_system/search/pdf.sqlite | cut -f1)"
else
    echo "  index not copied yet (the service starts anyway and says so until it arrives)"
fi

echo "== 2. program and user"
sudo install -D -m 755 "$SRC" "$DEST"
id pdfsearch >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin pdfsearch

echo "== 3. service"
sudo tee /etc/systemd/system/pdfsearch.service >/dev/null <<'EOF'
[Unit]
Description=Alexandria PDF full-text search
After=local-fs.target
RequiresMountsFor=/srv/library

[Service]
User=pdfsearch
Group=pdfsearch
ExecStart=/usr/bin/python3 /usr/local/lib/alexandria/pdfsearch.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/srv/library
MemoryMax=1G

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable pdfsearch.service >/dev/null 2>&1
sudo systemctl restart pdfsearch.service
ok=""
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8091/api/pdfsearch/info || true)
    if [ "$code" = 200 ] || [ "$code" = 503 ]; then ok=1; break; fi
    sleep 1
done
[ -n "$ok" ] || { echo "STOP: the service did not answer; journalctl -u pdfsearch -n 20:"; sudo journalctl -u pdfsearch -n 20 --no-pager; exit 1; }
echo "  pdfsearch.service $(systemctl is-active pdfsearch.service), answering ($code)"

echo "== 4. nginx route /api/pdfsearch/"
sudo tee /etc/nginx/snippets/pdfsearch.conf >/dev/null <<'EOF'
location /api/pdfsearch/ {
    proxy_pass http://127.0.0.1:8091;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_read_timeout 60s;
}
EOF
if ! grep -q 'include snippets/pdfsearch.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-pdfsearch.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/pdfsearch.conf;' "$SITE"
fi
grep -q 'include snippets/pdfsearch.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-pdfsearch.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"
    exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: wait for the new workers to route /api/pdfsearch/
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/api/pdfsearch/info || true)
    if [ "$code" = 200 ] || [ "$code" = 503 ]; then break; fi
    sleep 1
done
case "$code" in
    200) echo "  OK: http://alexandria.lan/api/pdfsearch/info answers"
         curl -s http://127.0.0.1/api/pdfsearch/info | python3 -c "import json,sys; d=json.load(sys.stdin); print('  index: %s PDFs, %s pages searchable, built %s' % (d['docs'], d['text_pages'], d['built']))" ;;
    503) echo "  OK: route works; the index isn't on the Pi yet" ;;
    *)   echo "WRONG: /api/pdfsearch/info answered $code through nginx" ;;
esac
