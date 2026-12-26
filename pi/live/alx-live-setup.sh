#!/usr/bin/env bash
# Live readings for the System page and a saved weather forecast (tracker APP-16, APP-17). Run on the Pi:
#   bash ~/alx-live/alx-live-setup.sh            install or update (safe to re-run); run it with ssh -t so sudo can ask
#   bash ~/alx-live/alx-live-setup.sh --off      stop both timers
# Installs /usr/local/lib/alexandria/live/{live.py,forecast-fetch.py} and two systemd timers, both running as the user who runs this:
#   alx-live.timer      every minute: site/status/live.json (temperature, uptime, disk free)
#   alx-forecast.timer  hourly: site/status/forecast.json from api.weather.gov, only when the Pi has internet
# site-push.sh (catalog-extras-2026-11-02 or later) leaves both files alone.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LIB=/usr/local/lib/alexandria/live
if ! sudo -v; then echo "STOP: sudo needs your password; run this with ssh -t"
elif [ "${1:-}" = "--off" ]; then
    sudo systemctl disable --now alx-live.timer alx-forecast.timer; echo "== both timers stopped"
elif [ ! -d /srv/library/site/status ]; then
    echo "STOP: /srv/library/site/status is missing - push the catalog first"
else
    echo "== 1. programs"
    sudo install -D -m 755 "$HERE/live.py" "$LIB/live.py"
    sudo install -D -m 755 "$HERE/forecast-fetch.py" "$LIB/forecast-fetch.py"
    echo "== 2. timers"
    sudo tee /etc/systemd/system/alx-live.service >/dev/null <<UNIT
[Unit]
Description=Alexandria live readings for the System page
RequiresMountsFor=/srv/library
[Service]
Type=oneshot
User=$(id -un)
ExecStart=/usr/bin/python3 $LIB/live.py
Nice=15
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=-/srv/library/site/status
UNIT
    sudo tee /etc/systemd/system/alx-live.timer >/dev/null <<'UNIT'
[Unit]
Description=Alexandria live readings, every minute
[Timer]
OnBootSec=30
OnUnitActiveSec=60
AccuracySec=10
[Install]
WantedBy=timers.target
UNIT
    sudo tee /etc/systemd/system/alx-forecast.service >/dev/null <<UNIT
[Unit]
Description=Alexandria saved weather forecast (api.weather.gov, when online)
RequiresMountsFor=/srv/library
After=network-online.target
[Service]
Type=oneshot
User=$(id -un)
ExecStart=/usr/bin/python3 $LIB/forecast-fetch.py
Nice=15
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=-/srv/library/site/status
TimeoutStartSec=180
UNIT
    sudo tee /etc/systemd/system/alx-forecast.timer >/dev/null <<'UNIT'
[Unit]
Description=Alexandria saved weather forecast, hourly
[Timer]
OnBootSec=3min
OnUnitActiveSec=1h
RandomizedDelaySec=5min
Persistent=true
[Install]
WantedBy=timers.target
UNIT
    sudo systemctl daemon-reload
    sudo systemctl enable --now alx-live.timer alx-forecast.timer >/dev/null 2>&1
    echo "== 3. first run"
    sudo systemctl start alx-live.service
    sudo systemctl start alx-forecast.service
    lj=$(curl -s http://127.0.0.1/status/live.json || true)
    echo "   live.json:      ${lj:-NOT SERVED}"
    python3 "$LIB/forecast-fetch.py" --show | head -6
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/status/forecast.json || true)
    echo "   forecast.json answers $code through nginx (200 = saved; 404 = nothing saved yet, e.g. no internet)"
    systemctl list-timers alx-live.timer alx-forecast.timer --no-pager | head -4
    echo "== done. Undo with: bash ~/alx-live/alx-live-setup.sh --off"
fi
