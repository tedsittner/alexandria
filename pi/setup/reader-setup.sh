#!/usr/bin/env bash
# Make nginx on the Alexandria Pi serve the e-book reader (/read/) and PDF viewer (/pdfjs/) correctly (APP-06).
# The PDF viewer is made of JavaScript modules (.mjs) and WebAssembly (.wasm); browsers refuse to run them
# unless nginx labels them with the right type. Safe to re-run. Run it after site-push.sh has pushed the site.
set -euo pipefail

SITE=/srv/library/site
CONF=/etc/nginx/conf.d/alexandria-types.conf

mountpoint -q /srv/library || { echo "STOP: /srv/library is not mounted"; exit 1; }
[ -f "$SITE/pdfjs/web/viewer.html" ] && [ -f "$SITE/read/index.html" ] || { echo "STOP: push the site first (site-push.sh) - the readers aren't on the Pi yet"; exit 1; }
sudo -v

echo "== 1. file types"
need=""; added=0
grep -qE '[[:space:]]mjs[[:space:];]' /etc/nginx/mime.types || need="$need    text/javascript mjs;\n"
grep -qE '[[:space:]]wasm[[:space:];]' /etc/nginx/mime.types || need="$need    application/wasm wasm;\n"
grep -qE '[[:space:]]ftl[[:space:];]' /etc/nginx/mime.types || need="$need    text/plain ftl;\n"
if [ -n "$need" ]; then
    printf "# Added for the Alexandria readers (reader-setup.sh): types missing from mime.types\ntypes {\n$need}\n" | sudo tee "$CONF" >/dev/null
    echo "  added to $CONF:"; sed 's/^/    /' "$CONF"
    added=1
else
    echo "  mime.types already knows .mjs, .wasm and .ftl"
fi
if ! sudo nginx -t 2>/tmp/nginx-test.txt; then
    cat /tmp/nginx-test.txt
    [ -f "$CONF" ] && sudo rm -v "$CONF"
    echo "STOP: nginx rejected the change; it has been taken back out"; exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: the old workers keep answering for a moment, so wait for the new ones
printf '  waiting for nginx to pick up the change'
for i in $(seq 1 30); do
    curl -s -o /dev/null -w '%{content_type}' http://127.0.0.1/pdfjs/build/pdf.mjs | grep -qi javascript && break
    printf '.'; sleep 1
done
echo

echo "== 2. check what browsers will get"
bad=0
check() {   # url  expected-type-pattern
    local got code
    got=$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "http://127.0.0.1$1")
    code=${got%% *}
    if [ "$code" = 200 ] && echo "$got" | grep -qiE "$2"; then echo "  ok    $got  $1"
    else echo "  WRONG $got  $1   (wanted 200 and $2)"; bad=$((bad + 1)); fi
}
check /read/                                   'text/html'
check /read/read.js                            'javascript'
check /read/foliate/view.js                    'javascript'
check /pdfjs/web/viewer.html                   'text/html'
check /pdfjs/web/viewer.mjs                    'javascript'
check /pdfjs/build/pdf.mjs                     'javascript'
check /pdfjs/build/pdf.worker.mjs              'javascript'
check /pdfjs/web/wasm/openjpeg.wasm            'application/wasm'
check /pdfjs/web/locale/en-US/viewer.ftl       'text/'
gz=$(curl -s -o /dev/null -H 'Accept-Encoding: gzip' -w '%{size_download}' http://127.0.0.1/pdfjs/build/pdf.worker.mjs)
echo "  PDF worker sent compressed: $gz bytes (about 2.4 MB uncompressed)"

# one real file through each reader's path
enc() { python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$1"; }
pdf=$(cd /srv/library && find reference -name '*.pdf' -size +1M -print -quit 2>/dev/null || true)
epub=$(cd /srv/library && find culture -name '*.epub' -not -path '*/_extra-copies/*' -print -quit 2>/dev/null || true)
if [ -n "$pdf" ]; then
    check "/files/$(enc "$pdf")" 'application/pdf'
    range=$(curl -s -o /dev/null -r 0-1023 -w '%{http_code}' "http://127.0.0.1/files/$(enc "$pdf")")
    echo "  partial download of a PDF (lets big PDFs open fast): $range (want 206)"
fi
if [ -n "$epub" ]; then check "/files/$(enc "$epub")" 'epub|zip|octet'; fi

# the catalog's own pages must still come through as before; if not, take the change back out
check /                                        'text/html'
check /assets/app.css                          'text/css'
if [ "$bad" != 0 ] && [ "$added" = 1 ]; then
    echo "  where nginx sets file types (for diagnosis):"
    sudo nginx -T 2>/dev/null | grep -nE '^[[:space:]]*(types|default_type|include[[:space:]].*mime|# configuration file)' | sed 's/^/    /' || true
    sudo rm -v "$CONF"; sudo systemctl reload nginx
    echo "  took $CONF back out because something above failed"
fi

if [ "$bad" = 0 ]; then echo "== done: open a book or PDF from http://alexandria.lan/ on the library WiFi"
else echo "== $bad check(s) failed - send the lines marked WRONG"; fi
