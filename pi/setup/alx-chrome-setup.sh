#!/usr/bin/env bash
# Give the library's own-server pages the November 2026 colors and fonts, without changing those programs:
# nginx adds a stylesheet link to the pages on the way out (sub_filter). Covers:
#   /weather/          the weather stations page (weather.service)
#   /kiwix/viewer      Kiwix's reader: its top bar (the books' own pages are not touched)
#   /kiwix/search      Kiwix's search results, plus a trail back to the library
#                      (the trail starts "Alexandria", like every page: 3 Nov 2026)
#   /kiwix/            sent to the library's Books page; Kiwix's own library stays at /kiwix/?library=1
#   bash ~/alx-chrome-setup.sh            set up (safe to re-run; run it with ssh -t so sudo can ask)
#   bash ~/alx-chrome-setup.sh --undo     put nginx back as it was before the last run
# Backups go to /etc/nginx/alx-backup/. Run on the Pi.
set -uo pipefail
SITE=/etc/nginx/sites-available/alexandria
KIWIX=/etc/nginx/snippets/kiwix.conf
MAPCONF=/etc/nginx/conf.d/alx-chrome.conf
SNIP=/etc/nginx/snippets/alx-chrome.conf
BK=/etc/nginx/alx-backup
STAMP=$(date +%Y%m%d-%H%M%S)

if ! sudo -v; then
    echo "STOP: sudo needs your password; run this as:  ssh -t ... \"bash ~/alx-chrome-setup.sh\""
elif [ "${1:-}" = "--undo" ]; then
    last=$(ls -1t "$BK"/alexandria.* 2>/dev/null | head -1)
    lastk=$(ls -1t "$BK"/kiwix.conf.* 2>/dev/null | head -1)
    if [ -z "$last" ]; then echo "STOP: no backup of $SITE in $BK"; else
        sudo cp "$last" "$SITE"
        [ -n "$lastk" ] && sudo cp "$lastk" "$KIWIX"
        for f in "$MAPCONF" "$SNIP"; do [ -e "$f" ] && sudo mv "$f" "$BK/$(basename "$f").removed-$STAMP"; done
        if sudo nginx -t 2>/dev/null; then sudo systemctl reload nginx; echo "== put back: $SITE from $last${lastk:+, $KIWIX from $lastk}"
        else echo "STOP: nginx -t failed after undo:"; sudo nginx -t; fi
    fi
elif [ ! -f "$SITE" ] || [ ! -f "$KIWIX" ]; then
    echo "STOP: $SITE or $KIWIX not found"
else
    echo "== 1. nginx settings"
    sudo mkdir -p "$BK"
    sudo cp "$SITE" "$BK/alexandria.$STAMP"
    sudo cp "$KIWIX" "$BK/kiwix.conf.$STAMP"
    sudo tee "$MAPCONF" >/dev/null <<'EOF'
# Alexandria: what nginx adds to pages of the library's own servers (used by snippets/alx-chrome.conf).
# Every other page gets "" and passes through unchanged.
map $uri $alx_chrome {
    default "";
    ~^/weather/(index\.html)?$ '<link rel="stylesheet" href="/assets/alx-apps.css"><style>:root,:root:not([data-theme="light"]),:root[data-theme="dark"]{--tape:#90b56f;--accent:#90b56f;--tint:color-mix(in srgb,#90b56f 13%,#1b2c40)}</style>';
    ~^/kiwix/viewer$ '<script src="/assets/theme.js"></script><link rel="stylesheet" href="/assets/alx-kiwix.css">';
    ~^/kiwix/search '<meta name="viewport" content="width=device-width,initial-scale=1"><script src="/assets/theme.js"></script><link rel="stylesheet" href="/assets/alx-kiwix.css">';
}
map $uri $alx_kbar {
    default "";
    ~^/kiwix/search '<nav class="alx-kbar"><a href="/">Alexandria</a><span>/</span><a href="/books/">Books</a><span>/</span><span>Search</span></nav>';
}
# Kiwix compresses its pages, and nginx can only add to uncompressed ones: ask Kiwix for these two uncompressed
# (nginx still compresses them for the tablet). Everything else Kiwix sends is asked for as the browser asked.
map $uri $alx_kiwix_ae {
    default $http_accept_encoding;
    ~^/kiwix/(viewer|search) "";
}
EOF
    sudo tee "$SNIP" >/dev/null <<'EOF'
