#!/usr/bin/env bash
# Switch the Jetson's language model. Runs ON THE JETSON (jetson-model.sh copies it to ~/alexandria-llm).
#   bash ~/alexandria-llm/jetson-use.sh --list              models on the Jetson, and which one is running
#   bash ~/alexandria-llm/jetson-use.sh <file.gguf>         switch to it (from /opt/alexandria/llm or ~/alexandria-llm)
#   bash ~/alexandria-llm/jetson-use.sh --back              back to the model that ran before the last switch
#   MARGIN_MB=700 bash ~/alexandria-llm/jetson-use.sh <file.gguf>   allow a closer memory fit (default 900 MB)
# It checks there is memory for the new model first, and if the new model doesn't come up it puts the old one
# back. Then it runs the same speed test as jetson-node.sh. Afterwards, on the Pi: bash ~/ask-jetson.sh (updates
# the name Ask Alex shows and asks a real question).
set -euo pipefail
D=$HOME/alexandria-llm
MDIR=/opt/alexandria/llm
ENV=/etc/alexandria/llm.env
PREV=/etc/alexandria/llm.prev
PORT=8093

cur=$(sed -n 's/^MODEL=//p' "$ENV" 2>/dev/null || true)
[ -n "$cur" ] || { echo "STOP: no MODEL= in $ENV - run jetson-node.sh first"; exit 1; }

if [ "${1:-}" = "--list" ] || [ -z "${1:-}" ]; then
    echo "running: $(basename "$cur")"
    echo "on the Jetson:"
    ls -1 "$MDIR"/*.gguf "$D"/*.gguf 2>/dev/null | xargs -r -n1 basename | sort -u | sed 's/^/  /' || true
    [ -f "$PREV" ] && echo "before the last switch: $(basename "$(cat "$PREV")")"
    exit 0
fi

if [ "$1" = "--back" ]; then
    [ -f "$PREV" ] || { echo "STOP: no earlier model recorded"; exit 1; }
    want=$(basename "$(cat "$PREV")")
else
    want=$(basename "$1")
fi
case "$want" in *.gguf) ;; *) echo "STOP: give a .gguf file name (see --list)"; exit 1 ;; esac
[ "$MDIR/$want" = "$cur" ] && { echo "$want is already running"; exit 0; }
sudo -v

echo "== 1. model file"
if [ ! -f "$MDIR/$want" ]; then
    [ -f "$D/$want" ] || { echo "STOP: $want is in neither $MDIR nor $D"; exit 1; }
    if [ -f "$D/sums.txt" ]; then
        line=$(grep -F "  $want" "$D/sums.txt" || true)
        if [ -n "$line" ]; then
            ( cd "$D" && echo "$line" | sha256sum -c - ) || { echo "STOP: $want is damaged - copy it again"; exit 1; }
        fi
    fi
    sudo install -D -m 644 "$D/$want" "$MDIR/$want"
    echo "  copied $want to $MDIR"
else
    echo "  $want is in $MDIR"
fi
size_mb=$(( $(stat -c %s "$MDIR/$want") / 1048576 ))

echo "== 2. memory (the model shares the Jetson's 8 GB with the system)"
sudo systemctl stop llama.service
sleep 3
avail_mb=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
margin_mb=${MARGIN_MB:-900}                      # working space beyond the file; MARGIN_MB=700 to allow a closer fit
need_mb=$(( size_mb + margin_mb ))
echo "  free with no model loaded: $avail_mb MB; $want needs about $need_mb MB ($size_mb MB file + ~$margin_mb MB working space)"
if [ "$avail_mb" -lt "$need_mb" ]; then
    sudo systemctl start llama.service
    echo "STOP: not enough memory; the old model is running again. If the desktop is still on, reboot into text mode"
    echo "      (systemctl get-default should say multi-user.target), or use a smaller file (Q3_K_M), or allow a"
    echo "      closer fit: MARGIN_MB=700 bash ~/alexandria-llm/jetson-use.sh $want   (the old model comes back if it fails)"
    exit 1
fi

echo "== 3. switch $(basename "$cur") -> $want"
echo "$cur" | sudo tee "$PREV" >/dev/null
sudo sed -i "s|^MODEL=.*|MODEL=$MDIR/$want|" "$ENV"
sudo systemctl start llama.service
printf '  loading onto the GPU'
code=""
for i in $(seq 1 120); do
    code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health" || true)
    [ "$code" = 200 ] && break
    systemctl is-active --quiet llama.service || break
    printf '.'; sleep 2
done
echo
if [ "$code" != 200 ]; then
    echo "WRONG: $want didn't come up. Last log lines:"
    sudo journalctl -u llama -n 15 --no-pager || true
    sudo sed -i "s|^MODEL=.*|MODEL=$cur|" "$ENV"
    sudo systemctl restart llama.service
    echo "  put $(basename "$cur") back (it takes ~30 s to load). Nothing else changed."
    exit 1
fi
log=$(sudo journalctl -u llama -b --no-pager -n 400 2>/dev/null || true)
off=$(grep -i 'offloaded' <<<"$log" | tail -1 || true)
[ -n "$off" ] && echo "  ${off#*: }"

echo "== 4. speed test (about 1,100 tokens to read, then a short answer)"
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
print("  answer: " + (d["choices"][0]["message"]["content"] or "").strip().replace("\n", " ")[:300])
print("  read %s tokens at %.0f tokens/s, wrote %s at %.1f tokens/s, %.1f s in all" % (
    t.get("prompt_n"), t.get("prompt_per_second") or 0, t.get("predicted_n"), t.get("predicted_per_second") or 0,
    time.time() - t0))
print("  (Qwen3 4B on this Jetson, 5 Nov: read 645 tokens/s, wrote 17.6, 3.6 s)")
PYEOF
free -m | awk '/^Mem:/ {printf "  memory: %d MB used of %d MB, %d MB available\n", $3, $2, $7}'
echo "== done: the Jetson now runs $want."
echo "   On the Pi: bash ~/ask-jetson.sh   (updates the name Ask Alex shows, asks a real question)"
echo "   Back to the earlier model: bash ~/alexandria-llm/jetson-use.sh --back"
