#!/usr/bin/env bash
# Point Ask Alex at the Jetson, with the Pi's own model as the fallback. Runs ON THE PI. Safe to re-run.
# Copy it to the Pi's home with the new ask.py (and llm-setup.sh), then run it (WSL):
#   scp -o HostKeyAlias=alexandria ask-jetson.sh ../llm/ask.py ../llm/llm-setup.sh $ALX_PI_USER@$(piip):~/
#   pissh "bash ~/ask-jetson.sh"
#   pissh "bash ~/ask-jetson.sh --off"     back to the Pi's model only (the address and new ask.py stay)
# What it does:
#   1. checks ~/ask.py is the 5 Nov version and the running one is the 2 Nov version (or already the new one)
#   2. adds the fixed address 10.43.0.1/24 to the Pi's wired connection (beside the house-LAN address)
#   3. checks the Jetson's model answers at 10.43.0.2:8093
#   4. sets ASK_LLM (Jetson), ASK_LLM_FALLBACK (the Pi's own model, which keeps running) in /etc/alexandria/llm.env
#   5. installs the new ask.py, restarts ask.service, checks the page sees the Jetson, asks a test question
# Backups (first run only): ~/llm.env.before-jetson, ~/ask.py.before-jetson.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"; : "${ALX_JETSON_USER:=$ALX_PI_USER}"
ENV=/etc/alexandria/llm.env
LIVE=/usr/local/lib/alexandria/ask.py
ADDR=10.43.0.1
GPU=10.43.0.2
URL=http://$GPU:8093
OLD_MD5=26f23af9ce196ff34a2af7515b81bb01      # ask.py of 2 Nov (Kiwix answers, tightened prompt)
NEW_MD5=f12a1c515757d3c3803b8f5bfb9612fd                           # ask.py of 5 Nov (Jetson with fallback)

setkv() {    # setkv KEY VALUE: replace the line or add it
    if sudo grep -q "^$1=" "$ENV"; then
        sudo sed -i "s|^$1=.*|$1=$2|" "$ENV"
    else
        printf '%s=%s\n' "$1" "$2" | sudo tee -a "$ENV" >/dev/null
    fi
}

status_model() { curl -s --max-time 10 http://127.0.0.1/api/ask/status | python3 -c 'import json,sys; print(json.load(sys.stdin).get("model",""))' 2>/dev/null || true; }

wait_model() {   # wait_model TEXT: poll the status (through nginx) until its model name contains TEXT
    local m=""
    for i in $(seq 1 20); do
        m=$(status_model)
        case "$m" in *"$1"*) echo "$m"; return 0 ;; esac
        sleep 1
    done
    echo "$m"; return 1
}

[ -f "$ENV" ] || { echo "STOP: $ENV is missing - is Ask Alex installed on this Pi (llm-setup.sh)?"; exit 1; }
sudo -v

if [ "${1:-}" = "--off" ]; then
    sudo sed -i '/^ASK_LLM/d; /^# Ask Alex on the Jetson/d' "$ENV"
    sudo systemctl restart ask.service
    m=$(wait_model "Qwen" || true)
    echo "done: Ask Alex uses the Pi's own model only (status: $m). Run this again without --off to use the Jetson."
    exit 0
fi

echo "== 1. ask.py versions"
[ -f "$HOME/ask.py" ] || { echo "STOP: copy the new ask.py to the Pi's home first (see the top of this script)"; exit 1; }
home_md5=$(md5sum "$HOME/ask.py" | cut -d' ' -f1)
live_md5=$(md5sum "$LIVE" | cut -d' ' -f1)
[ "$home_md5" = "$NEW_MD5" ] || { echo "STOP: ~/ask.py is not the 5 Nov version (md5 $home_md5, want $NEW_MD5) - copy it again"; exit 1; }
case "$live_md5" in
    "$OLD_MD5") echo "  running ask.py is the 2 Nov version; it will be replaced" ;;
    "$NEW_MD5") echo "  running ask.py is already the 5 Nov version" ;;
    *) echo "STOP: the running $LIVE (md5 $live_md5) is neither the 2 Nov nor the 5 Nov version."
       echo "      Nothing changed. Copy it to the workbench (scp $ALX_PI_USER@\$(piip):$LIVE .) and merge the changes."
       exit 1 ;;
esac

echo "== 2. fixed address $ADDR on eth0"
con=$(nmcli -g GENERAL.CONNECTION device show eth0 2>/dev/null || true)
[ -n "$con" ] || { echo "STOP: eth0 has no NetworkManager connection - is the Ethernet cable in?"; exit 1; }
have=$(nmcli -g ipv4.addresses connection show "$con" 2>/dev/null || true)
case "$have" in
    *"$ADDR/"*) echo "  '$con' already has $ADDR" ;;
    *) sudo nmcli connection modify "$con" +ipv4.addresses "$ADDR/24"; echo "  added $ADDR/24 to '$con' (kept after reboots)" ;;
