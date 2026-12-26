#!/usr/bin/env bash
# Install the map page from this repo into the library site, with this site's two places filled in, then push.
#   bash apps/map/map-install.sh             install into staging, then catalog/site-push.sh
#   bash apps/map/map-install.sh --no-push   install into staging only
# The page in the repo (apps/map/index.html) has {{MAP_A_LAT}}-style placeholders; the values come from
# site.local.env (ALX_MAP_A_* and ALX_MAP_B_*, see site.example.env). The page it replaces is backed up to
# <workbench>/work/site-backup/map-<time>.html, and the .gz copy is refreshed so nginx (gzip_static) can't keep
# serving the old page.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CFG="$ROOT/catalog/sitecfg.py"
_alx=$(python3 "$CFG" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }
eval "$_alx"
SRC="$HERE/index.html"
DST="$ALX_STAGING/site/map/index.html"

workbench check >/dev/null || { echo "STOP: the workbench drive isn't mounted at $ALX_WORKBENCH"; exit 1; }
NEW=$(python3 "$CFG" --fill < "$SRC")
left=$(printf '%s' "$NEW" | grep -o '{{[A-Z][A-Z0-9_]*}}' | sort -u | tr '\n' ' ' || true)
[ -z "$left" ] || { echo "STOP: these placeholders have no value in site.local.env: $left"; exit 1; }

mkdir -p "$(dirname "$DST")"
if [ -f "$DST" ] && cmp -s <(printf '%s\n' "$NEW") "$DST"; then
    echo "== the site already has this page"
else
    if [ -f "$DST" ]; then
        mkdir -p "$ALX_WORKBENCH/work/site-backup"
        b="$ALX_WORKBENCH/work/site-backup/map-$(date +%Y%m%d-%H%M%S).html"
        cp -p "$DST" "$b"
        echo "== old page backed up to $b"
    fi
    printf '%s\n' "$NEW" > "$DST"
    gzip -9 -n -c "$DST" > "$DST.gz"
    echo "== page installed: $DST (+ .gz)"
fi
[ "${1:-}" = "--no-push" ] && exit 0
bash "$ROOT/catalog/site-push.sh"
echo "== done. On a tablet or iPhone open https://$ALX_HOSTNAME/map/ and tap My location (outdoors for the first fix)."
