#!/usr/bin/env bash
# Install "Ask Alex" on the Pi. Safe to re-run.
#   bash ~/llm-setup.sh               build llama.cpp (first time, ~15 min), pick the model for this Pi's memory, start
#   bash ~/llm-setup.sh --model 4b    switch to Qwen3 4B (for a 16 GB Pi)
#   bash ~/llm-setup.sh --model 4b-q40  the same 4B model in Q4_0 (faster on the Pi 5's processor)
#   bash ~/llm-setup.sh --model 1.7b  switch back to Qwen3 1.7B
#   bash ~/llm-setup.sh --off         stop the model and the ask service (the page then says so); --on starts them again
# Pieces:
#   llama.service  llama-server (llama.cpp) as user 'llm', 127.0.0.1:8093 only, model from /srv/library/reference/llm
#   ask.service    ask.py as user 'ask', 127.0.0.1:8092 only: finds passages in the PDF index and Kiwix, asks the model
#   nginx          /api/ask/ -> ask.service, unbuffered so the answer appears word by word
# Settings live in /etc/alexandria/llm.env (its ASK_LLM* lines, from ask-jetson.sh, are kept on a re-run). Copy ask.py and this script to the Pi's home first
# (the model files arrive with llm-fetch.sh on the workbench).
set -euo pipefail
LIB=/srv/library
LLMDIR=$LIB/reference/llm
BIN=/usr/local/lib/alexandria/llama
ENV=/etc/alexandria/llm.env
SITE=/etc/nginx/sites-available/alexandria
M17=Qwen3-1.7B-Q4_K_M.gguf
M4=Qwen3-4B-Instruct-2507-Q4_K_M.gguf
M4Q0=Qwen3-4B-Instruct-2507-Q4_0.gguf

want=""
case "${1:-}" in
    --model) case "${2:-}" in 4b|4B) want=$M4 ;; 4b-q40|4B-Q40) want=$M4Q0 ;; 1.7b|1.7B) want=$M17 ;; *) echo "use --model 4b, --model 4b-q40 or --model 1.7b"; exit 1 ;; esac ;;
    --off) sudo systemctl disable --now ask.service llama.service; echo "stopped: model and ask service are off"; exit 0 ;;
    --on) sudo systemctl enable --now llama.service ask.service; echo "started (the model takes ~30 s to load)"; exit 0 ;;
    "") ;;
    *) echo "unknown option $1"; exit 1 ;;
esac

