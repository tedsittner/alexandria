#!/usr/bin/env bash
# Fetch the "Ask Alex" model files onto the workbench and push them to the Pi over Ethernet.
#   bash pi/llm/llm-fetch.sh            download (resumes), checksum, push, verify on the Pi
#   bash pi/llm/llm-fetch.sh --no-push  download and checksum only
#   bash pi/llm/llm-fetch.sh --models-only   models only: keep the llama.cpp source already here
#                                                                         (so llm-setup.sh doesn't rebuild); combines with --no-push
# Puts in staging/reference/llm/ (so the workbench keeps the rebuild copy):
#   Qwen3-1.7B-Q4_K_M.gguf               1.1 GB  the model for the 4 GB Pi
#   Qwen3-4B-Instruct-2507-Q4_K_M.gguf   2.5 GB  the model for a 16 GB Pi (or a 4 GB Pi if you want to try it)
#   Qwen3-4B-Instruct-2507-Q4_0.gguf     2.4 GB  the same model in the Q4_0 format, which llama.cpp speeds up on the
#                                                Pi 5's processor; llm-setup.sh --model 4b-q40 (2 Nov: on trial against Q4_K_M)
#   llama.cpp-<release>.tar.gz           source of the program that runs the model; llm-setup.sh builds it on the Pi
# Both models are Apache-2.0 (Qwen, via unsloth's GGUF files on Hugging Face); llama.cpp is MIT.
# Model files are checked against the sha256 Hugging Face publishes for them before they are kept.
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
MODELS=("unsloth/Qwen3-1.7B-GGUF Qwen3-1.7B-Q4_K_M.gguf"
        "unsloth/Qwen3-4B-Instruct-2507-GGUF Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
        "unsloth/Qwen3-4B-Instruct-2507-GGUF Qwen3-4B-Instruct-2507-Q4_0.gguf")
NOPUSH=""; MODELS_ONLY=""
for a in "$@"; do
    case "$a" in --no-push) NOPUSH=1 ;; --models-only) MODELS_ONLY=1 ;; *) echo "unknown option $a"; exit 1 ;; esac
done

workbench check || { echo "STOP: the workbench drive isn't mounted at $ALX_WORKBENCH"; exit 1; }
mkdir -p "$D"