esac
now=$(ip -4 -o addr show dev eth0 || true)
case "$now" in
    *" $ADDR/"*) ;;
    *) sudo ip addr add "$ADDR/24" dev eth0; echo "  $ADDR is live on eth0 now" ;;
esac

echo "== 3. the Jetson's model at $URL"
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null --max-time 3 -w '%{http_code}' "$URL/health" || true)
    [ "$code" = 200 ] && break
    sleep 2
done
if [ "$code" != 200 ]; then
    echo "STOP: the Jetson didn't answer at $URL/health (got '${code:-nothing}'). Nothing in Ask Alex changed."
    echo "      Check: jetson-setup.sh finished with 'done'; both are on the house network; on the Jetson,"
    echo "      'ip -4 addr' shows $GPU and 'sudo systemctl status llama' is active. From here: ping -c 2 $GPU"
    exit 1
fi
jmodel=$(curl -s --max-time 5 "$URL/props" | python3 -c 'import json,os,sys; print(os.path.basename(json.load(sys.stdin).get("model_path","")))' 2>/dev/null || true)
echo "  answering: ${jmodel:-model name not reported}"

echo "== 4. settings ($ENV)"
[ -f "$HOME/llm.env.before-jetson" ] || sudo cp -p "$ENV" "$HOME/llm.env.before-jetson"
if ! sudo grep -q '^# Ask Alex on the Jetson' "$ENV"; then
    printf '# Ask Alex on the Jetson (ask-jetson.sh)\n' | sudo tee -a "$ENV" >/dev/null
fi
setkv ASK_LLM "$URL"
setkv ASK_LLM_NAME Jetson
setkv ASK_LLM_MODEL "${jmodel:-Qwen3-4B-Instruct-2507-Q4_K_M.gguf}"
setkv ASK_LLM_FALLBACK http://127.0.0.1:8093
setkv ASK_LLM_FALLBACK_NAME Pi
sudo grep '^ASK_LLM' "$ENV" | sed 's/^/  /'

echo "== 5. new ask.py, restart"
if [ "$live_md5" != "$NEW_MD5" ]; then
    [ -f "$HOME/ask.py.before-jetson" ] || cp -p "$LIVE" "$HOME/ask.py.before-jetson"
    sudo install -m 755 "$HOME/ask.py" "$LIVE"
fi
sudo systemctl restart ask.service
if m=$(wait_model "(Jetson)"); then
    echo "  the page sees: $m"
else
    echo "WRONG: the status says '$m', not the Jetson. journalctl -u ask -n 20:"
    sudo journalctl -u ask -n 20 --no-pager
    exit 1
fi

echo "== 6. test question (through nginx, as a tablet asks it)"
q="How long should water be boiled to make it safe to drink?"
echo "  Q: $q"
curl -sN --max-time 300 "http://127.0.0.1/api/ask/ask?q=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$q")" \
  | python3 -c '
import json, sys, textwrap, time
t0, first, ans = time.time(), None, ""
for line in sys.stdin:
    ev = json.loads(line)
    t = ev.get("type")
    if t == "stage": print("  ..", ev["text"], flush=True)
    elif t == "sources": print("  %d sources in %ss" % (len(ev["sources"]), ev["took"]), flush=True)
    elif t == "t":
        if first is None: first = time.time() - t0
        ans += ev["t"]
    elif t in ("busy", "error"): print("  " + t.upper() + ":", ev["text"])
    elif t == "done":
        if ev.get("text"): print("  " + ev["text"])
        print("  A:"); print(textwrap.indent(textwrap.fill(ans.strip(), 100), "     "))
        if ev.get("answer_s") is not None:
            print("  answered by: %s (%s)" % (ev.get("machine") or "?", ev.get("model")))
            print("  total %.1f s: search %ss, first word after %.1f s, answer %ss (read %s, wrote %s tokens/s)" % (
                time.time() - t0, ev["search_s"], first or 0, ev["answer_s"], ev["read_tps"], ev["write_tps"]))
            print("  the Pi alone took ~54 s for this question")
'
echo "== done. On a tablet, Ask Alex's status line should read '...(Jetson)'."
echo "   Fallback test: unplug the Jetson's Ethernet, ask again: it says 'writing an answer on the Pi'."
echo "   Back to the Pi only: bash ~/ask-jetson.sh --off"
