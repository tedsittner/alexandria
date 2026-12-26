#!/usr/bin/env bash
# Install (or update) the Alexandria weather receiver on the Pi (APP-13). Safe to re-run; readings are kept.
#   service   weather.service, user 'weather', 127.0.0.1:8095, Python standard library only
#   data      /srv/library/_system/weather/weather.sqlite (library partition, so it survives a read-only root;
#             _system is already blocked from /files/)
#   web       nginx /weather/ (page) and /api/weather/ (console reports + data) -> the service
# Unpack weather-*.tar.gz in the Pi's home first (it makes ~/weather), then:
#   bash ~/weather/weather-setup.sh                      install or update
#   bash ~/weather/weather-setup.sh --list               stations seen so far, with their names
#   bash ~/weather/weather-setup.sh --name MAC "Name"    name a station (MAC as shown by --list)
#   bash ~/weather/weather-setup.sh --keys               store the ambientweather.net keys (asks; nothing is shown)
#   bash ~/weather/weather-setup.sh --online             is the online source working, and how much history is in
#   bash ~/weather/weather-setup.sh --keys-remove        stop using ambientweather.net
# Keys live in /etc/alexandria/ambient.env (root:weather, mode 640). Never paste them into a chat or a script.
set -euo pipefail
SITE=/etc/nginx/sites-available/alexandria
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST=/usr/local/lib/alexandria/weather
DATA=/srv/library/_system/weather
NAMES=/etc/alexandria/weather-stations.json
KEYS=/etc/alexandria/ambient.env
PORT=8095

list_stations() {
    local j
    j=$(curl -s --max-time 5 http://127.0.0.1:$PORT/api/weather/now || true)
    [ -n "$j" ] || { echo "The weather service isn't answering (is it installed?)"; return 1; }
    printf '%s' "$j" | python3 -c '
import json, sys, time
d = json.load(sys.stdin)
def t(x): return time.strftime("%Y-%m-%d %H:%M", time.localtime(x)) if x else "never"
if not d["stations"]:
    print("  No station has reported yet.")
for s in d["stations"]:
    print("  %-18s %-12s %-8s latest %s (%s)" % (s["mac"], s["name"], s["model"] or "", t(s["ts"]),
          "via ambientweather.net" if s.get("source") == "awn" else "direct" if s.get("source") else "-"))
    extra = []
    if s.get("last_direct"): extra.append("console last sent here directly %s" % t(s["last_direct"]))
    if s.get("history_from"): extra.append("history from %s%s" % (t(s["history_from"])[:10], "" if s.get("history_complete") else ", still loading"))
    if extra: print("  %18s %s" % ("", "; ".join(extra)))
seen = set("".join(ch for ch in s["mac"].upper() if ch.isalnum()) for s in d["stations"])
waiting = [k for k in d.get("named", []) if "".join(ch for ch in k if ch.isalnum()) not in seen]
if waiting:
    print("  Named and waiting for a first report: " + ", ".join(waiting))
if d.get("named"):
    print("  Only named stations can be added (%d named)." % len(d["named"]))
for r in d.get("turned_away", []):
    print("  TURNED AWAY since the service started: %s, %d report(s), last %s" % (r["key"], r["times"], t(r["last"])))
if d.get("turned_away"):
    print("  If one of those is your own console, name it with that exact key:  --name KEY \"Name\"")
o = d.get("online") or {}
if not o.get("configured"):
    print("  Online source: not set up (bash ~/weather/weather-setup.sh --keys)")
elif o.get("error") and (not o.get("last_ok") or (o.get("last_error") or 0) > o["last_ok"]):
    print("  Online source: paused: %s (last worked %s)" % (o["error"], t(o.get("last_ok"))))
else:
    print("  Online source: OK, %s station(s) on the account, last checked %s" % (o.get("stations"), t(o.get("last_ok"))))'
}

case "${1:-}" in
    --list|--online) list_stations; exit 0 ;;
    --keys)
        id weather >/dev/null 2>&1 || { echo "STOP: install first (bash ~/weather/weather-setup.sh)"; exit 1; }
        echo "Paste the two keys from ambientweather.net (Account > API Keys). Nothing shows as you type or paste."
        read -r -s -p "  Application key: " ak; echo
        read -r -s -p "  API key: " pk; echo
        ak=$(printf '%s' "$ak" | tr -d '[:space:]'); pk=$(printf '%s' "$pk" | tr -d '[:space:]')
        if [ -z "$ak" ] || [ -z "$pk" ]; then echo "STOP: both keys are needed; nothing changed"; exit 1; fi
        old_umask=$(umask); umask 077
        tmp=$(mktemp)
        printf 'AMBIENT_APP_KEY=%s\nAMBIENT_API_KEY=%s\n' "$ak" "$pk" > "$tmp"
        umask "$old_umask"; unset ak pk
        sudo mkdir -p /etc/alexandria
        sudo install -o root -g weather -m 640 "$tmp" "$KEYS"
        rm -f "$tmp"
        echo "  keys saved in $KEYS (readable by root and the weather service only)"
        sudo systemctl restart weather.service
        echo "  asking ambientweather.net (up to a minute)..."
        res=""
        for i in $(seq 1 30); do
            sleep 2
            res=$(curl -s --max-time 5 http://127.0.0.1:$PORT/api/weather/now | python3 -c '
import json, sys
o = json.load(sys.stdin).get("online") or {}
print("ok" if o.get("last_ok") else ("err " + o["error"]) if o.get("error") else "")' 2>/dev/null || true)
            [ -n "$res" ] && break
        done
        case "$res" in
            ok) echo "  OK: connected. History loads in the background (about an hour for a year of both stations)." ;;
            err*) echo "  NOT YET: ${res#err }" ;;
            *) echo "  No answer yet; check again in a few minutes with --online" ;;
        esac
        list_stations; exit 0 ;;
    --keys-remove)
        if [ -f "$KEYS" ]; then sudo rm -f "$KEYS"; sudo systemctl restart weather.service; echo "  keys removed; the online source is off"
        else echo "  no keys stored"; fi
        exit 0 ;;
    --name)
        [ $# -eq 3 ] || { echo "Use: $0 --name MAC \"Name\""; exit 1; }
        sudo mkdir -p /etc/alexandria
        sudo python3 - "$NAMES" "$2" "$3" <<'PY'
import json, os, sys
path, mac, name = sys.argv[1], sys.argv[2].upper(), sys.argv[3].strip()
d = {}
if os.path.exists(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
if name:
    d[mac] = name
else:
    d.pop(mac, None)
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f, indent=1, sort_keys=True)
os.chmod(tmp, 0o644)
os.replace(tmp, path)
print("  %s is now called %s" % (mac, name or "(default name)"))
PY
        list_stations; exit 0 ;;
    "") ;;
    *) echo "Unknown option $1 (use --list, --online, --keys, --keys-remove or --name MAC \"Name\")"; exit 1 ;;
