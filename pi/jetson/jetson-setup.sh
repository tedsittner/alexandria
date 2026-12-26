#!/usr/bin/env bash
# Set up the Jetson as Ask Alex's fast model server. Run in WSL on the workbench:
#   bash pi/jetson/jetson-setup.sh <jetson address>
#   bash pi/jetson/jetson-setup.sh <jetson address> --mode 25w   (25 W instead of MAXN SUPER)
# <jetson address> = what 'hostname -I' shows on the Jetson (its house-LAN address). Leave it out and the script
# asks Windows for alexandria-gpu.local, which works once the Jetson has its name.
# Before the first run: ssh-copy-id <user>@<jetson address>   (so this script can log in with your key)
# What it does:
#   1. checks the llama.cpp source and the Qwen3 4B Q4_K_M model in staging/reference/llm against MANIFEST.sha256
#   2. copies them and jetson-node.sh to ~/alexandria-llm on the Jetson (rsync over the house LAN, resumable)
#   3. runs jetson-node.sh there: power mode, text-only boot, CUDA build of llama-server, model, firewall,
#      the fixed address 10.43.0.2, llama.service and a speed test. sudo asks for the Jetson password.
# Safe to re-run. Reads the staging drive only; OCR batch 3 can keep running.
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
MODEL=Qwen3-4B-Instruct-2507-Q4_K_M.gguf
IP=""; MODE=maxn
while [ $# -gt 0 ]; do
    case "$1" in
        --mode) MODE=${2:-}; shift 2 ;;
        -*) echo "unknown option $1"; exit 1 ;;
        *) IP=$1; shift ;;
    esac
done
case "$MODE" in maxn|25w) ;; *) echo "use --mode maxn or --mode 25w"; exit 1 ;; esac

workbench check || { echo "STOP: the workbench drive isn't mounted at $ALX_WORKBENCH"; exit 1; }
[ -f "$HERE/jetson-node.sh" ] || { echo "STOP: jetson-node.sh isn't beside this script"; exit 1; }
if [ -z "$IP" ]; then
    IP=$(powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria-gpu.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" 2>/dev/null | tr -d '\r' || true)
fi
[ -n "$IP" ] || { echo "STOP: can't find alexandria-gpu.local yet - run 'hostname -I' on the Jetson and give that address"; exit 1; }
SSHC="ssh -o HostKeyAlias=alexandria-gpu -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30"   # keep-alive: WSL dropped an idle session 5 Nov

echo "== 1. files on the workbench"
src=$(ls "$ST/$REL"/llama.cpp-*.tar.gz 2>/dev/null | sort -V | tail -1 || true)
[ -n "$src" ] || { echo "STOP: no llama.cpp-*.tar.gz in $ST/$REL"; exit 1; }
[ -f "$ST/$REL/$MODEL" ] || { echo "STOP: $ST/$REL/$MODEL is missing"; exit 1; }
sums=""
for f in "$REL/$MODEL" "$REL/$(basename "$src")"; do
    h=$(awk -v f="$f" '$2==f || $2=="./"f {print $1; exit}' "$ST/MANIFEST.sha256")
    if [ -z "$h" ]; then
        echo "  $f has no manifest line; reading it for a checksum"
        h=$(sha256sum "$ST/$f" | cut -d' ' -f1)
    fi
    sums="$sums$h  $(basename "$f")"$'\n'
done
echo "  $(basename "$src") and $MODEL ($(du -h "$ST/$REL/$MODEL" | cut -f1))"
printf '%s' "$sums" > /tmp/jetson-sums.txt

echo "== 2. copy to the Jetson at $IP"
if ! $SSHC -o BatchMode=yes -o ConnectTimeout=8 "$ALX_JETSON_USER@$IP" true 2>/dev/null; then
    echo "STOP: can't log in to $ALX_JETSON_USER@$IP with your key. Run: ssh-copy-id $ALX_JETSON_USER@$IP   then run this again."
    exit 1
fi
$SSHC "$ALX_JETSON_USER@$IP" "mkdir -p ~/alexandria-llm"
rsync -a --partial --info=progress2 -e "$SSHC" "$src" "$ST/$REL/$MODEL" "$HERE/jetson-node.sh" \
    "$ALX_JETSON_USER@$IP:alexandria-llm/"
rsync -a -e "$SSHC" /tmp/jetson-sums.txt "$ALX_JETSON_USER@$IP:alexandria-llm/sums.txt"

echo "== 3. setting up on the Jetson (sudo asks for the Jetson password; the build takes 25-40 min)"
$SSHC -t "$ALX_JETSON_USER@$IP" "bash ~/alexandria-llm/jetson-node.sh --mode $MODE"

echo
echo "== next, the Pi (WSL):"
echo "  scp -o HostKeyAlias=alexandria \"$HERE/ask-jetson.sh\" \"$HERE/../llm/ask.py\" \"$HERE/../llm/llm-setup.sh\" $ALX_PI_USER@\$(piip):~/"
echo "  pissh \"bash ~/ask-jetson.sh\""
