#!/usr/bin/env bash
# Try a different language model on the Jetson. Run in WSL on the workbench:
#   bash pi/jetson/jetson-model.sh <jetson address>                 Qwen3.5-9B, IQ4_XS (5.2 GB)
#   bash pi/jetson/jetson-model.sh <jetson address> --quant Q3_K_M  smaller (4.7 GB), a little worse
#   bash pi/jetson/jetson-model.sh <jetson address> --no-switch     fetch and copy only
# <jetson address> = its wired house address (hostname -I on the Jetson; it changes).
# What it does:
#   1. downloads the model from Hugging Face into staging/reference/llm (resumes), checked against the sha256
#      Hugging Face publishes, and adds it to MANIFEST.sha256
#   2. copies it and jetson-use.sh to ~/alexandria-llm on the Jetson
#   3. runs jetson-use.sh there: checks memory, switches llama.service to it (the old one comes back if it fails),
#      speed test
# Then on the Pi (WSL): pissh "bash ~/ask-jetson.sh"   - updates the model name Ask Alex shows, asks a real question.
# Back to the 4B: ssh to the Jetson, bash ~/alexandria-llm/jetson-use.sh --back
# Why Qwen3.5-9B: Apache-2.0, current (2026), and its hybrid attention keeps the passages' memory tiny (~128 MB at
# 4,096 tokens, against ~576 MB for Qwen3-8B), which is what lets a 9B model fit beside the system in 8 GB.
# The usual Q4_K_M (5.7 GB) leaves too little room on the 8 GB Jetson; IQ4_XS is the largest that fits.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
HERE=$(cd "$(dirname "$0")" && pwd)
ST=$ALX_STAGING
REL=reference/llm
D="$ST/$REL"
REPO=unsloth/Qwen3.5-9B-GGUF
QUANT=IQ4_XS
IP=""; SWITCH=1
while [ $# -gt 0 ]; do
    case "$1" in
        --quant) QUANT=${2:-}; shift 2 ;;
        --no-switch) SWITCH=""; shift ;;
        -*) echo "unknown option $1"; exit 1 ;;
        *) IP=$1; shift ;;
    esac
done
case "$QUANT" in IQ4_XS|Q3_K_M|Q4_K_S|IQ4_NL) ;; *) echo "use --quant IQ4_XS, Q3_K_M, Q4_K_S or IQ4_NL"; exit 1 ;; esac
F="Qwen3.5-9B-$QUANT.gguf"
[ -n "$IP" ] || { echo "give the Jetson's wired address: bash jetson-model.sh 192.168.1.x"; exit 1; }
workbench check || { echo "STOP: the workbench drive isn't mounted at $ALX_WORKBENCH"; exit 1; }
[ -f "$HERE/jetson-use.sh" ] || { echo "STOP: jetson-use.sh isn't beside this script"; exit 1; }
SSHC="ssh -o HostKeyAlias=alexandria-gpu -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30"
mkdir -p "$D"

echo "== 1. $F from $REPO"
listing=$(curl -fsS "https://huggingface.co/api/models/$REPO/tree/main" || true)
want=$(python3 -c "
import json, sys
for e in json.loads(sys.argv[2] or '[]'):
    if e.get('path') == sys.argv[1]:
        print((e.get('lfs') or {}).get('oid', ''))" "$F" "$listing" || true)
[ -n "$want" ] || { echo "STOP: Hugging Face didn't list $F with a checksum in $REPO (is the internet up? the file name changed?)"; exit 1; }
if [ -f "$D/$F" ] && [ "$(sha256sum "$D/$F" | cut -d' ' -f1)" = "$want" ]; then
    echo "  already here, checksum OK"
else
    [ -f "$D/$F" ] && mv "$D/$F" "$D/$F.bad"
    echo "  downloading (about 5 GB; resumes if the connection drops)"
    curl -fL --retry 5 --retry-delay 5 -C - -o "$D/$F.part" "https://huggingface.co/$REPO/resolve/main/$F"
    have=$(sha256sum "$D/$F.part" | cut -d' ' -f1)
    [ "$have" = "$want" ] || { echo "STOP: downloaded, but the checksum doesn't match ($have). Run again to retry."; exit 1; }
    mv "$D/$F.part" "$D/$F"; rm -f "$D/$F.bad"
    echo "  checksum OK"
fi
if grep -qF "  $REL/$F" "$ST/MANIFEST.sha256"; then
    echo "  already in MANIFEST.sha256"
else
    echo "$want  $REL/$F" >> "$ST/MANIFEST.sha256"
    echo "  added to MANIFEST.sha256"
fi

echo "== 2. copy to the Jetson at $IP"
if ! $SSHC -o BatchMode=yes -o ConnectTimeout=8 "$ALX_JETSON_USER@$IP" true 2>/dev/null; then
    echo "STOP: can't log in to $ALX_JETSON_USER@$IP with your key (is that the Jetson's wired address?)"; exit 1
fi
printf '%s  %s\n' "$want" "$F" > /tmp/jetson-model-sum.txt
rsync -a --partial --info=progress2 -e "$SSHC" "$D/$F" "$HERE/jetson-use.sh" "$ALX_JETSON_USER@$IP:alexandria-llm/"
$SSHC "$ALX_JETSON_USER@$IP" "cd ~/alexandria-llm && touch sums.txt && grep -vF '  $F' sums.txt > sums.new || true; cat sums.new - > sums.txt && rm -f sums.new" < /tmp/jetson-model-sum.txt
echo "  copied"

if [ -z "$SWITCH" ]; then
    echo "== done (copied, not switched). To switch: ssh to the Jetson, bash ~/alexandria-llm/jetson-use.sh $F"
    exit 0
fi
echo "== 3. switching on the Jetson (sudo asks for the Jetson password)"
$SSHC -t "$ALX_JETSON_USER@$IP" "bash ~/alexandria-llm/jetson-use.sh $F"
echo
echo "== next, the Pi:  pissh \"bash ~/ask-jetson.sh\""