# Alexandria: add the library's look to the pages listed in conf.d/alx-chrome.conf.
sub_filter '</head>' '$alx_chrome</head>';
sub_filter '<div class="header">' '$alx_kbar<div class="header">';
sub_filter_once on;
# Kiwix's own library page: the library's Books page replaces it; /kiwix/?library=1 still reaches Kiwix's.
location = /kiwix/ {
    if ($args = "") { return 302 /books/; }
    proxy_pass http://127.0.0.1:8080;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_buffering off;
}
EOF
    res=$(sudo python3 - "$SITE" "$KIWIX" <<'PY'
import sys, re
site, kiwix = sys.argv[1], sys.argv[2]
s = open(site).read()
line = "include snippets/alx-chrome.conf;"
n = 0
if line not in s:
    def add(m):
        global n
        n += 1
        return m.group(0) + "\n" + m.group(1) + line
    s = re.sub(r"^([ \t]*)include snippets/kiwix\.conf;", add, s, flags=re.M)
    open(site, "w").write(s)
k = open(kiwix).read()
hdr = "proxy_set_header Accept-Encoding $alx_kiwix_ae;"
kn = 0
if hdr not in k:
    k, kn = re.subn(r"^([ \t]*)proxy_set_header Host \$host;", lambda m: m.group(0) + "\n" + m.group(1) + hdr, k, count=1, flags=re.M)
    open(kiwix, "w").write(k)
print(n, kn)
PY
)
    echo "  server blocks given the include: ${res%% *} (0 = already there); kiwix.conf header added: ${res##* } (0 = already there)"
    echo "== 2. check and reload"
    if ! sudo nginx -t 2>/tmp/alx-nginx-t.txt; then
        echo "STOP: nginx -t failed; putting everything back:"; cat /tmp/alx-nginx-t.txt
        sudo cp "$BK/alexandria.$STAMP" "$SITE"; sudo cp "$BK/kiwix.conf.$STAMP" "$KIWIX"
        for f in "$MAPCONF" "$SNIP"; do [ -e "$f" ] && sudo mv "$f" "$BK/$(basename "$f").failed-$STAMP"; done
        sudo nginx -t && echo "  nginx is as it was"
    else
        sudo systemctl reload nginx
        w=""; v=""; r=""
        for i in 1 2 3 4 5 6 7 8 9 10; do          # reload is asynchronous: poll for the new behavior
            page=$(curl -s -H 'Accept-Encoding: gzip' --compressed http://127.0.0.1/kiwix/viewer || true)
            case "$page" in *alx-kiwix.css*) v=1;; esac
            loc=$(curl -s -o /dev/null -w '%{redirect_url}' http://127.0.0.1/kiwix/ || true)
            case "$loc" in */books/) r=1;; esac
            page=$(curl -s -H 'Accept-Encoding: identity' http://127.0.0.1/weather/ || true)
            case "$page" in *alx-apps.css*) w=1;; esac
            [ -n "$v" ] && [ -n "$r" ] && break
            sleep 1
        done
        echo "   Kiwix reader bar styled:      ${v:+yes}${v:-NO}"
        echo "   /kiwix/ goes to Books:        ${r:+yes}${r:-NO}"
        echo "   weather page styled:          ${w:+yes}${w:-NO (is weather.service running?)}"
        echo "   home page answers $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/), a book page answers $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/kiwix/catalog/v2/root.xml)"
        echo "== done (undo with: bash ~/alx-chrome-setup.sh --undo)"
    fi
fi