echo "== 1. checks"
mountpoint -q "$LIB" || { echo "STOP: $LIB is not mounted"; exit 1; }
[ -f "$HOME/ask.py" ] || { echo "STOP: copy ask.py to the Pi's home first"; exit 1; }
[ -f "$LLMDIR/$M17" ] || { echo "STOP: $LLMDIR/$M17 is missing - run llm-fetch.sh on the workbench first"; exit 1; }
src=$(ls "$LLMDIR"/llama.cpp-*.tar.gz 2>/dev/null | sort -V | tail -1 || true)
[ -n "$src" ] || { echo "STOP: no llama.cpp-*.tar.gz in $LLMDIR - run llm-fetch.sh on the workbench first"; exit 1; }
tag=$(basename "$src" .tar.gz); tag=${tag#llama.cpp-}
mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
echo "  memory ${mem_mb} MB, llama.cpp release $tag, cores $(nproc)"
sudo -v

echo "== 2. llama.cpp"
have=$(cat "$BIN/VERSION" 2>/dev/null || true)
if [ "$have" = "$tag" ] && [ -x "$BIN/llama-server" ]; then
    echo "  release $tag already built"
else
    missing=""
    for c in cmake g++ make; do command -v "$c" >/dev/null || missing=1; done
    if [ -n "$missing" ]; then
        echo "  installing the compiler and cmake (needs the internet over Ethernet, one time only)"
        sudo apt-get update -qq
        sudo apt-get install -y -qq cmake build-essential
    fi
    W=$HOME/llama-build
    rm -rf "$W"; mkdir -p "$W"
    tar xzf "$src" -C "$W" --strip-components=1
    echo "  building llama-server (about 10-20 minutes on the Pi 5; the fan will run)"
    jobs=3; [ "$mem_mb" -gt 6000 ] && jobs=4
    ( cd "$W" && cmake -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=ON \
          -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF >"$W/cmake.log" 2>&1 \
      && cmake --build build --target llama-server -j "$jobs" >"$W/build.log" 2>&1 ) \
      || { echo "STOP: the build failed; last lines of the log:"; tail -25 "$W/build.log" 2>/dev/null || tail -25 "$W/cmake.log"; exit 1; }
    sudo install -D -m 755 "$W/build/bin/llama-server" "$BIN/llama-server"
    echo "$tag" | sudo tee "$BIN/VERSION" >/dev/null
    v=$("$BIN/llama-server" --version 2>&1 || true)
    echo "  built: $(echo "$v" | sed -n 1p)"
    rm -rf "$W"
fi

echo "== 3. settings ($ENV)"
cur=""
[ -f "$ENV" ] && cur=$(sed -n 's/^MODEL=.*\///p' "$ENV")
if [ -z "$want" ]; then
    if [ -n "$cur" ]; then want=$cur
    elif [ "$mem_mb" -gt 8000 ] && [ -f "$LLMDIR/$M4" ]; then want=$M4
    else want=$M17; fi
fi
[ -f "$LLMDIR/$want" ] || { echo "STOP: $LLMDIR/$want is missing - run llm-fetch.sh on the workbench"; exit 1; }
if [ "$want" = "$M4" ] || [ "$want" = "$M4Q0" ]; then pdf=4; kiw=2; words=120; else pdf=4; kiw=2; words=140; fi
if [ "$mem_mb" -ge 6000 ]; then cap=6G
elif [ "$want" = "$M4" ] || [ "$want" = "$M4Q0" ]; then cap=3300M; echo "  NOTE: the 4B model on a 4 GB Pi leaves little room for searches and Kiwix; expect it to be slow"
else cap=2500M; fi
sudo mkdir -p /etc/alexandria
keep=""                                    # the Jetson settings (ask-jetson.sh, 5 Nov) survive a re-run
[ -f "$ENV" ] && keep=$(grep '^ASK_LLM' "$ENV" || true)
sudo tee "$ENV" >/dev/null <<EOF
# Ask Alex (llm-setup.sh). Change, then: sudo systemctl restart llama ask
MODEL=$LLMDIR/$want
CTX=4096
THREADS=4
ASK_PDF_PASSAGES=$pdf
ASK_KIWIX_PASSAGES=$kiw
ASK_PASSAGE_WORDS=$words
ASK_MAX_TOKENS=400
# Kiwix books to search, comma-separated book names (empty = every English book)
ASK_KIWIX_BOOKS=
EOF
if [ -n "$keep" ]; then
    printf '# Ask Alex on the Jetson (ask-jetson.sh)\n%s\n' "$keep" | sudo tee -a "$ENV" >/dev/null
    echo "  kept the Jetson settings: $(echo "$keep" | tr '\n' ' ')"
fi
echo "  model $want, $pdf PDF + $kiw Kiwix passages of ~$words words, memory cap $cap"

echo "== 4. users, program, services"
id llm >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin llm
id ask >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin ask
sudo install -D -m 755 "$HOME/ask.py" /usr/local/lib/alexandria/ask.py
sudo tee /etc/systemd/system/llama.service >/dev/null <<EOF
[Unit]
Description=Alexandria language model (llama.cpp llama-server)
After=local-fs.target
RequiresMountsFor=/srv/library

[Service]
User=llm
Group=llm
EnvironmentFile=$ENV
ExecStart=$BIN/llama-server -m \${MODEL} -c \${CTX} -t \${THREADS} -np 1 --host 127.0.0.1 --port 8093 --jinja --reasoning-budget 0
Restart=on-failure
RestartSec=10
Nice=10
CPUWeight=50
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/srv/library
MemoryMax=$cap

[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/systemd/system/ask.service >/dev/null <<EOF
[Unit]
Description=Alexandria Ask Alex
After=local-fs.target llama.service kiwix.service
RequiresMountsFor=/srv/library

[Service]
User=ask
Group=ask
EnvironmentFile=$ENV
ExecStart=/usr/bin/python3 /usr/local/lib/alexandria/ask.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadOnlyPaths=/srv/library
MemoryMax=512M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable llama.service ask.service >/dev/null 2>&1
sudo systemctl restart llama.service ask.service
printf '  loading the model'
code=""
for i in $(seq 1 120); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8093/health || true)
    [ "$code" = 200 ] && break
    if ! systemctl is-active --quiet llama.service; then break; fi
    printf '.'; sleep 2
done
echo
if [ "$code" != 200 ]; then
    echo "STOP: the model didn't come up; journalctl -u llama -n 25:"
    sudo journalctl -u llama -n 25 --no-pager
    exit 1
fi
echo "  llama.service loaded $want"

echo "== 5. nginx route /api/ask/"
sudo tee /etc/nginx/snippets/ask.conf >/dev/null <<'EOF'
location /api/ask/ {
    proxy_pass http://127.0.0.1:8092;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_buffering off;
    proxy_cache off;
    gzip off;
    proxy_read_timeout 600s;
}
EOF
if ! grep -q 'include snippets/ask.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-ask.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/ask.conf;' "$SITE"
fi
grep -q 'include snippets/ask.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-ask.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"
    exit 1
fi
sudo systemctl reload nginx
code=""
for i in $(seq 1 15); do                    # reload is asynchronous: wait for the new workers
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/api/ask/status || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "WRONG: /api/ask/status answered $code through nginx"; exit 1; }
echo "  OK: http://alexandria.lan/api/ask/status answers"

echo "== 6. test question (through nginx, as the tablet would ask it)"
q="How long should water be boiled to make it safe to drink?"
echo "  Q: $q"
curl -sN --max-time 600 "http://127.0.0.1/api/ask/ask?q=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$q")" \
  | python3 -c '
import json, sys, textwrap
ans = ""
for line in sys.stdin:
    ev = json.loads(line)
    t = ev.get("type")
    if t == "stage": print("  ..", ev["text"], flush=True)
    elif t == "sources":
        print("  sources found in %ss (%s):" % (ev["took"], ev["matched"]))
        for i, s in enumerate(ev["sources"], 1): print("   [%d] %s - %s" % (i, s["title"][:70], s["where"]))
    elif t == "t": ans += ev["t"]
    elif t in ("busy", "error"): print("  " + t.upper() + ":", ev["text"])
    elif t == "done":
        if ev.get("text"): print("  " + ev["text"])
        print("  A:"); print(textwrap.indent(textwrap.fill(ans.strip(), 100), "     "))
        if ev.get("answer_s") is not None:
            print("  timing: search %ss, answer %ss (read %s tokens/s, wrote %s tokens/s)" % (
                ev["search_s"], ev["answer_s"], ev["read_tps"], ev["write_tps"]))
'
echo "== done. Push the catalog (catalog-ask.tar.gz, then ./site-push.sh) and open http://alexandria.lan/ask/"
