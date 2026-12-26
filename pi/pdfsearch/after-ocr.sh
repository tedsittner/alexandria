#!/usr/bin/env bash
# Everything that follows an OCR batch, in order, unattended. Start it now and it waits for ocr-batch.py to finish.
#
#   bash after-ocr.sh <pi address> --wait    # wait for the OCR to end, then do it all (leave the window open)
#   bash after-ocr.sh <pi address>            # do it now (stops if the OCR is still running)
#   (the address is the Pi's on Ethernet: $(piip) gives it)
#
#   1. manifest-check.py: look, then --fix --drop-orphans --no-add (as after batch 2). Stops for you instead if the
#      look finds more than 100 lines for files that have gone from staging.
#   2. caselaw-push.sh: manifest lines for the U.S. Reports PDFs (and anything else new under reference/caselaw),
#      copied to the Pi and checked there.
#   3. pdfindex.py: everything but the Survivor Library with 6 workers, then the Survivor Library with 2 (its big
#      scans thrash the Seagate).
#   4. One push: the OCR'd PDFs (ocr/topush.txt), MANIFEST.sha256, WORKBENCH-ONLY.txt and the search index; then the
#      files that actually copied are checked against the manifest on the Pi, and the index against its checksum here.
#   5. site-push.sh: the catalog (so the U.S. Reports appear on Law and records, and the counts update).
# Each step stops the script if it fails, saying which; fix that and run it again without --wait: finished steps are
# quick to repeat (they skip what's done). Never deletes anything here or on the Pi. Log: ~/after-ocr-<date>.log
set -uo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
PI=${1:?usage: after-ocr.sh <pi-address> [--wait]}
WAIT=0; [ "${2:-}" = "--wait" ] && WAIT=1
W=$ALX_WORKBENCH
S=$ALX_STAGING
CWF="$ALX_DELIVERY"
LOG=~/after-ocr-$(date +%Y%m%d-%H%M).log
SSH="ssh -o BatchMode=yes -o ConnectTimeout=10 -o HostKeyAlias=alexandria"
exec > >(tee -a "$LOG") 2>&1

say() { echo "$(date '+%a %H:%M') $*"; }
stop() { say "STOPPED at step $1: $2"; say "Fix that, then run: bash after-ocr.sh $PI   (log: $LOG)"; exit 1; }
ocr_running() { pgrep -f 'ocr-batch\.py' >/dev/null; }

OCRPY="$ALX_REPO/pi/pdfsearch/ocr-batch.py"
MCHECK="$ALX_REPO/acquire/shelves/manifest-check.py"
for f in "$OCRPY" "$MCHECK" "$ALX_REPO/catalog/pdfindex.py" "$ALX_REPO/catalog/site-push.sh" "$ALX_REPO/acquire/caselaw/caselaw-push.sh"; do
  [ -f "$f" ] || stop 0 "missing $f"
done

# ---------------------------------------------------------------- 0. wait
if ocr_running; then
  if [ $WAIT = 0 ]; then stop 0 "ocr-batch.py is still running (add --wait to wait for it)"; fi
  say "waiting for ocr-batch.py to finish (checking every 5 minutes; this window must stay open)"
  while ocr_running; do sleep 300; done
  say "ocr-batch.py has finished"
  sleep 60
fi
[ -f "$W/.alexandria-workbench" ] || stop 0 "the workbench drive is not mounted at $W"
$SSH "$ALX_PI_USER@$PI" 'mountpoint -q /srv/library' || stop 0 "can't reach the Pi at $PI over SSH, or /srv/library isn't mounted"
say "OCR batch 3, what is left:"
( cd "$(dirname "$OCRPY")" && python3 "$OCRPY" --batch ocr-batch3.txt --list 2>&1 | tail -4 )

# ---------------------------------------------------------------- 1. manifest
say "== 1. manifest check (look)"
LOOK=$(mktemp)
python3 "$MCHECK" 2>&1 | tee "$LOOK"
[ "${PIPESTATUS[0]}" = 0 ] || stop 1 "manifest-check.py failed"
orph=$(sed -n 's/^== 3\. lines for files not in staging: \([0-9]*\).*/\1/p' "$LOOK")
[ -n "$orph" ] || stop 1 "couldn't read the number of lines for missing files from manifest-check's output"
if [ "$orph" -gt 100 ]; then
  stop 1 "$orph manifest lines are for files no longer in staging - more than expected, so nothing was fixed. Look at $ALX_WORKBENCH/work/shelves/orphans.txt"
