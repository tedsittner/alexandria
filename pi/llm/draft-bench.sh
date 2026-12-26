#!/usr/bin/env bash
# Ask Alex speed test with a draft model (speculative decoding). Runs on the Pi; changes nothing in the live setup.
#   bash ~/draft-bench.sh
# Starts a second llama-server with the same 4B model plus a draft model, and a second ask.py pointed at it (both on
# free ports it picks, 127.0.0.1 only), then asks the same questions of the live Ask Alex and the test one, one at a time,
# and prints the time and writing speed of each. Done once with each draft (Q8_0, then Q4_0). About 10 minutes.
# Everything it starts is stopped when it ends (or on Ctrl-C). Don't use Ask Alex on the tablets while it runs.
set -uo pipefail
ENV=/etc/alexandria/llm.env
BIN=/usr/local/lib/alexandria/llama/llama-server
LLMDIR=/srv/library/reference/llm
ASKPY=/usr/local/lib/alexandria/ask.py
OUT=$HOME/draft-bench-$(date +%Y%m%d-%H%M).txt
QS=("How long should water be boiled to make it safe to drink?"
    "How do I stop heavy bleeding from a leg wound?"
    "What size wire for a 30 amp 12 volt circuit?"
    "How do I can green beans safely?")

[ -r "$ENV" ] || { echo "STOP: $ENV not found - is Ask Alex installed?"; exit 1; }
set -a; . "$ENV"; set +a
[ -x "$BIN" ] || { echo "STOP: $BIN not found"; exit 1; }
# llama.cpp renames its draft options from release to release (2 Nov: --draft-max became --spec-draft-n-max), so take
# whichever names this build lists, leaving out the ones it marks as removed
HELP=$("$BIN" --help 2>&1 | grep -v "has been removed")
pick() { local f; for f in "$@"; do if grep -qE -- "(^|[ ,])$f([ ,=]|$)" <<<"$HELP"; then echo "$f"; return; fi; done; }
MDF=$(pick --spec-draft-model --model-draft -md)
[ -n "$MDF" ] || { echo "STOP: this llama-server build has no draft-model option; its draft options are:"; grep -iE "draft|spec" <<<"$HELP" | head -20; exit 1; }
MAXF=$(pick --spec-draft-n-max --draft-max); MINF=$(pick --spec-draft-n-min --draft-min)
PMINF=$(pick --spec-draft-p-min --draft-p-min); CDF=$(pick --spec-draft-ctx-size --ctx-size-draft -cd)
DRAFT_OPTS=()
[ -n "$MAXF" ] && DRAFT_OPTS+=("$MAXF" 16)
[ -n "$MINF" ] && DRAFT_OPTS+=("$MINF" 1)
[ -n "$PMINF" ] && DRAFT_OPTS+=("$PMINF" 0.75)
[ -n "$CDF" ] && DRAFT_OPTS+=("$CDF" "$CTX")
curl -fs http://127.0.0.1:8092/status >/dev/null || { echo "STOP: the live Ask Alex (ask.service) isn't answering"; exit 1; }
for d in Qwen3-0.6B-Q8_0.gguf Qwen3-0.6B-Q4_0.gguf; do
    [ -f "$LLMDIR/$d" ] || { echo "STOP: $LLMDIR/$d is missing - run draft-fetch.sh in WSL first"; exit 1; }
done

pids=()
stop_test() { for p in "${pids[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done; wait 2>/dev/null; pids=(); }

# one question to one ask.py: prints "seconds write_tps read_tps words"
ask_one() {
    local port=$1 q=$2 t0 t1
    t0=$(date +%s.%N)
    curl -sN --max-time 900 "http://127.0.0.1:$port/ask?q=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$q")" > /tmp/draft-bench.$port
    t1=$(date +%s.%N)
    python3 - "$t0" "$t1" /tmp/draft-bench.$port <<'PY'
import json, sys
t0, t1, f = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
words, done = "", {}
for line in open(f, encoding="utf-8"):
    try: e = json.loads(line)
    except ValueError: continue
    if e.get("type") == "t": words += e["t"]
    if e.get("type") == "done": done = e
print("%6.1f s   write %5.1f tok/s   read %6.1f tok/s   %3d words%s" % (t1 - t0, done.get("write_tps", 0), done.get("read_tps", 0),
      len(words.split()), "" if done.get("write_tps") else "   (no answer: %s)" % (done.get("text") or "?")))
PY
}

# two ports nothing else is using (3 Nov: 8095 was already taken on the Pi)
free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()'; }
LP=$(free_port); AP=$(free_port)
while [ "$AP" = "$LP" ]; do AP=$(free_port); done

start_test() {   # $1 = draft file
    "$BIN" -m "$MODEL" -c "$CTX" -t "$THREADS" -np 1 --host 127.0.0.1 --port "$LP" --jinja --reasoning-budget 0 \
        "$MDF" "$LLMDIR/$1" "${DRAFT_OPTS[@]}" > /tmp/draft-bench-llama.log 2>&1 &
    pids+=($!)
    for i in $(seq 1 120); do curl -fs http://127.0.0.1:$LP/health >/dev/null 2>&1 && break; sleep 1; done
    curl -fs http://127.0.0.1:$LP/health >/dev/null || { echo "STOP: the test llama-server didn't start; last lines:"; tail -15 /tmp/draft-bench-llama.log; exit 1; }
    ASK_PORT=$AP ASK_LLM=http://127.0.0.1:$LP python3 "$ASKPY" > /tmp/draft-bench-ask.log 2>&1 &
    pids+=($!)
    for i in $(seq 1 20); do curl -fs http://127.0.0.1:$AP/status >/dev/null 2>&1 && break; sleep 1; done
    curl -fs http://127.0.0.1:$AP/status >/dev/null || { echo "STOP: the test ask.py didn't start; last lines:"; tail -15 /tmp/draft-bench-ask.log; exit 1; }
}

{
trap 'stop_test' EXIT INT TERM
echo "Ask Alex draft-model test, $(date '+%Y-%m-%d %H:%M'), model $(basename "$MODEL"), $THREADS threads"
echo "llama-server $("$BIN" --version 2>&1 | grep -m1 -i version); draft options: $MDF ${DRAFT_OPTS[*]}"
for d in Qwen3-0.6B-Q8_0.gguf Qwen3-0.6B-Q4_0.gguf; do
    echo
    echo "== draft $d"
    start_test "$d"
    ask_one "$AP" "What is the boiling point of water?" >/dev/null     # warm-up: loads both models' first pages
    for q in "${QS[@]}"; do
        echo "  $q"
        printf '    live (no draft)  '; ask_one 8092 "$q"
        printf '    with draft       '; ask_one "$AP" "$q"
    done
    grep -iE "draft acceptance|accept" /tmp/draft-bench-llama.log | tail -3 | sed 's/^/    llama: /'
    stop_test
done
echo
echo "Answers are just as good either way: the draft only proposes words, and the 4B model keeps or rejects each one."
echo "Wording can differ a little between runs, as it does when you ask the same question twice."
echo "Saved as $OUT"
} 2>&1 | tee "$OUT"
