#!/usr/bin/env bash
# Fetch the small "draft" models for the Ask Alex speed test and copy them to the Pi over Ethernet. Runs in WSL.
#   bash pi/llm/draft-fetch.sh              download (resumes), checksum, push, verify on the Pi
#   bash pi/llm/draft-fetch.sh --manifest   later, once no OCR batch is running: add their lines
#                                                                       to MANIFEST.sha256 and push the manifest
# Qwen3 0.6B (Apache-2.0, GGUF by unsloth) shares the 4B model's vocabulary, so llama.cpp can use it to guess a few words
# ahead that the 4B model then checks in one go ("speculative decoding"). The answers don't change, only the speed.
# Two formats, to see which helps more on the Pi: Q8_0 (640 MB, guesses better) and Q4_0 (380 MB, guesses faster).
# MANIFEST.sha256 is left alone while ocr-batch.py runs (it edits the manifest); the lines wait in draft.sha256.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
ST=$ALX_STAGING
REL=reference/llm
D="$ST/$REL"
REPO=unsloth/Qwen3-0.6B-GGUF
FILES=(Qwen3-0.6B-Q8_0.gguf Qwen3-0.6B-Q4_0.gguf)

workbench check || { echo "STOP: the workbench drive isn't mounted at $ALX_WORKBENCH"; exit 1; }
PI=$(powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" | tr -d '\r')
SSH="ssh -o HostKeyAlias=alexandria -o BatchMode=yes"

if [ "${1:-}" = "--manifest" ]; then
    if pgrep -f ocr-batch.py >/dev/null; then echo "STOP: an OCR batch is still running; try again when it's stopped"; exit 1; fi
    [ -f "$D/draft.sha256" ] || { echo "STOP: no draft.sha256 - run without --manifest first"; exit 1; }
    cd "$ST"; n=0
    while read -r line; do
        f=${line#*  }
        grep -qF "  $f" MANIFEST.sha256 || { echo "$line" >> MANIFEST.sha256; n=$((n+1)); }
    done < "$D/draft.sha256"
    echo "  added $n lines to MANIFEST.sha256"
    [ -n "$PI" ] || { echo "STOP: cannot find alexandria.local - push the manifest later"; exit 1; }
    rsync -a -e "$SSH" MANIFEST.sha256 "$ALX_PI_USER@$PI:/srv/library/MANIFEST.sha256" && echo "== done: manifest pushed"
    exit 0
fi

mkdir -p "$D"
echo "== 1. download"
for f in "${FILES[@]}"; do
    want=$(curl -fsS "https://huggingface.co/api/models/$REPO/tree/main" | python3 -c "
import json, sys
for e in json.load(sys.stdin):
    if e.get('path') == sys.argv[1]:
        print((e.get('lfs') or {}).get('oid', ''))" "$f")
    [ -n "$want" ] || { echo "STOP: Hugging Face didn't list a checksum for $REPO/$f"; exit 1; }
    if [ -f "$D/$f" ] && [ "$(sha256sum "$D/$f" | cut -d' ' -f1)" = "$want" ]; then echo "  $f already here, checksum OK"; continue; fi
    echo "  downloading $f"
    curl -fL --retry 5 --retry-delay 5 -C - -o "$D/$f.part" "https://huggingface.co/$REPO/resolve/main/$f"
    [ "$(sha256sum "$D/$f.part" | cut -d' ' -f1)" = "$want" ] || { echo "STOP: $f downloaded but its checksum doesn't match"; exit 1; }
    mv "$D/$f.part" "$D/$f"
    echo "  $f checksum OK"
done
( cd "$ST" && for f in "${FILES[@]}"; do sha256sum "$REL/$f"; done ) > "$D/draft.sha256"

echo "== 2. push to the Pi over Ethernet"
[ -n "$PI" ] || { echo "STOP: cannot find alexandria.local on the network - is the Pi on Ethernet?"; exit 1; }
for f in "${FILES[@]}"; do
    rsync -a --partial --info=progress2 --chmod=Fu=rw,Fgo=r -e "$SSH" "$D/$f" "$ALX_PI_USER@$PI:/srv/library/$REL/$f"
done

echo "== 3. verify on the Pi"
if $SSH "$ALX_PI_USER@$PI" "cd /srv/library && sha256sum -c -" < "$D/draft.sha256"; then
    echo "== done: both draft models are on the Pi. Next: copy draft-bench.sh to the Pi and run it there."
    pgrep -f ocr-batch.py >/dev/null && echo "  (OCR is running, so MANIFEST.sha256 was left alone: run this script with --manifest after it stops)" \
        || echo "  To add them to MANIFEST.sha256 now: bash \"$ALX_DELIVERY/llm/draft-fetch.sh\" --manifest"
else
    echo "WRONG: a file on the Pi doesn't match its checksum - run this script again to resend it"
fi
