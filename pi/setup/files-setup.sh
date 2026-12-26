#!/usr/bin/env bash
# Serve the library's files over the web (APP-01): http://<pi>/files/<path> -> /srv/library/<path>
# with plain folder listings until the catalog exists. Safe to re-run.
#
# Never served: _system/ (Kiwix list etc.), _transfer/ (holds the OS image: password hashes, host keys),
# lost+found/, hidden files, and whole .zim files (Kiwix serves those; a 128 GB download helps no one).
set -euo pipefail

SITE=/etc/nginx/sites-available/alexandria
SNIP=/etc/nginx/snippets/library-files.conf
sudo -v

echo "== 1. nginx route /files/"
sudo tee "$SNIP" >/dev/null <<'EOF'
# Library files: /files/<path> -> /srv/library/<path>. Folder listings until the catalog exists.
location = /files { return 301 /files/; }
location /files/ {
    alias /srv/library/;
    autoindex on;
    autoindex_exact_size off;
    autoindex_localtime on;
    charset utf-8;
    location ~ ^/files/(_system|_transfer|lost\+found)(/|$) { return 404; }
    location ~ /\.                                         { return 404; }
    location ~* \.zim$                                     { return 404; }
}
EOF
if ! grep -q 'include snippets/library-files.conf' "$SITE"; then
    cp -p "$SITE" "$HOME/alexandria-nginx-before-files.conf"
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/library-files.conf;' "$SITE"
fi
grep -q 'include snippets/library-files.conf' "$SITE" || { echo "STOP: could not add the include line"; exit 1; }
sudo nginx -t 2>&1 | tail -1
sudo systemctl reload nginx
for i in $(seq 1 15); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/files/)" = 200 ] && break
    sleep 1
done

echo "== 2. checks"
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
enc() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "${1#/srv/library/}"; }

printf '  folder listing /files/            %s (want 200)\n' "$(code http://127.0.0.1/files/)"

pdf=$(find /srv/library/repair/service-manuals -name '*.pdf' -size +100M | head -1)
r=$(curl -s -r 0-1023 -o /dev/null -w '%{http_code} %{size_download} %{content_type}' "http://127.0.0.1/files/$(enc "$pdf")")
printf '  PDF first 1 KB only               %s (want 206 1024 application/pdf)\n' "$r"
printf '      %s\n' "${pdf#/srv/library/}"

pm=$(find /srv/library/maps -name '*.pmtiles' | head -1)
if [ -n "$pm" ]; then
    r=$(curl -s -r 0-126 -o /dev/null -w '%{http_code} %{size_download}' "http://127.0.0.1/files/$(enc "$pm")")
    printf '  PMTiles header only               %s (want 206 127)\n' "$r"
fi

printf '  _transfer/ (OS image) blocked     %s (want 404)\n' "$(code http://127.0.0.1/files/_transfer/)"
printf '  _system/ blocked                  %s (want 404)\n' "$(code http://127.0.0.1/files/_system/kiwix/library.xml)"
zim=$(find /srv/library/medical -name '*.zim' | head -1)
printf '  whole .zim blocked                %s (want 404)\n' "$(code "http://127.0.0.1/files/$(enc "$zim")")"
printf '  Kiwix still working               %s (want 200)\n' "$(code http://127.0.0.1/kiwix/)"
echo "== done: http://$(hostname -I | awk '{print $1}')/files/ on Ethernet, http://alexandria.lan/files/ on the library WiFi"