echo "== 1. models"
for m in "${MODELS[@]}"; do
    repo=${m%% *}; f=${m##* }
    want=$(curl -fsS "https://huggingface.co/api/models/$repo/tree/main" | python3 -c "
import json, sys
for e in json.load(sys.stdin):
    if e.get('path') == sys.argv[1]:
        print((e.get('lfs') or {}).get('oid', ''))" "$f")
    if [ -z "$want" ]; then echo "STOP: Hugging Face didn't list a checksum for $repo/$f"; exit 1; fi
    if [ -f "$D/$f" ]; then
        have=$(sha256sum "$D/$f" | cut -d' ' -f1)
        if [ "$have" = "$want" ]; then echo "  $f already here, checksum OK"; continue; fi
        echo "  $f is here but its checksum is wrong; downloading again"
        mv "$D/$f" "$D/$f.bad"
    fi
    echo "  downloading $f"
    curl -fL --retry 5 --retry-delay 5 -C - -o "$D/$f.part" "https://huggingface.co/$repo/resolve/main/$f"
    have=$(sha256sum "$D/$f.part" | cut -d' ' -f1)
    if [ "$have" != "$want" ]; then echo "STOP: $f downloaded but its checksum doesn't match ($have)"; exit 1; fi
    mv "$D/$f.part" "$D/$f"
    rm -f "$D/$f.bad"
    echo "  $f checksum OK"
done

echo "== 2. llama.cpp source"
if [ -n "$MODELS_ONLY" ]; then
    src=$(cd "$D" && ls llama.cpp-*.tar.gz 2>/dev/null | sort -V | tail -1 || true)
    [ -n "$src" ] || { echo "STOP: --models-only, but there is no llama.cpp source here yet; run without it"; exit 1; }
    tag=${src#llama.cpp-}; tag=${tag%.tar.gz}
    echo "  keeping $src (--models-only)"
else
tag=$(curl -fsS https://api.github.com/repos/ggml-org/llama.cpp/releases/latest | python3 -c "import json,sys; print(json.load(sys.stdin)['tag_name'])")
src="llama.cpp-$tag.tar.gz"
if [ -f "$D/$src" ] && gzip -t "$D/$src" 2>/dev/null; then
    echo "  $src already here"
else
    curl -fL --retry 5 -o "$D/$src.part" "https://github.com/ggml-org/llama.cpp/archive/refs/tags/$tag.tar.gz"
    gzip -t "$D/$src.part" || { echo "STOP: the llama.cpp download is damaged"; exit 1; }
    mv "$D/$src.part" "$D/$src"
    echo "  $src downloaded"
fi
fi
cat > "$D/README.txt" <<EOF
Ask Alex: the language model and the program that runs it.
Installed on the Pi by llm-setup.sh (pi/llm in the Alexandria repo). Served at /ask/.

Qwen3-1.7B-Q4_K_M.gguf               model for a 4 GB Pi (Apache-2.0, Qwen team; GGUF by unsloth)
Qwen3-4B-Instruct-2507-Q4_K_M.gguf   model for a 16 GB Pi (Apache-2.0)
Qwen3-4B-Instruct-2507-Q4_0.gguf     the same model in Q4_0, faster on the Pi 5's processor (Apache-2.0)
$src            llama.cpp source, release $tag (MIT). Built on the Pi with cmake and g++.

Switch models on the Pi: bash ~/llm-setup.sh --model 4b   (or --model 4b-q40, --model 1.7b)
Fetched $(date +%Y-%m-%d) by llm-fetch.sh.
EOF

echo "== 3. manifest"
cd "$ST"
added=()
for f in "$REL"/*.gguf "$REL/$src" "$REL/README.txt"; do
    if grep -qF "  $f" MANIFEST.sha256; then
        if [ "$f" = "$REL/README.txt" ]; then
            grep -vF "  $f" MANIFEST.sha256 > MANIFEST.sha256.new && mv MANIFEST.sha256.new MANIFEST.sha256
        else
            continue
        fi
    fi
    sha256sum "$f" >> MANIFEST.sha256
    added+=("$f")
done
echo "  added ${#added[@]} entries to MANIFEST.sha256"
printf '%s\n' "$REL"/*.gguf "$REL/$src" "$REL/README.txt" > /tmp/llm-files.txt

[ -n "$NOPUSH" ] && { echo "== done (not pushed)"; exit 0; }

echo "== 4. push to the Pi over Ethernet"
PI=$(powershell.exe -NoProfile -Command "[System.Net.Dns]::GetHostAddresses('alexandria.local') | ? AddressFamily -eq 'InterNetwork' | select -First 1 -Expand IPAddressToString" | tr -d '\r')
[ -n "$PI" ] || { echo "STOP: cannot find alexandria.local on the network - is the Pi on Ethernet?"; exit 1; }
SSH="ssh -o HostKeyAlias=alexandria -o BatchMode=yes"
$SSH "$ALX_PI_USER@$PI" "mkdir -p /srv/library/$REL"
rsync -a --partial --info=progress2 --chmod=Du=rwx,Dgo=rx,Fu=rw,Fgo=r -e "$SSH" "$D/" "$ALX_PI_USER@$PI:/srv/library/$REL/" --exclude='*.part' --exclude='*.bad'
rsync -a -e "$SSH" MANIFEST.sha256 "$ALX_PI_USER@$PI:/srv/library/MANIFEST.sha256"

echo "== 5. verify on the Pi"
lines=$(grep -F -f /tmp/llm-files.txt MANIFEST.sha256)
if echo "$lines" | $SSH "$ALX_PI_USER@$PI" "cd /srv/library && sha256sum -c -"; then
    echo "== done: model files on the Pi and verified. Next: copy llm-setup.sh and ask.py to the Pi and run llm-setup.sh"
else
    echo "WRONG: a file on the Pi doesn't match its checksum - run this script again to resend it"
fi
