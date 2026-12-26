#!/usr/bin/env bash
# Put the case-law book (and any U.S. Reports PDFs already downloaded) on the Pi, over Ethernet.
#
#   bash caselaw-push.sh $(piip)            # copy and verify
#   bash caselaw-push.sh $(piip) --dry-run  # say what would happen, change nothing
#
# 1. Refuses to run while ocr-batch.py is running (manifest lines are only added between OCR runs).
# 2. Adds MANIFEST.sha256 lines for the new files on the workbench (files already listed are skipped).
# 3. rsyncs the files and the manifest to /srv/library, then checks just those lines on the Pi.
# Never deletes anything, here or on the Pi. Safe to re-run.
set -uo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
PI=${1:?usage: caselaw-push.sh <pi-ip> [--dry-run]}
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
S=$ALX_STAGING
SSH="ssh -o BatchMode=yes -o ConnectTimeout=10 -o HostKeyAlias=alexandria"

running=$(pgrep -f 'ocr-batch\.py' || true)
if [ -n "$running" ]; then
  echo "STOP: ocr-batch.py is running (pid $running). Stop it with Ctrl-C in its window, then run this again."
  exit 1
fi
[ -f "$S/MANIFEST.sha256" ] || { echo "STOP: $S/MANIFEST.sha256 not found - is the workbench drive mounted?"; exit 1; }
cd "$S" || exit 1
$SSH "$ALX_PI_USER@$PI" 'mountpoint -q /srv/library' || { echo "STOP: can't reach the Pi at $PI, or /srv/library isn't mounted"; exit 1; }

mapfile -t FILES < <(ls reference/caselaw/caselaw_en_*.zim reference/caselaw/us-reports/*.pdf 2>/dev/null)
[ ${#FILES[@]} -gt 0 ] || { echo "STOP: nothing in $S/reference/caselaw yet"; exit 1; }
listed=$(cut -d' ' -f3- MANIFEST.sha256)
NEW=()
for f in "${FILES[@]}"; do
  if ! printf '%s\n' "$listed" | grep -qxF -- "$f"; then NEW+=("$f"); fi
done
total=$(du -cb "${FILES[@]}" | tail -1 | cut -f1)
printf "%d files (%s GB), %d not yet in MANIFEST.sha256\n" ${#FILES[@]} "$(awk -v b="$total" 'BEGIN{printf "%.2f", b/1e9}')" ${#NEW[@]}
if [ $DRY = 1 ]; then
  printf '  would add: %s\n' "${NEW[@]:0:10}"
  echo "Dry run: nothing changed."
  exit 0
fi

if [ ${#NEW[@]} -gt 0 ]; then
  echo "== checksumming ${#NEW[@]} new files (the book takes a minute or two)"
  cp -p MANIFEST.sha256 "MANIFEST.sha256.before-caselaw-$(date +%Y%m%d-%H%M%S)"
  for f in "${NEW[@]}"; do sha256sum -- "$f" >> MANIFEST.sha256 || { echo "STOP: sha256sum failed on $f"; exit 1; }; done
fi

echo "== copying to the Pi"
rsync -aR --partial --human-readable --info=progress2 -e "$SSH" --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r \
  "${FILES[@]}" MANIFEST.sha256 "$ALX_PI_USER@$PI:/srv/library/" || { echo "STOP: rsync failed - run this again to resume"; exit 1; }

echo "== verifying on the Pi"
printf '%s\n' "${FILES[@]}" > /tmp/caselaw-files.txt
scp -q -o HostKeyAlias=alexandria /tmp/caselaw-files.txt "$ALX_PI_USER@$PI:/tmp/caselaw-files.txt"
$SSH "$ALX_PI_USER@$PI" 'cd /srv/library && grep -F -f /tmp/caselaw-files.txt MANIFEST.sha256 | sha256sum -c --quiet && echo "  all OK"' \
  || { echo "STOP: a file didn't match its checksum on the Pi - run this again"; exit 1; }
echo "Done. Next, on the Pi: kiwix-setup.sh (so Kiwix knows the new book), then alx-chrome-setup.sh, then the catalog update."
