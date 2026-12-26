#!/usr/bin/env bash
# Install (or update) Alexandria household mail and calendar on the Pi (APP-18). Safe to re-run; mail is kept.
#   service   post.service, user 'post', 127.0.0.1:8096, Python standard library only
#   data      /srv/library/_system/post (post.sqlite + files/ for photos; library partition, blocked from /files/)
#   web       nginx /mail/, /calendar (forwards to /mail/#calendar) and /api/post/ -> the service; over https at
#             port 8443 (https://alexandria.lan:8443/mail/), where https://alexandria.lan/mail/ forwards
# Unpack post-*.tar.gz in the Pi's home first (it makes ~/post), then over ssh -t (sudo needs a terminal):
#   bash ~/post/post-setup.sh                               install or update
#   bash ~/post/post-setup.sh --add-admin alex "Alex"         first account (asks for a PIN); later ones on the Admin tab
#   bash ~/post/post-setup.sh --reset-pin alex              if an admin forgets their PIN
#   bash ~/post/post-setup.sh --list                        accounts and device count
#   bash ~/post/post-setup.sh --off                         stop it (data kept);  --on  start it again
#   bash ~/post/post-setup.sh --shared-address              install with Mail on the library's own address (see "nginx")
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/local/lib/alexandria/post
DATA=/srv/library/_system/post
PORT=8096

MAILPORT=8443          # Mail's own https port (see "nginx" below)
OWN=1
HTTP2="${ALX_NGINX_HTTP2-http2 on;}"

as_post() { sudo -u post env POST_DATA="$DATA" python3 "$DEST/server.py" "$@"; }

# ---- nginx. Mail has its own https address (same name, port $MAILPORT) since 13 Nov 2026 (audit S3).
# Why: a browser treats https://alexandria.lan and https://alexandria.lan:8443 as two different sites. The library
# serves other people's pages (Kiwix books, the crawled sites under /files/); a script inside one of them runs as
# "alexandria.lan" and, while Mail shared that address, could have read mail from a signed-in tablet. From the
# other port it can't: its requests to Mail are cross-site, and Mail's API only answers its own page (X-Alx header).
# The certificate is the same one, and devices stay signed in (the cookie belongs to the name, not the port).
#   bash ~/post/post-setup.sh --shared-address     put Mail back on the library's own address (the old way)
nginx_proxy() {      # the lines every Mail route shares; $1 = extra lines
    printf '    proxy_pass http://127.0.0.1:%s;\n    proxy_http_version 1.1;\n    proxy_set_header Host $host;\n' "$PORT"
    printf '    proxy_set_header X-Forwarded-Proto $scheme;\n'
    [ -z "${1:-}" ] || printf '%b' "$1"
}
nginx_mail_routes() {      # the full set of routes, used on the shared address and on Mail's own port
    echo 'location = /mail { return 301 /mail/; }'
    echo 'location = /calendar { return 301 /mail/#calendar; }'
    echo 'location ^~ /mail/ {';            nginx_proxy '    add_header Cache-Control "no-cache" always;\n'; echo '}'
    echo 'location = /api/post/stream {';   nginx_proxy '    proxy_set_header Connection "";\n    proxy_buffering off;\n    proxy_read_timeout 3700s;\n'; echo '}'
    echo 'location = /api/post/signin {'
    echo '    limit_req zone=alx_pin burst=10 nodelay;'
    echo '    limit_req_status 429;';       nginx_proxy '    proxy_set_header Connection "";\n    client_max_body_size 4k;\n'; echo '}'
    echo 'location ^~ /api/post/ {';        nginx_proxy '    proxy_set_header Connection "";\n    client_max_body_size 9m;\n'; echo '}'
}
nginx_main_shared() { echo "# Mail on the library's own address (post-setup.sh --shared-address)"; nginx_mail_routes; }
nginx_main_own() {         # in the library's server block: https goes to Mail's port, http still explains itself
    echo "# Mail (post-setup.sh). Over https, Mail is at port $MAILPORT (conf.d/alx-mail.conf); these routes forward there."
    echo "# Over plain http the page still opens, to say that sign-in needs https; nobody can sign in on it."
    echo 'location = /mail { return 301 /mail/; }'
    echo 'location = /calendar { return 301 /mail/#calendar; }'
    echo 'location ^~ /mail/ {'
    echo "    if (\$https = on) { return 302 https://\$host:$MAILPORT\$request_uri; }"
    nginx_proxy '    add_header Cache-Control "no-cache" always;\n'; echo '}'
    echo 'location ^~ /api/post/ {'
    echo '    if ($https = on) { return 404; }'
    nginx_proxy '    proxy_set_header Connection "";\n    client_max_body_size 4k;\n'; echo '}'
}
nginx_own_server() {       # conf.d/alx-mail.conf: Mail and Calendar, and nothing else
    echo "# Alexandria Mail and Calendar at their own https address (post-setup.sh). Only Mail's pages and API are"
    echo "# served here, plus the library's fonts; everything else is sent back to the library's address."
    echo 'server {'
    echo "    listen $MAILPORT ssl;"
    echo "    listen [::]:$MAILPORT ssl;"
    echo "    $HTTP2"
    echo '    server_name alexandria.lan alexandria.local 10.42.0.1;'
    echo '    ssl_certificate     /etc/alexandria/tls/alexandria.crt;'
    echo '    ssl_certificate_key /etc/alexandria/tls/alexandria.key;'
    echo '    ssl_protocols       TLSv1.2 TLSv1.3;'
    echo '    root /srv/library/site;'
    echo '    add_header X-Content-Type-Options "nosniff" always;'
    echo '    location ^~ /assets/ { try_files $uri =404; }'
    nginx_mail_routes | sed 's/^/    /'
    echo '    location / { return 302 https://$host$request_uri; }'
    echo '}'
}