fi
say "== 1. manifest check (--fix --drop-orphans --no-add; $orph lines for missing files)"
python3 "$MCHECK" --fix --drop-orphans --no-add || stop 1 "manifest-check.py --fix failed"

# ---------------------------------------------------------------- 2. case law and U.S. Reports
say "== 2. case law and U.S. Reports to the Pi"
( cd "$ALX_REPO/acquire/caselaw" && bash caselaw-push.sh "$PI" ) || stop 2 "caselaw-push.sh failed"

# ---------------------------------------------------------------- 3. search index
say "== 3. PDF search index: everything but the Survivor Library"
( cd "$ALX_REPO/catalog" && python3 pdfindex.py --skip survivor/ --workers 6 --no-install ) || stop 3 "pdfindex.py failed (first pass)"
say "== 3. PDF search index: the Survivor Library, 2 workers"
( cd "$ALX_REPO/catalog" && python3 pdfindex.py --workers 2 ) || stop 3 "pdfindex.py failed (Survivor Library pass)"
IDX=$S/_system/search/pdf.sqlite
[ -f "$IDX" ] || stop 3 "the index wasn't copied to $IDX"

# ---------------------------------------------------------------- 4. one push
say "== 4. push: OCR'd PDFs, manifest, WORKBENCH-ONLY.txt, index"
TOPUSH=$W/work/pdfsearch/ocr/topush.txt
LIST=$(mktemp)
[ -f "$TOPUSH" ] && sed 's#^\./##' "$TOPUSH" | sort -u | while read -r p; do [ -f "$S/$p" ] && printf '%s\n' "$p"; done > "$LIST"
printf '%s\n' MANIFEST.sha256 WORKBENCH-ONLY.txt _system/search/pdf.sqlite >> "$LIST"
say "   $(wc -l < "$LIST") files to compare (rsync copies only the ones that changed)"
COPIED=$(mktemp)
( cd "$S" && rsync -aR --partial --files-from="$LIST" --info=progress2 -e "$SSH" \
    --log-file="$COPIED.log" --log-file-format='COPIED %n' \
    --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r . "$ALX_PI_USER@$PI:/srv/library/" ) || stop 4 "rsync failed - run again to resume"
sed -n 's/^.*\] COPIED //p' "$COPIED.log" > "$COPIED"
grep -v '/$' "$COPIED" | grep -vx -e MANIFEST.sha256 -e WORKBENCH-ONLY.txt -e _system/search/pdf.sqlite > "$COPIED.pdfs" || true
say "   copied $(wc -l < "$COPIED.pdfs") PDFs"
if [ -s "$COPIED.pdfs" ]; then
  python3 - "$S/MANIFEST.sha256" "$COPIED.pdfs" > "$COPIED.check" <<'EOF'
import sys
want = {l.rstrip("\n") for l in open(sys.argv[2], encoding="utf-8", errors="surrogateescape")}
for ln in open(sys.argv[1], encoding="utf-8", errors="surrogateescape"):
    p = ln.rstrip("\n")[66:]
    p2 = p[2:] if p.startswith("./") else p
    if p2 in want:
        print(ln.rstrip("\n")[:66] + p2)
EOF
  n_lines=$(wc -l < "$COPIED.check"); n_pdfs=$(wc -l < "$COPIED.pdfs")
  [ "$n_lines" = "$n_pdfs" ] || say "   note: $n_pdfs PDFs copied but $n_lines have manifest lines"
  scp -q -o HostKeyAlias=alexandria "$COPIED.check" "$ALX_PI_USER@$PI:/tmp/after-ocr-check.sha256" || stop 4 "couldn't send the check list"
  $SSH "$ALX_PI_USER@$PI" 'cd /srv/library && sha256sum -c --quiet /tmp/after-ocr-check.sha256' || stop 4 "a copied PDF didn't match the manifest on the Pi - run again"
  say "   all copied PDFs match"
fi
here=$(sha256sum "$IDX" | cut -c1-64)
there=$($SSH "$ALX_PI_USER@$PI" 'sha256sum /srv/library/_system/search/pdf.sqlite' | cut -c1-64)
[ "$here" = "$there" ] || stop 4 "the search index on the Pi doesn't match the one here - run again"
say "   search index matches ($(du -h "$IDX" | cut -f1))"

# ---------------------------------------------------------------- 5. catalog
say "== 5. catalog"
( cd "$ALX_REPO/catalog" && ./site-push.sh ) || stop 5 "site-push.sh failed"

say "ALL DONE. Check on a tablet: Law and records > US Reports, and a Search > text search for words from an OCR'd book."
say "Then start the next OCR night as usual. Log: $LOG"
