#!/usr/bin/env bash
# Install (or update) the Alexandria game service on the Pi. Safe to re-run; rooms in progress are kept.
#   service   games.service, user 'games', 127.0.0.1:8094, rooms saved in /var/lib/alexandria-games/rooms.json
#   web       nginx /games/ (pages) and /api/games/ (data, live updates unbuffered) -> the service
# Unpack games-*.tar.gz in the Pi's home first (it makes ~/games), then run: bash ~/games/games-setup.sh
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/local/lib/alexandria/games

for f in server.py rules/__init__.py rules/checkers.py data/words.txt web/conquestmap.js web/islandbuildersgeo.js web/index.html web/room.html web/room.js web/checkers.js; do
    [ -f "$SRC/$f" ] || { echo "STOP: $SRC/$f is missing (unpack the whole games tarball first)"; exit 1; }
done
echo "== 1. checks"
python3 -c "import sys; assert sys.version_info >= (3, 7)" || { echo "STOP: needs Python 3.7 or newer"; exit 1; }
python3 -c "import sys; sys.path.insert(0, '$SRC'); from rules import GAMES; print('  games:', ', '.join(sorted(GAMES)))"

echo "== 2. program and user"
sudo mkdir -p "$DEST"
sudo rm -rf "$DEST/rules" "$DEST/web" "$DEST/data"   # fixed paths: replaced by this version below
sudo cp -r "$SRC/server.py" "$SRC/rules" "$SRC/web" "$SRC/data" "$DEST/"
sudo find "$DEST" -name __pycache__ -prune -exec rm -rf {} +
sudo chmod -R a+rX "$DEST"
id games >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin games
echo "  installed in $DEST"

echo "== 2b. Stockfish (chess computer; optional)"
SF=$(command -v stockfish || true); [ -z "$SF" ] && [ -x /usr/games/stockfish ] && SF=/usr/games/stockfish
if [ -n "$SF" ]; then
    echo "  Stockfish found: $SF (the chess computer uses it)"
elif [ "${1:-}" = "--stockfish" ]; then
    if sudo timeout 300 apt-get install -y stockfish >/tmp/stockfish-apt.txt 2>&1 || \
       { sudo timeout 300 apt-get update >>/tmp/stockfish-apt.txt 2>&1 && sudo timeout 300 apt-get install -y stockfish >>/tmp/stockfish-apt.txt 2>&1; }; then
        echo "  Stockfish installed: $(command -v stockfish || echo /usr/games/stockfish)"
    else
        echo "  Couldn't install Stockfish (no internet?); the built-in chess engine is used instead. tail /tmp/stockfish-apt.txt"
    fi
else
    echo "  Stockfish not installed: chess uses the built-in engine. To add it (needs internet once):"
    echo "    bash ~/games/games-setup.sh --stockfish"
fi

echo "== 3. service"
sudo tee /etc/systemd/system/games.service >/dev/null <<'EOF'
[Unit]
Description=Alexandria multiplayer games for the tablets
After=network.target

[Service]
User=games
Group=games
ExecStart=/usr/bin/python3 /usr/local/lib/alexandria/games/server.py
Environment=GAMES_PORT=8094
StateDirectory=alexandria-games
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
MemoryMax=512M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable games.service >/dev/null 2>&1
sudo systemctl restart games.service
code=""
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8094/api/games/info || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "STOP: the service did not answer; journalctl -u games -n 20:"; sudo journalctl -u games -n 20 --no-pager; exit 1; }
echo "  games.service $(systemctl is-active games.service): $(sudo journalctl -u games -n 1 --no-pager -o cat)"

if [ -x /usr/games/stockfish ] || command -v stockfish >/dev/null 2>&1; then
    sf=$(cd "$DEST" && sudo -u games python3 -c "import sys,time; sys.path.insert(0,'.'); from rules import chess as C; t=time.time(); m=C.stockfish_move(C.new(2),'hard'); print('ok' if m else 'none', round(time.time()-t,1))" 2>&1 || true)
    case "$sf" in
        ok*) echo "  chess computer: Stockfish answers (hard move took ${sf#ok }s)" ;;
        *)   echo "  WARNING: Stockfish is installed but didn't answer for the games user: $sf (chess falls back to the built-in engine)" ;;
    esac
fi

echo "== 4. nginx routes /games/ and /api/games/"
sudo tee /etc/nginx/snippets/games.conf >/dev/null <<'EOF'
location = /games { return 301 /games/; }
location ^~ /games/ {
    proxy_pass http://127.0.0.1:8094;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
}
location ^~ /api/games/ {
    proxy_pass http://127.0.0.1:8094;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    # live updates (Server-Sent Events): pass every message straight through
    proxy_buffering off;
    proxy_cache off;
    gzip off;
    proxy_read_timeout 3600s;
}
EOF
if ! grep -q 'include snippets/games.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-games.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/games.conf;' "$SITE"
fi
grep -q 'include snippets/games.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-games.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"
    exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: poll until the new workers route /api/games/
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/api/games/info || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "WRONG: /api/games/info answered $code through nginx"; exit 1; }
page=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/games/ || true)
[ "$page" = 200 ] || { echo "WRONG: /games/ answered $page through nginx"; exit 1; }
echo "  OK: http://alexandria.lan/games/ answers"

echo "== 5. live-update check (through nginx, as a tablet would connect)"
live=$(curl -s -N --max-time 4 http://127.0.0.1/api/games/room/QQQQ/events || true)
case "$live" in
    *'"gone": true'*) echo "  OK: live updates pass through nginx unbuffered" ;;
    *) echo "WRONG: the live-update stream didn't come through; got: ${live:0:200}"; exit 1 ;;
esac
echo
echo "Done. On a tablet open http://alexandria.lan/games/ (the home page link arrives with games-patch.py)."
