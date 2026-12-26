#!/usr/bin/env bash
# Ask Alex on the Jetson: runs ON THE JETSON. jetson-setup.sh (WSL) copies this file, the llama.cpp source and
# the model into ~/alexandria-llm and runs it with ssh -t. Safe to re-run: finished steps are skipped.
#   bash ~/alexandria-llm/jetson-node.sh              MAXN SUPER power mode (fastest)
#   bash ~/alexandria-llm/jetson-node.sh --mode 25w   the 25 W mode (less power from the 12 V bus later)
# Pieces:
#   llama.service       llama-server built with CUDA, user 'llm', port 8093, the whole model on the GPU (-ngl 99)
#   alx-gpu-fw.service  nftables table alx_gpu: port 8093 only from the Pi (10.43.0.1) and the Jetson itself
#   10.43.0.2/24        a second, fixed address on the wired connection, beside the house-LAN one
# Settings in /etc/alexandria/llm.env. Model in /opt/alexandria/llm. Program in /usr/local/lib/alexandria/llama.
set -euo pipefail
D=$HOME/alexandria-llm
BIN=/usr/local/lib/alexandria/llama
MDIR=/opt/alexandria/llm
ENV=/etc/alexandria/llm.env
FW=/etc/alexandria/gpu-firewall.nft
MODEL=Qwen3-4B-Instruct-2507-Q4_K_M.gguf
ADDR=10.43.0.2
PI=10.43.0.1
PORT=8093
MODE=maxn
case "${1:-}" in
    --mode) MODE=${2:-maxn} ;;
    "") ;;
    *) echo "unknown option $1"; exit 1 ;;
esac
case "$MODE" in maxn|25w) ;; *) echo "use --mode maxn or --mode 25w"; exit 1 ;; esac
REBOOT=""

find_nvcc() {
    NVCC=""
    for c in /usr/local/cuda/bin/nvcc /usr/local/cuda-*/bin/nvcc; do
        if [ -x "$c" ]; then NVCC=$c; return; fi
    done
}

echo "== 1. checks"
[ -f /etc/nv_tegra_release ] || { echo "STOP: this doesn't look like a Jetson (no /etc/nv_tegra_release)"; exit 1; }
find_nvcc
mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
root=$(findmnt -no SOURCE /)
echo "  $(head -1 /etc/nv_tegra_release)"
echo "  memory ${mem_mb} MB, system on $root, CUDA compiler: ${NVCC:-not installed yet}"
case "$root" in *nvme*) ;; *) echo "  NOTE: the system isn't on the NVMe drive ($root). It still works; NVMe just loads faster." ;; esac
[ -f "$D/$MODEL" ] || { echo "STOP: $D/$MODEL is missing - run jetson-setup.sh in WSL"; exit 1; }
src=$(ls "$D"/llama.cpp-*.tar.gz 2>/dev/null | sort -V | tail -1 || true)
[ -n "$src" ] || { echo "STOP: no llama.cpp-*.tar.gz in $D - run jetson-setup.sh in WSL"; exit 1; }
tag=$(basename "$src" .tar.gz); tag=${tag#llama.cpp-}
echo "  llama.cpp release $tag, model $MODEL"
echo "  (sudo asks for your Jetson password once)"
sudo -v
( while true; do sudo -n true 2>/dev/null; sleep 60; done ) &    # keeps sudo from asking again during the long build
KEEP=$!
trap 'kill $KEEP 2>/dev/null || true' EXIT

echo "== 2. checksums of the copied files"
if [ -f "$D/sums.txt" ]; then
    ( cd "$D" && sha256sum -c sums.txt ) || { echo "STOP: a copied file is damaged - run jetson-setup.sh again"; exit 1; }
else
    echo "  no sums.txt (jetson-setup.sh writes it); skipping"
fi

echo "== 3. name"
if [ "$(hostname)" != alexandria-gpu ]; then
    sudo hostnamectl set-hostname alexandria-gpu
    if grep -q '^127\.0\.1\.1' /etc/hosts; then
        sudo sed -i 's/^127\.0\.1\.1.*/127.0.1.1\talexandria-gpu/' /etc/hosts
    else
        printf '127.0.1.1\talexandria-gpu\n' | sudo tee -a /etc/hosts >/dev/null
    fi
    echo "  named alexandria-gpu"
else
    echo "  already alexandria-gpu"
fi

echo "== 4. power mode"
want_name=MAXN_SUPER; [ "$MODE" = 25w ] && want_name=25W
id=$(sed -n "s/.*POWER_MODEL ID=\([0-9]*\) NAME=$want_name[ >].*/\1/p" /etc/nvpmodel.conf 2>/dev/null | head -1 || true)
cur=$(sudo nvpmodel -q 2>/dev/null || true)
if [ -z "$id" ]; then
    echo "  NOTE: no $want_name mode in /etc/nvpmodel.conf; leaving the current mode. Modes on this Jetson:"
    sed -n 's/.*POWER_MODEL ID=\([0-9]*\) NAME=\([^ >]*\).*/    \1  \2/p' /etc/nvpmodel.conf 2>/dev/null || true
else
    case "$cur" in
        *"Power Mode: $want_name"*) echo "  already $want_name" ;;
        *)  echo no | sudo nvpmodel -m "$id" >/dev/null 2>&1 || true
            cur=$(sudo nvpmodel -q 2>/dev/null || true)
            case "$cur" in
                *"Power Mode: $want_name"*) echo "  set to $want_name (mode $id)" ;;
                *) echo "  $want_name (mode $id) chosen; it takes effect after a reboot"; REBOOT=1 ;;
            esac ;;
    esac
