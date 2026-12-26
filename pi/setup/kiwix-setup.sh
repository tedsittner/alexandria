#!/usr/bin/env bash
# Install and register kiwix-serve on the Alexandria Pi (APP-02).
# Safe to re-run: it rebuilds the ZIM list, so run it again after new ZIMs are copied in.
#
#   program   /usr/local/bin/kiwix-serve, kiwix-manage   (from reference/kiwix-tools_*.tar.gz)
#   list      /srv/library/_system/kiwix/library.xml     (on the library partition, survives a read-only root)
#   service   kiwix.service, user 'kiwix', 127.0.0.1:8080 only, read-only access to the library
#   web       nginx /kiwix/ -> kiwix-serve, on the library WiFi and on Ethernet
set -euo pipefail

LIB=/srv/library
TARBALL=$(ls "$LIB"/reference/kiwix-tools_linux-aarch64-*.tar.gz | sort -V | tail -1)
KDIR=$LIB/_system/kiwix
XML=$KDIR/library.xml
SITE=/etc/nginx/sites-available/alexandria

mountpoint -q "$LIB" || { echo "STOP: $LIB is not mounted"; exit 1; }
sudo -v

echo "== 1. program"
VER=$(basename "$TARBALL" .tar.gz); VER=${VER##*-}
if ! kiwix-serve --version 2>/dev/null | grep -q "$VER"; then
    T=$(mktemp -d)
    tar -xzf "$TARBALL" -C "$T"
    sudo install -m 755 "$T"/kiwix-tools_*/kiwix-serve "$T"/kiwix-tools_*/kiwix-manage /usr/local/bin/
fi
kiwix-serve --version 2>&1 | head -3

echo "== 2. service user"
id kiwix >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin kiwix
echo "  kiwix user ok"

echo "== 3. ZIM list"
sudo install -d -o "$(id -un)" -g "$(id -gn)" -m 755 "$LIB/_system" "$KDIR"
NEW=$KDIR/library.xml.building-$$
n=0; bad=0
while IFS= read -r -d '' z; do
    if kiwix-manage "$NEW" add "$z" >/dev/null 2>&1; then n=$((n + 1))
    else echo "  could not add: $z"; bad=$((bad + 1)); fi
done < <(find "$LIB" \( -path "$LIB/lost+found" -o -path "$LIB/_system" \) -prune -o -name '*.zim' -print0 | sort -z)
[ "$n" -gt 0 ] || { echo "STOP: no ZIMs could be added"; exit 1; }
chmod 644 "$NEW"
mv -f "$NEW" "$XML"
echo "  $n ZIMs registered, $bad could not be added"

echo "== 4. service"
sudo tee /etc/systemd/system/kiwix.service >/dev/null <<'EOF'
[Unit]
Description=Kiwix ZIM server (Alexandria library)
After=local-fs.target
RequiresMountsFor=/srv/library

[Service]
User=kiwix
Group=kiwix
ExecStart=/usr/local/bin/kiwix-serve --address=127.0.0.1 --port=8080 --urlRootLocation=/kiwix --monitorLibrary --blockexternal --library /srv/library/_system/kiwix/library.xml
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/srv/library

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable kiwix.service >/dev/null 2>&1
sudo systemctl restart kiwix.service
printf '  waiting for kiwix-serve'
for i in $(seq 1 60); do
    curl -s -o /dev/null http://127.0.0.1:8080/kiwix/ && break
    printf '.'; sleep 2
done
echo
systemctl is-active kiwix.service

echo "== 5. nginx route /kiwix/"
sudo tee /etc/nginx/snippets/kiwix.conf >/dev/null <<'EOF'
location = /kiwix { return 301 /kiwix/; }
location /kiwix/ {
    proxy_pass http://127.0.0.1:8080;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_buffering off;
    proxy_read_timeout 300s;
}
EOF
if ! grep -q 'include snippets/kiwix.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-kiwix.conf"
    sudo sed -i '/gzip_static on;/a\    include snippets/kiwix.conf;' "$SITE"
fi
sudo nginx -t 2>&1 | tail -1
sudo systemctl reload nginx
# reload is asynchronous: wait until the new workers answer /kiwix/ before checking
for i in $(seq 1 15); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/kiwix/)" = 200 ] && break
    sleep 1
done

echo "== 6. open every ZIM once"
curl -s 'http://127.0.0.1/kiwix/catalog/v2/entries?count=-1' > /tmp/kiwix-catalog.xml
listed=$(grep -c '<entry>' /tmp/kiwix-catalog.xml || true)
grep -o 'href="/kiwix/content/[^"]*"' /tmp/kiwix-catalog.xml | sed 's/^href="//; s/"$//' | sort -u > /tmp/kiwix-books.txt || true
ok=0
while read -r u; do
    code=$(curl -s -o /dev/null -L --max-time 90 -w '%{http_code}' "http://127.0.0.1$u")
    if [ "$code" = 200 ]; then ok=$((ok + 1)); else echo "  $code  $u"; fi
done < /tmp/kiwix-books.txt
echo "  catalog lists $listed books; $ok of $(wc -l < /tmp/kiwix-books.txt) opened their main page"
echo "== done: http://alexandria.lan/kiwix/ on the library WiFi, http://$(hostname -I | awk '{print $1}')/kiwix/ on Ethernet"