case "${1:-}" in
    --add-admin)
        [ $# -eq 3 ] || { echo "Use: $0 --add-admin USERNAME \"Name\""; exit 1; }
        as_post adduser "$2" "$3" --admin; exit 0 ;;
    --reset-pin)
        [ $# -eq 2 ] || { echo "Use: $0 --reset-pin USERNAME"; exit 1; }
        as_post resetpin "$2"; exit 0 ;;
    --list) as_post list; exit 0 ;;
    --off) sudo systemctl disable --now post.service; echo "  post.service stopped (data kept in $DATA)"; exit 0 ;;
    --on) sudo systemctl enable --now post.service; echo "  post.service $(systemctl is-active post.service)"; exit 0 ;;
    --shared-address) OWN=0 ;;
    --print-nginx)             # for tests: print one of the nginx pieces and stop
        case "${2:-}" in main-own) nginx_main_own ;; main-shared) nginx_main_shared ;; server) nginx_own_server ;; *) echo "main-own, main-shared or server"; exit 1 ;; esac
        exit 0 ;;
    "") ;;
    *) echo "Unknown option $1"; exit 1 ;;
esac

for f in server.py web/index.html web/app.css web/app.js; do
    [ -f "$SRC/$f" ] || { echo "STOP: $SRC/$f is missing (unpack the whole post tarball first)"; exit 1; }
done
echo "== 1. checks"
python3 -c "import sys, sqlite3, hashlib; assert sys.version_info >= (3, 7); hashlib.scrypt(b'x', salt=b'y', n=16384, r=8, p=1, maxmem=67108864)" \
    || { echo "STOP: needs Python 3.7+ with sqlite3 and hashlib.scrypt"; exit 1; }
mountpoint -q /srv/library || { echo "STOP: /srv/library is not mounted"; exit 1; }
ports=$(ss -ltnH "sport = :$PORT" 2>/dev/null || true)
if [ -n "$ports" ] && ! systemctl is-active --quiet post.service; then
    echo "STOP: something else already listens on port $PORT:"; echo "$ports"; exit 1