fi

echo "== 5. boot to text only (no desktop: more memory for the model)"
if [ "$(systemctl get-default)" != multi-user.target ]; then
    sudo systemctl set-default multi-user.target >/dev/null
    echo "  done; the desktop stops at the next reboot"
    REBOOT=1
else
    echo "  already text only"
fi

echo "== 6. build tools (needs the internet, one time only)"
missing=""
for c in cmake g++ make nft curl python3; do command -v "$c" >/dev/null || missing="$missing $c"; done
if [ -n "$missing" ]; then
    echo "  installing:$missing"
    sudo apt-get update -qq
    sudo apt-get install -y -qq cmake build-essential nftables curl python3
else
    echo "  cmake, g++, make, nft, curl and python3 are here"
fi
if [ -z "$NVCC" ]; then
    echo "  the CUDA compiler isn't installed: installing NVIDIA's JetPack components (nvidia-jetpack, 10-20 min)"
    sudo apt-get update -qq
    sudo apt-get install -y nvidia-jetpack
    find_nvcc
    [ -n "$NVCC" ] || { echo "STOP: still no nvcc after installing nvidia-jetpack; look for /usr/local/cuda*/bin/nvcc"; exit 1; }
fi
echo "  CUDA: $("$NVCC" --version | sed -n 's/.*release \([0-9.]*\).*/\1/p' | head -1)"

echo "== 7. llama.cpp with CUDA"
have=$(cat "$BIN/VERSION" 2>/dev/null || true)
if [ "$have" = "$tag-cuda" ] && [ -x "$BIN/llama-server" ]; then
    echo "  release $tag already built for the GPU"
elif [ -x "$HOME/llama-build/build/bin/llama-server" ] && [ -f "$HOME/llama-build/.release" ] \
     && [ "$(cat "$HOME/llama-build/.release")" = "$tag" ]; then
    echo "  release $tag was built but not installed (interrupted run); installing it"
    sudo install -D -m 755 "$HOME/llama-build/build/bin/llama-server" "$BIN/llama-server"
    sudo install -D -m 755 "$HOME/llama-build/build/bin/llama-bench" "$BIN/llama-bench"
    echo "$tag-cuda" | sudo tee "$BIN/VERSION" >/dev/null
    rm -rf "$HOME/llama-build"
