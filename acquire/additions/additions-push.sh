#!/usr/bin/env bash
# Put the files additions-fetch.py downloaded on the Pi, over Ethernet, and check them there.
#
#   bash additions-push.sh $(piip)            # add manifest lines, copy, verify
#   bash additions-push.sh $(piip) --dry-run  # say what would happen, change nothing
#
# Reads /mnt/workbench/work/additions/new-files.txt. Refuses to run while ocr-batch.py is running. Adds
# MANIFEST.sha256 lines only for files not yet listed (either path form, ./x or x), keeps a copy of the
# manifest first, rsyncs the files plus the manifest to /srv/library, then checks just those lines on the Pi.
# Never deletes anything. Safe to re-run. Afterwards: kiwix-setup.sh + alx-chrome-setup.sh on the Pi (new
# Kiwix books), then the catalog update and site-push.sh.
set -uo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
PI=${1:?usage: additions-push.sh <pi-ip> [--dry-run]}
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
S=$ALX_STAGING
LIST=$ALX_WORKBENCH/work/additions/new-files.txt
SSH="ssh -o BatchMode=yes -o ConnectTimeout=10 -o HostKeyAlias=alexandria"

running=$(pgrep -f 'ocr-batch\.py' || true)
if [ -n "$running" ]; then echo "STOP: ocr-batch.py is running (pid $running); stop it first."; exit 1; fi
[ -f "$S/MANIFEST.sha256" ] || { echo "STOP: $S/MANIFEST.sha256 not found - is the workbench drive mounted?"; exit 1; }
[ -s "$LIST" ] || { echo "STOP: $LIST is empty - run additions-fetch.py first"; exit 1; }
cd "$S" || exit 1
$SSH "$ALX_PI_USER@$PI" 'mountpoint -q /srv/library' || { echo "STOP: can't reach the Pi at $PI, or /srv/library isn't mounted"; exit 1; }

mapfile -t FILES < <(while IFS= read -r p; do [ -n "$p" ] && [ -f "$p" ] && printf '%s\n' "$p"; done < "$LIST")
missing=$(( $(grep -c . "$LIST") - ${#FILES[@]} ))
[ $missing -gt 0 ] && echo "note: $missing listed files are no longer in staging and are skipped"
NEW=$(mktemp)
cut -c67- MANIFEST.sha256 | sed 's#^\./##' | sort -u > "$NEW.listed"
printf '%s\n' "${FILES[@]}" | sort -u | comm -23 - "$NEW.listed" > "$NEW"
total=$(printf '%s\0' "${FILES[@]}" | du -cb --files0-from=- | tail -1 | cut -f1)
printf "%d files (%s GB), %d not yet in MANIFEST.sha256\n" ${#FILES[@]} "$(awk -v b="$total" 'BEGIN{printf "%.2f", b/1e9}')" "$(wc -l < "$NEW")"
if [ $DRY = 1 ]; then head -15 "$NEW" | sed 's/^/  would add: /'; echo "Dry run: nothing changed."; exit 0; fi

if [ -s "$NEW" ]; then
  echo "== checksumming $(wc -l < "$NEW") new files"
  cp -p MANIFEST.sha256 "MANIFEST.sha256.before-additions-$(date +%Y%m%d-%H%M%S)"
  while IFS= read -r f; do sha256sum -- "$f" >> MANIFEST.sha256 || { echo "STOP: sha256sum failed on $f"; exit 1; }; done < "$NEW"
fi

# Files already listed whose content has changed since (a website copied again rewrites its pages): bring their lines up
# to date. Only small files are rechecked: the large ones (PDFs, ZIMs) are never downloaded twice.
python3 - MANIFEST.sha256 "$LIST" <<'PY' || { echo "STOP: couldn't update the manifest lines for changed files"; exit 1; }
import hashlib, os, shutil, sys, time
man, lst = sys.argv[1], sys.argv[2]
want = {l.rstrip("\n") for l in open(lst, encoding="utf-8", errors="surrogateescape") if l.strip()}
lines = open(man, encoding="utf-8", errors="surrogateescape").read().split("\n")
changed = []
for i, ln in enumerate(lines):
    p = ln[66:]
    p2 = p[2:] if p.startswith("./") else p
    if p2 in want and os.path.isfile(p2) and os.path.getsize(p2) <= 20e6:
        h = hashlib.sha256(open(p2, "rb").read()).hexdigest()
        if h != ln[:64]:
            lines[i] = h + ln[64:]
            changed.append(p2)
if changed:
    shutil.copy2(man, man + ".before-additions-" + time.strftime("%Y%m%d-%H%M%S") + "-changed")
    tmp = man + ".tmp"
    open(tmp, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
    os.replace(tmp, man)
    print("== %d listed files had changed; their manifest lines are updated (e.g. %s)" % (len(changed), changed[0]))
PY

echo "== copying to the Pi"
printf '%s\n' "${FILES[@]}" MANIFEST.sha256 > "$NEW.push"
rsync -aR --partial --human-readable --info=progress2 --files-from="$NEW.push" -e "$SSH" \
  --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r . "$ALX_PI_USER@$PI:/srv/library/" || { echo "STOP: rsync failed - run this again to resume"; exit 1; }

echo "== verifying on the Pi"
python3 - MANIFEST.sha256 "$NEW.push" > "$NEW.check" <<'PY'
import sys
want = {l.rstrip("\n") for l in open(sys.argv[2], encoding="utf-8", errors="surrogateescape")}
for ln in open(sys.argv[1], encoding="utf-8", errors="surrogateescape"):
    p = ln.rstrip("\n")[66:]
    p2 = p[2:] if p.startswith("./") else p
    if p2 in want:
        print(ln.rstrip("\n")[:66] + p2)
PY
scp -q -o HostKeyAlias=alexandria "$NEW.check" "$ALX_PI_USER@$PI:/tmp/additions-check.sha256"
$SSH "$ALX_PI_USER@$PI" 'cd /srv/library && sha256sum -c --quiet /tmp/additions-check.sha256 && echo "  all OK"' \
  || { echo "STOP: a file didn't match its checksum on the Pi - run this again"; exit 1; }
echo "Done: $(wc -l < "$NEW.check") files checked on the Pi."
echo "Next, on the Pi: kiwix-setup.sh (new Kiwix books), then alx-chrome-setup.sh; then the catalog update and site-push.sh."