fi
year=$(date +%Y)
[ "$year" -ge 2026 ] || { echo "STOP: the clock says $year; messages and the calendar use the Pi's clock. Fix the time first."; exit 1; }
[ -f /etc/nginx/snippets/alexandria-tls.conf ] || echo "  WARNING: HTTPS (NET-09) isn't set up; nobody can sign in without it"
echo "  ok (clock $(date '+%Y-%m-%d %H:%M %Z'))"

echo "== 2. program, user and data folder"
id post >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin post
sudo mkdir -p "$DEST"
sudo rm -rf "$DEST/web"
sudo cp -r "$SRC/server.py" "$SRC/web" "$DEST/"
sudo chmod -R a+rX "$DEST"
sudo mkdir -p "$DATA/files"
sudo chown -R post:post "$DATA"
sudo chmod 700 "$DATA"
echo "  program in $DEST, mail in $DATA (readable by the post user only)"

echo "== 3. service"
sudo tee /etc/systemd/system/post.service >/dev/null <<EOF
[Unit]
Description=Alexandria household mail and calendar
After=network.target srv-library.mount
RequiresMountsFor=/srv/library

[Service]
User=post
Group=post
ExecStart=/usr/bin/python3 $DEST/server.py
Environment=POST_PORT=$PORT
Environment=POST_DATA=$DATA
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$DATA
ProtectHome=yes
PrivateTmp=yes
MemoryMax=256M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable post.service >/dev/null 2>&1
sudo systemctl restart post.service
code=""
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/api/post/state || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "STOP: the service did not answer; journalctl -u post -n 20:"; sudo journalctl -u post -n 20 --no-pager; exit 1; }
echo "  post.service $(systemctl is-active post.service)"

echo "== 4. nginx routes /mail/ and /api/post/"
# PIN routes: at most 30 tries a minute from one address (the services keep their own wrong-PIN locks as well)
sudo tee /etc/nginx/conf.d/alx-limits.conf >/dev/null <<'LIMITS'
# Alexandria: rate limit for the routes that take a PIN (written by post-setup.sh and sys-setup.sh, same content)
limit_req_zone $binary_remote_addr zone=alx_pin:1m rate=30r/m;
LIMITS
[ -f /etc/nginx/snippets/alexandria-tls.conf ] || OWN=0     # no HTTPS yet: nothing to move
if [ "$OWN" = 1 ]; then
    echo "  Mail over https lives at its own address, port $MAILPORT (https://alexandria.lan/mail/ forwards there)"
    nginx_main_own | sudo tee /etc/nginx/snippets/post.conf >/dev/null
    nginx_own_server | sudo tee /etc/nginx/conf.d/alx-mail.conf >/dev/null
else
    echo "  Mail shares the library's address (--shared-address, or HTTPS isn't set up)"
    nginx_main_shared | sudo tee /etc/nginx/snippets/post.conf >/dev/null
    sudo rm -f /etc/nginx/conf.d/alx-mail.conf
fi
if ! grep -q 'include snippets/post.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-post.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/post.conf;' "$SITE"
fi
grep -q 'include snippets/post.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
[ -L /etc/nginx/sites-enabled/alexandria ] || echo "  WARNING: /etc/nginx/sites-enabled/alexandria is not a link to sites-available (see where-things-live)"
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-post.conf" "$SITE"
    if [ "$OWN" = 1 ]; then         # put Mail back on the shared address so nginx keeps a config it accepts
        nginx_main_shared | sudo tee /etc/nginx/snippets/post.conf >/dev/null
        sudo rm -f /etc/nginx/conf.d/alx-mail.conf
        sudo nginx -t >/dev/null 2>&1 && sudo systemctl reload nginx
        echo "STOP: nginx rejected Mail's own address (above); Mail is on the library's address as before"
    else
        echo "STOP: nginx rejected the change; the previous config is back in place"
    fi
    exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: poll until the new workers route /api/post/
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: alexandria.lan' http://127.0.0.1/api/post/state || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "WRONG: /api/post/state answered $code through nginx"; exit 1; }
page=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: alexandria.lan' http://127.0.0.1/mail/ || true)
[ "$page" = 200 ] || { echo "WRONG: /mail/ answered $page through nginx"; exit 1; }
echo "  OK: /mail/ answers"