else
    W=$HOME/llama-build
    rm -rf "$W"; mkdir -p "$W"
    echo "$tag" > "$W/.release"
    tar xzf "$src" -C "$W" --strip-components=1
    jobs=3; [ "$mem_mb" -gt 12000 ] && jobs=6
    echo "  building llama-server for the Orin GPU (sm_87), $jobs at a time: about 25-40 minutes, the fan will run"
    echo "  progress: tail -f $W/build.log (in a second ssh window)"
    ( cd "$W" && export PATH="$(dirname "$NVCC"):$PATH" \
      && cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=87 \
           -DCMAKE_CUDA_COMPILER="$NVCC" -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
           >"$W/cmake.log" 2>&1 \
      && cmake --build build --target llama-server llama-bench -j "$jobs" >"$W/build.log" 2>&1 ) \
      || { echo "STOP: the build failed; last lines of the log:"; tail -30 "$W/build.log" 2>/dev/null || tail -30 "$W/cmake.log"; exit 1; }
    sudo install -D -m 755 "$W/build/bin/llama-server" "$BIN/llama-server"
    sudo install -D -m 755 "$W/build/bin/llama-bench" "$BIN/llama-bench"
    echo "$tag-cuda" | sudo tee "$BIN/VERSION" >/dev/null
    v=$("$BIN/llama-server" --version 2>&1 || true)
    echo "  built: $(echo "$v" | sed -n 1p)"
    rm -rf "$W"
fi

echo "== 8. model"
if [ -f "$MDIR/$MODEL" ] && cmp -s "$D/$MODEL" "$MDIR/$MODEL"; then
    echo "  $MODEL already in $MDIR"
else
    sudo install -D -m 644 "$D/$MODEL" "$MDIR/$MODEL"
    echo "  copied to $MDIR"
fi

echo "== 9. user, settings, firewall, service"
id llm >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin llm
groups="video"
getent group render >/dev/null && groups="video render"
for g in $groups; do sudo usermod -aG "$g" llm; done
sudo mkdir -p /etc/alexandria
sudo tee "$ENV" >/dev/null <<EOF
# Ask Alex on the Jetson (jetson-node.sh). Change, then: sudo systemctl restart llama
MODEL=$MDIR/$MODEL
CTX=4096
NGL=99
PORT=$PORT
EOF
sudo tee "$FW" >/dev/null <<EOF
# Port $PORT (the language model) answers only the Pi ($PI) and the Jetson itself. Everything else is untouched.
table inet alx_gpu
delete table inet alx_gpu
table inet alx_gpu {
    chain input {
        type filter hook input priority -5; policy accept;
        tcp dport $PORT iif "lo" accept
        tcp dport $PORT ip saddr $PI accept
        tcp dport $PORT drop
    }
}
EOF
sudo tee /etc/systemd/system/alx-gpu-fw.service >/dev/null <<EOF
[Unit]
Description=Alexandria: only the Pi may reach the language model port
Before=llama.service
After=nftables.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f $FW

[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/systemd/system/llama.service >/dev/null <<EOF
[Unit]
Description=Alexandria language model on the Jetson (llama.cpp llama-server, CUDA)
After=network.target alx-gpu-fw.service
Wants=alx-gpu-fw.service

[Service]
User=llm
Group=llm
SupplementaryGroups=$groups
EnvironmentFile=$ENV
Environment=LD_LIBRARY_PATH=$(dirname "$(dirname "$NVCC")")/lib64
Environment=CUDA_CACHE_DISABLE=1
ExecStart=$BIN/llama-server -m \${MODEL} -c \${CTX} -ngl \${NGL} -np 1 --host 0.0.0.0 --port \${PORT} --jinja --reasoning-budget 0
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/opt/alexandria

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable alx-gpu-fw.service llama.service >/dev/null 2>&1
sudo systemctl restart alx-gpu-fw.service
fwrules=$(sudo nft list table inet alx_gpu 2>&1 || true)
case "$fwrules" in *"saddr $PI"*) echo "  firewall: port $PORT open to $PI only" ;; *) echo "WRONG: the firewall table didn't load:"; echo "$fwrules"; exit 1 ;; esac

echo "== 10. fixed address $ADDR on the wired connection"
dev=$(nmcli -t -f DEVICE,TYPE device 2>/dev/null | awk -F: '$2=="ethernet" {print $1; exit}' || true)
[ -n "$dev" ] || { echo "STOP: no wired network device found (nmcli device)"; exit 1; }
con=$(nmcli -g GENERAL.CONNECTION device show "$dev" 2>/dev/null || true)
[ -n "$con" ] || { echo "STOP: $dev has no NetworkManager connection - is the Ethernet cable in?"; exit 1; }
have=$(nmcli -g ipv4.addresses connection show "$con" 2>/dev/null || true)
case "$have" in
    *"$ADDR/"*) echo "  $con already has $ADDR" ;;
    *) sudo nmcli connection modify "$con" +ipv4.addresses "$ADDR/24"; echo "  added $ADDR/24 to $con (kept after reboots)" ;;