esac

for f in server.py web/index.html web/weather.css web/weather.js; do
    [ -f "$SRC/$f" ] || { echo "STOP: $SRC/$f is missing (unpack the whole weather tarball first)"; exit 1; }
done
echo "== 1. checks"
python3 -c "import sys, sqlite3; assert sys.version_info >= (3, 7)" || { echo "STOP: needs Python 3.7+ with sqlite3"; exit 1; }
mountpoint -q /srv/library || { echo "STOP: /srv/library is not mounted"; exit 1; }
ports=$(ss -ltnH "sport = :$PORT" 2>/dev/null || true)
if [ -n "$ports" ] && ! systemctl is-active --quiet weather.service; then
    echo "STOP: something else already listens on port $PORT:"; echo "$ports"; exit 1
fi
year=$(date +%Y)
[ "$year" -ge 2026 ] || { echo "STOP: the clock says $year; readings are stamped with the Pi's clock. Fix the time first."; exit 1; }
echo "  ok (clock $(date '+%Y-%m-%d %H:%M %Z'))"

echo "== 2. program, user and data folder"
id weather >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin weather
sudo mkdir -p "$DEST"
sudo rm -rf "$DEST/web"
sudo cp -r "$SRC/server.py" "$SRC/web" "$DEST/"
sudo chmod -R a+rX "$DEST"
sudo mkdir -p "$DATA"
sudo chown weather:weather "$DATA"
sudo chmod 755 "$DATA"
echo "  program in $DEST, readings in $DATA"

echo "== 3. service"
sudo tee /etc/systemd/system/weather.service >/dev/null <<EOF
[Unit]
Description=Alexandria weather receiver (Ambient Weather consoles)
After=network.target srv-library.mount
RequiresMountsFor=/srv/library

[Service]
User=weather
Group=weather
ExecStart=/usr/bin/python3 $DEST/server.py
Environment=WEATHER_PORT=$PORT
Environment=WEATHER_DB=$DATA/weather.sqlite
Environment=WEATHER_NAMES=$NAMES
Restart=on-failure
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$DATA
ProtectHome=yes
PrivateTmp=yes
MemoryMax=256M

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable weather.service >/dev/null 2>&1
sudo systemctl restart weather.service
code=""
for i in $(seq 1 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/api/weather/now || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "STOP: the service did not answer; journalctl -u weather -n 20:"; sudo journalctl -u weather -n 20 --no-pager; exit 1; }
echo "  weather.service $(systemctl is-active weather.service): $(sudo journalctl -u weather -n 1 --no-pager -o cat)"

