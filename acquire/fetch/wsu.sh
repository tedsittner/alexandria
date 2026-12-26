#!/bin/bash
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
D=$ALX_STAGING/reference/wsu-extension
UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'
mkdir -p "$D/pdf" "$D/html"
case "$1" in
list)
  : > "$D/products.tsv"
  for p in $(seq 1 13); do
    curl -s -A "$UA" "https://pubs.extension.wsu.edu/wp-json/wc/store/v1/products?per_page=100&page=$p" | python3 -c 'import sys,json
for x in json.load(sys.stdin): print("\t".join([str(x["id"]), (x["sku"] or "").replace("/","-"), x["prices"]["price"], x["permalink"], x["name"].replace("\t"," ")]))' >> "$D/products.tsv"
    sleep 1
  done
  echo "products: $(wc -l < "$D/products.tsv")   free: $(awk -F'\t' '$3=="0"' "$D/products.tsv" | wc -l)" ;;
fetch)
  awk -F'\t' '$3=="0" && $2!=""' "$D/products.tsv" | while IFS=$'\t' read id sku price url name; do
    f="$D/pdf/$sku.pdf"; [ -s "$f" ] && continue
    ok=
    for base in https://cru.cahe.wsu.edu http://cru.cahe.wsu.edu; do
      if curl -sfL -A "$UA" --max-time 120 -o "$f.part" "$base/CEPublications/$sku/$sku.pdf" && [ "$(head -c4 "$f.part")" = "%PDF" ]; then mv "$f.part" "$f"; ok=1; break; fi
    done
    rm -f "$f.part"
    if [ -n "$ok" ]; then echo "PDF   $sku"
    else h="$D/html/$sku.html"; [ -s "$h" ] || curl -sfL -A "$UA" --max-time 60 -o "$h" "$url"; echo "HTML  $sku"; fi
    sleep 1
  done
  echo "=== wsu fetch done $(date +%H:%M)" ;;
esac
