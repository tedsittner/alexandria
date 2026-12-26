#!/usr/bin/env bash
# Mirror the Survivor Library's PDFs from the official site into staging/survivor/<category>/.
#   survivor.sh list   build the URL list from the category index (downloads no PDFs)
#   survivor.sh fetch  download everything in the list (resumable: rerun to continue)
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
OUT=$ALX_STAGING/survivor
mkdir -p "$OUT"
case "${1:-}" in
list)
  curl -sL https://www.survivorlibrary.com/index.php/main-category-index/ \
    | grep -o 'https://www.survivorlibrary.com/index.php/library-[^"/]*/' | sort -u > "$OUT/categories.txt"
  : > "$OUT/urls.txt"; : > "$OUT/aria2-input.txt"; dup=0
  while read -r cat; do
    name=${cat%/}; name=${name##*/library-}
    while read -r u; do
      if grep -qxF "$u" "$OUT/urls.txt"; then dup=$((dup+1)); continue; fi
      echo "$u" >> "$OUT/urls.txt"
      printf '%s\n  dir=%s/%s\n' "$u" "$OUT" "$name" >> "$OUT/aria2-input.txt"
    done < <(curl -sL "$cat" | grep -oi 'https://www.survivorlibrary.com/library/[^"]*\.pdf' | sort -u)
    sleep 1
  done < "$OUT/categories.txt"
  echo "categories: $(wc -l < "$OUT/categories.txt")   unique PDFs: $(wc -l < "$OUT/urls.txt")   cross-listed duplicates skipped: $dup"
  ;;
fetch)
  aria2c -i "$OUT/aria2-input.txt" -c -j 3 -x 1 --auto-file-renaming=false \
    --file-allocation=none --summary-interval=120 --console-log-level=warn \
    --log="$OUT/fetch.log" --log-level=notice
  ;;
*) echo "usage: $0 list|fetch" ;;
esac