esac
now=$(ip -4 -o addr show dev "$dev" || true)
case "$now" in
    *" $ADDR/"*) ;;
    *) sudo ip addr add "$ADDR/24" dev "$dev"; echo "  $ADDR is live on $dev now (no reconnect, so this ssh session stays up)" ;;
esac

wifi=$(nmcli -t -f TYPE,STATE device 2>/dev/null || true)
case "$wifi" in
    *"wifi:connected"*)
        echo "  NOTE: the Jetson is also on Wi-Fi. The Pi can then reach 10.43.0.2 through the wrong card and get no reply"
        echo "        (5 Nov). Once you are logged in over the cable's address, turn it off: sudo nmcli radio wifi off" ;;
esac
carrier=$(cat "/sys/class/net/$dev/carrier" 2>/dev/null || echo 0)
[ "$carrier" = 1 ] || echo "  NOTE: no live cable on $dev: the Pi can't reach $ADDR until it is plugged into the Pi's network"

echo "== 11. start the model"
sudo systemctl restart llama.service
printf '  loading the model onto the GPU'
code=""
for i in $(seq 1 90); do
    code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health" || true)
    [ "$code" = 200 ] && break
    if ! systemctl is-active --quiet llama.service; then break; fi
    printf '.'; sleep 2
done
echo
if [ "$code" != 200 ]; then
    echo "STOP: the model didn't come up; journalctl -u llama -n 30:"
    sudo journalctl -u llama -n 30 --no-pager
    exit 1
fi
log=$(sudo journalctl -u llama -b --no-pager -n 400 2>/dev/null || true)
off=$(grep -m1 -i 'offloaded' <<<"$log" || true)
buf=$(grep -m1 -i 'CUDA0 model buffer size' <<<"$log" || true)
echo "  ${off#*: }"
[ -n "$buf" ] && echo "  ${buf#*: }"
[ -n "$off" ] || echo "  (no 'offloaded' line in the log; the speed test below shows whether the GPU is used: hundreds of tokens/s read = GPU)"

echo "== 12. speed test (about 1,100 tokens to read, then a short answer, like an Ask Alex question)"
python3 - "$PORT" <<'PYEOF'
import json, sys, time, urllib.request
port = sys.argv[1]
passage = ("To make water safe to drink, bring it to a rolling boil for one minute. At altitudes above 6,500 feet, "
           "boil for three minutes. Let the water cool naturally and store it in clean, covered containers. ") * 22
body = {"messages": [{"role": "system", "content": "Answer only from the excerpts, briefly, citing [1]."},
                     {"role": "user", "content": "Excerpts:\n\n[1] " + passage + "\n\nQuestion: How long should water be boiled?"}],
        "max_tokens": 120, "temperature": 0.2, "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False}}
req = urllib.request.Request("http://127.0.0.1:%s/v1/chat/completions" % port, data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
t0 = time.time()
with urllib.request.urlopen(req, timeout=300) as r:
    d = json.load(r)
t = d.get("timings") or {}
print("  answer: " + (d["choices"][0]["message"]["content"] or "").strip().replace("\n", " ")[:200])
print("  read %s tokens at %.0f tokens/s, wrote %s at %.1f tokens/s, %.1f s in all" % (
    t.get("prompt_n"), t.get("prompt_per_second") or 0, t.get("predicted_n"), t.get("predicted_per_second") or 0,
    time.time() - t0))
print("  (the Pi: reads 24-29 tokens/s, writes ~3)")
PYEOF
free -m | awk '/^Mem:/ {printf "  memory: %d MB used of %d MB\n", $3, $2}'

echo "== done: the Jetson answers on $ADDR:$PORT (to the Pi only)."
echo "   Next, on the Pi: bash ~/ask-jetson.sh (see jetson-setup.sh's last lines)."
if [ -n "$REBOOT" ]; then
    echo "   Reboot the Jetson when convenient (sudo reboot) for the power mode / text-only boot; everything starts by itself."
fi