echo "== 5. sign-in is https only"
st=$(curl -s -H 'Host: alexandria.lan' http://127.0.0.1/api/post/state || true)
case "$st" in *'"https":false'*) echo "  OK: plain http is told to use https" ;; *) echo "WRONG: http state said: ${st:0:120}"; exit 1 ;; esac
if [ "$OWN" = 1 ]; then
    R=(--resolve "alexandria.lan:443:127.0.0.1" --resolve "alexandria.lan:$MAILPORT:127.0.0.1")
    sts=$(curl -sk "${R[@]}" "https://alexandria.lan:$MAILPORT/api/post/state" || true)
    case "$sts" in
        *'"https":true'*) echo "  OK: https://alexandria.lan:$MAILPORT/mail/ allows sign-in" ;;
        *) echo "WRONG: Mail's own address said: ${sts:0:120}"; echo "  To go back: bash ~/post/post-setup.sh --shared-address"; exit 1 ;;
    esac
    to=$(curl -sk -o /dev/null -w '%{http_code} %{redirect_url}' "${R[@]}" https://alexandria.lan/mail/ || true)
    [ "$to" = "302 https://alexandria.lan:$MAILPORT/mail/" ] && echo "  OK: https://alexandria.lan/mail/ forwards to port $MAILPORT (old bookmarks keep working)" \
        || { echo "WRONG: https://alexandria.lan/mail/ answered: $to"; exit 1; }
    api=$(curl -sk -o /dev/null -w '%{http_code}' "${R[@]}" https://alexandria.lan/api/post/state || true)
    [ "$api" = 404 ] && echo "  OK: Mail's data can't be reached from the library's own address" \
        || { echo "WRONG: https://alexandria.lan/api/post/state answered $api (should be 404)"; exit 1; }
    back=$(curl -sk -o /dev/null -w '%{http_code} %{redirect_url}' "${R[@]}" "https://alexandria.lan:$MAILPORT/search/" || true)
    [ "$back" = "302 https://alexandria.lan/search/" ] && echo "  OK: other pages opened on port $MAILPORT go back to the library" \
        || { echo "WRONG: https://alexandria.lan:$MAILPORT/search/ answered: $back"; exit 1; }
    font=$(curl -sk -o /dev/null -w '%{http_code}' "${R[@]}" "https://alexandria.lan:$MAILPORT/assets/fonts/atkinson-Regular.woff" || true)
    [ "$font" = 200 ] && echo "  OK: the fonts load on Mail's address" || echo "  WARNING: the fonts answered $font on port $MAILPORT (Mail still works, in the tablet's own font)"
else
    sts=$(curl -sk --resolve alexandria.lan:443:127.0.0.1 https://alexandria.lan/api/post/state || true)
    case "$sts" in
        *'"https":true'*) echo "  OK: https://alexandria.lan/mail/ allows sign-in" ;;
        *) echo "  WARNING: over https the state said: ${sts:0:120} (is HTTPS set up? NET-09)" ;;
    esac
fi

echo
as_post list
cat <<'EOF'

Next:
  * If there are no accounts yet:  bash ~/post/post-setup.sh --add-admin alex "Alex"
  * On a tablet: open https://alexandria.lan/mail/ , sign in, then the Admin tab: add the household, and give each
    tablet its owner under Devices (each tablet shows up there after someone signs in on it).
EOF