echo "== 4. nginx routes /weather/ and /api/weather/"
sudo tee /etc/nginx/snippets/weather.conf >/dev/null <<EOF
location = /weather { return 301 /weather/; }
location ^~ /weather/ {
    proxy_pass http://127.0.0.1:$PORT;
    proxy_http_version 1.1;
    proxy_set_header Host \$host;
}
location ^~ /api/weather/ {
    proxy_pass http://127.0.0.1:$PORT;
    proxy_http_version 1.1;
    proxy_set_header Host \$host;
    proxy_set_header X-Alx-Public 1;      # the pages get station ids, never the consoles' keys (server.py public_id)
    proxy_set_header Connection "";
    client_max_body_size 64k;
}
EOF
if ! grep -q 'include snippets/weather.conf' "$SITE"; then
    sudo cp -p "$SITE" "$HOME/alexandria-nginx-before-weather.conf"
    ADDED=1
    sudo sed -i '/include snippets\/kiwix.conf;/a\    include snippets/weather.conf;' "$SITE"
fi
grep -q 'include snippets/weather.conf' "$SITE" || { echo "STOP: could not add the include to $SITE (no kiwix include line found)"; exit 1; }
[ -L /etc/nginx/sites-enabled/alexandria ] || echo "  WARNING: /etc/nginx/sites-enabled/alexandria is not a link to sites-available (see where-things-live)"
if ! sudo nginx -t 2>/tmp/nginx-t.txt; then
    cat /tmp/nginx-t.txt
    # only undo a line added in this run: the saved copy from the first install is older than later changes to the site file
    [ "${ADDED:-0}" = 1 ] && sudo cp -p "$HOME/alexandria-nginx-before-weather.conf" "$SITE"
    echo "STOP: nginx rejected the change; the previous config is back in place"
    exit 1
fi
sudo systemctl reload nginx
# reload is asynchronous: poll until the new workers route /api/weather/
code=""
for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: alexandria.lan' http://127.0.0.1/api/weather/now || true)
    [ "$code" = 200 ] && break
    sleep 1
done
[ "$code" = 200 ] || { echo "WRONG: /api/weather/now answered $code through nginx"; exit 1; }
page=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: alexandria.lan' http://127.0.0.1/weather/ || true)
[ "$page" = 200 ] || { echo "WRONG: /weather/ answered $page through nginx"; exit 1; }
echo "  OK: http://alexandria.lan/weather/ answers"

echo "== 5. a console's report, as a console would send it (test only, not stored)"
r1=$(curl -s --max-time 5 -H 'Host: alexandria.lan' 'http://127.0.0.1/api/weather/report?&PASSKEY=SELFTEST&stationtype=AMBWeatherV4.3.4&tempf=50.0' || true)
case "$r1" in "OK (test"*) echo "  OK through the house-LAN side" ;; *) echo "WRONG: got '$r1'"; exit 1 ;; esac
addrs=$(ip -4 addr show 2>/dev/null || true)   # no 'cmd | grep -q' under pipefail
if [[ "$addrs" == *"inet 10.42.0.1/"* ]]; then
    r2=$(curl -s --max-time 5 'http://10.42.0.1/api/weather/report?&PASSKEY=SELFTEST&tempf=50.0' || true)
    case "$r2" in
        "OK (test"*) echo "  OK through the library WiFi address 10.42.0.1" ;;
        *) echo "  WARNING: 10.42.0.1 answered '${r2:0:80}' (a console on the library WiFi may need the name alexandria.lan)" ;;
    esac
else
    echo "  (library WiFi address 10.42.0.1 not up right now; not checked)"
fi

echo "== 6. library colors and fonts (added by nginx, see alx-chrome-setup.sh)"
pg=$(curl -s --max-time 5 -H 'Accept-Encoding: identity' -H 'Host: alexandria.lan' http://127.0.0.1/weather/ || true)
case "$pg" in
    *alx-apps.css*) echo "  OK: /weather/ gets the library stylesheet" ;;
    *) echo "  NOTE: /weather/ works but nginx isn't adding the library stylesheet yet; run: bash ~/alx-chrome-setup.sh" ;;
esac

echo
echo "Done. Stations seen so far:"
list_stations || true
if [ ! -f "$KEYS" ]; then
    echo
    echo "To read the stations from ambientweather.net while online (and load their history):"
    echo "  bash ~/weather/weather-setup.sh --keys"
fi
cat <<'EOF'

For when the internet is down, in the awnet app for each console > Customized:
  Enable on · Protocol: Ambient Weather · Server IP / Hostname: alexandria.lan
  Path: /api/weather/report?   (keep the question mark) · Port: 80 · Upload interval: 60
Then open Weather > Our weather stations (or Tools) on a tablet, and check with:  bash ~/weather/weather-setup.sh --list
EOF
