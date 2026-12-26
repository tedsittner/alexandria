#!/usr/bin/env bash
# Night sky pages: copy them into staging/site/sky with this site's places filled in, then build and push.
#   bash apps/sky/install.sh             install, then catalog/site-push.sh
#   bash apps/sky/install.sh --no-push   install into staging only
# The places (ALX_HOME_A_*, ALX_HOME_B_*, including ALX_HOME_*_ELEV_M) come from site.local.env. Files with
# {{...}} placeholders are filled in and get a fresh .gz copy. The catalog build gives the pages the library's look.
# Nothing is deleted: if staging/site/sky already exists it is copied to <workbench>/work/site-backup/sky-<time> first.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CFG="$ROOT/catalog/sitecfg.py"
_alx=$(python3 "$CFG" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }
eval "$_alx"
SITE="$ALX_STAGING/site"
DEST="$SITE/sky"

if ! workbench check >/dev/null; then echo "STOP: the workbench drive is not mounted"; exit 1; fi
[ -d "$SITE" ] || { echo "STOP: $SITE is missing - build the catalog first"; exit 1; }
(cd "$HERE/site/sky" && md5sum --quiet -c "$HERE/MD5SUMS") || { echo "STOP: the pages here don't match MD5SUMS"; exit 1; }

TMP=$(mktemp -d)
cp -r "$HERE/site/sky/." "$TMP/"
n=0
while IFS= read -r -d '' f; do
    python3 "$CFG" --fill < "$f" > "$f.filled" && mv "$f.filled" "$f"
    left=$(grep -o '{{[A-Z][A-Z0-9_]*}}' "$f" | sort -u | tr '\n' ' ' || true)
    [ -z "$left" ] || { echo "STOP: $(basename "$f") still has $left - add them to site.local.env"; exit 1; }
    gzip -9 -n -c "$f" > "$f.gz"
    n=$((n + 1))
done < <(grep -rlZ --include='*.html' --include='*.js' '{{[A-Z][A-Z0-9_]*}}' "$TMP")
echo "== filled in this site's places in $n file(s)"

if [ -d "$DEST" ]; then
    BAK="$ALX_WORKBENCH/work/site-backup/sky-$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$BAK" && cp -a "$DEST/." "$BAK/" && echo "== backed up the old pages to $BAK"
fi
mkdir -p "$DEST"
# Files that are already identical are left alone (a read-only copy that hasn't changed is not an error).
bad=0; n=0
while IFS= read -r -d '' f; do
    rel=${f#"$TMP/"}
    if cmp -s "$f" "$DEST/$rel"; then continue; fi
    mkdir -p "$(dirname "$DEST/$rel")"
    if cp "$f" "$DEST/$rel"; then n=$((n + 1)); else bad=$((bad + 1)); fi
done < <(find "$TMP" -type f -print0)
rm -rf "$TMP"
if [ "$bad" -gt 0 ]; then
    echo "STOP: $bad file(s) could not be replaced (see above) - nothing pushed. Check their permissions with ls -l."
    exit 1
fi
echo "== $n file(s) new or changed in $DEST ($(du -sh "$DEST" | cut -f1)); the rest were already the same"
[ "${1:-}" = "--no-push" ] && exit 0
bash "$ROOT/catalog/site-push.sh"
