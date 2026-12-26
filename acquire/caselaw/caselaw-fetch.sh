#!/usr/bin/env bash
# Download CourtListener's quarterly bulk files (public domain, Free Law Project) for the case-law book.
# Runs in WSL. Files go to /mnt/workbench/work/caselaw/raw (outside staging: nothing here is pushed to the Pi).
#
#   bash caselaw-fetch.sh            # download (resumes partial files; safe to rerun)
#   bash caselaw-fetch.sh --check    # only report what is there and what is missing
#
# About 63.5 GB in all; the opinions file alone is 55.3 GB. Nothing is decompressed here.
set -u
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
gb() { awk -v b="$1" 'BEGIN{printf "%.2f", b/1e9}'; }
SNAP="2026-09-30"
BASE="https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/bulk-data"
RAW="${CASELAW_RAW:-$ALX_WORKBENCH/work/caselaw/raw}"

# name -> size in bytes, from the bucket listing of 30 Sep 2026
declare -A SIZE=(
  [courts]=81226
  [citations]=127468518
  [citation-map]=533110848
  [opinion-clusters]=2467613433
  [dockets]=5144011100
  [opinions]=55252643429
)
ORDER="courts citations citation-map opinion-clusters dockets opinions"

check_only=0
[ "${1:-}" = "--check" ] && check_only=1

mkdir -p "$RAW" || { echo "STOP: can't create $RAW"; exit 1; }
cd "$RAW" || { echo "STOP: can't open $RAW"; exit 1; }

need=0
for n in $ORDER; do
  f="$n-$SNAP.csv.bz2"
  have=$(stat -c %s "$f" 2>/dev/null || echo 0)
  part=$(stat -c %s "$f.part" 2>/dev/null || echo 0)
  if [ "$have" != "${SIZE[$n]}" ]; then need=$(( need + SIZE[$n] - part )); fi
done
free=$(df -B1 --output=avail "$RAW" | tail -1 | tr -d ' ')
printf "Folder: %s\nStill to download: %s GB   Free on this drive: %s GB\n" "$RAW" "$(gb $need)" "$(gb $free)"

if [ $check_only = 0 ] && [ "$free" -lt $(( need + 30000000000 )) ]; then
  echo "STOP: need the download plus about 30 GB of working room (the extract and the book)."
  exit 1
fi

ok=0; bad=0
for n in $ORDER; do
  f="$n-$SNAP.csv.bz2"
  want=${SIZE[$n]}
  have=$(stat -c %s "$f" 2>/dev/null || echo 0)
  if [ "$have" = "$want" ]; then
    printf "  have  %-38s %8s GB\n" "$f" "$(gb $want)"; ok=$((ok+1)); continue
  fi
  if [ $check_only = 1 ]; then
    part=$(stat -c %s "$f.part" 2>/dev/null || echo 0)
    printf "  MISSING %-36s %8s GB (%s GB partial)\n" "$f" "$(gb $want)" "$(gb $part)"
    bad=$((bad+1)); continue
  fi
  printf "  fetch %-38s %8s GB\n" "$f" "$(gb $want)"
  curl -fL --retry 20 --retry-delay 30 --retry-all-errors -C - -o "$f.part" "$BASE/$f"
  have=$(stat -c %s "$f.part" 2>/dev/null || echo 0)
  if [ "$have" = "$want" ]; then
    mv "$f.part" "$f"; ok=$((ok+1))
  else
    echo "  !! $f stopped at $have of $want bytes - run this script again to resume"; bad=$((bad+1))
  fi
done
echo "Done: $ok of 6 files complete, $bad not yet."
[ $bad = 0 ] && echo "Next: python3 caselaw_extract.py"
