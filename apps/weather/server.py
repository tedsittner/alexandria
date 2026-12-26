#!/usr/bin/env python3
"""Alexandria weather receiver (APP-13). Python standard library only.

Ambient Weather consoles (WS-2902, WS-2000, ...) send their readings here with the awnet app's
"Customized" server setting: Server = alexandria.lan, Port = 80, Path = /api/weather/report?
Protocol "Ambient Weather" (preferred) or "Weather Underground". Ecowitt-style POSTs are accepted too.

  GET  /api/weather/report?...   (or POST) a console report; answers 200 "OK"
  GET  /api/weather/now          every station seen, with its latest reading. Through nginx (header X-Alx-Public,
                                 see weather-setup.sh) a station's "mac" is a made-up id, not its key; the
                                 other routes take either as station=
  GET  /api/weather/history?station=MAC&hours=24      readings averaged into at most ~300 points
  GET  /api/weather/days?station=MAC&days=30          daily high, low, rain, top gust
  GET  /api/weather/csv?station=MAC&days=7            raw readings as CSV
  GET  /weather/                 the page (web/)

Readings are stored in SQLite at $WEATHER_DB (default /srv/library/_system/weather/weather.sqlite),
stamped with the Pi's own clock (consoles off the internet lose their time).
Station names: /etc/alexandria/weather-stations.json {"MAC": "Name"}; then the name given on ambientweather.net;
then "Station" and the end of its key.

ONLINE SOURCE (optional): with keys in /etc/alexandria/ambient.env (AMBIENT_APP_KEY, AMBIENT_API_KEY; written by
weather-setup.sh --keys), a background thread also reads the stations from ambientweather.net whenever the Pi has
internet: every station's latest reading once a minute (skipped for a station whose console is already sending
here directly), gaps since the Pi was last online, and older history going back AMBIENT_BACKFILL_DAYS (default 365).
Offline it just waits and tries again. Readings from both sources share one table; near-duplicates are skipped.
"""
import csv, hashlib, io, json, math, os, sqlite3, threading, time
import urllib.error, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

PORT = int(os.environ.get("WEATHER_PORT", "8095"))
DB = os.environ.get("WEATHER_DB", "/srv/library/_system/weather/weather.sqlite")
NAMES = os.environ.get("WEATHER_NAMES", "/etc/alexandria/weather-stations.json")
KEYS = os.environ.get("AMBIENT_KEYS", "/etc/alexandria/ambient.env")
AWN_BASE = os.environ.get("AMBIENT_BASE", "https://rt.ambientweather.net/v1")
AWN_POLL = float(os.environ.get("AMBIENT_POLL", "60"))       # seconds between rounds while online
AWN_PAGES = int(os.environ.get("AMBIENT_PAGES", "10"))       # history pages per station per round (288 readings each)
DIRECT_FRESH = 300        # a console that sent here within this many seconds makes the online "latest" redundant
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_STATIONS = 8          # the library WiFi is open: don't let strangers fill the disk. Stations named in
                          # weather-stations.json close the door: after that, only those keys can be added.
MIN_GAP = 8               # seconds; faster reports from one station are ignored
# columns kept for graphs; everything the console sends is also kept in `raw`
COLS = ["tempf", "humidity", "baromrelin", "baromabsin", "windspeedmph", "windgustmph", "winddir",
        "dailyrainin", "hourlyrainin", "solarradiation", "uv", "tempinf", "humidityin"]
WEB_FILES = {"index.html": "text/html; charset=utf-8", "weather.css": "text/css; charset=utf-8",
             "weather.js": "text/javascript; charset=utf-8"}

LOCK = threading.Lock()
_names = {"mtime": None, "map": {}}


def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB, check_same_thread=False, timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA synchronous=NORMAL")
    c.execute("CREATE TABLE IF NOT EXISTS stations (mac TEXT PRIMARY KEY, stationtype TEXT, first_seen INTEGER,"
              " last_seen INTEGER, reports INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS readings (station TEXT, ts INTEGER, %s, raw TEXT)"
              % ", ".join(k + " REAL" for k in COLS))
    c.execute("CREATE INDEX IF NOT EXISTS readings_st_ts ON readings(station, ts)")
    for sql in ("ALTER TABLE readings ADD COLUMN source TEXT", "ALTER TABLE stations ADD COLUMN label TEXT",
                "ALTER TABLE stations ADD COLUMN last_direct INTEGER",
                "ALTER TABLE awn_sync ADD COLUMN gap_hi INTEGER", "ALTER TABLE awn_sync ADD COLUMN gap_cur INTEGER"):
        try:
            c.execute(sql)
        except sqlite3.OperationalError:
            pass          # already there
    c.execute("CREATE TABLE IF NOT EXISTS awn_sync (mac TEXT PRIMARY KEY, top INTEGER, bottom INTEGER,"
              " complete INTEGER DEFAULT 0, pages INTEGER DEFAULT 0, gap_hi INTEGER, gap_cur INTEGER)")
    c.commit()
    return c


CONN = None


def names():
    try:
        m = os.stat(NAMES).st_mtime
    except OSError:
        return {}
    if m != _names["mtime"]:
        try:
            with open(NAMES, encoding="utf-8") as f:
                d = json.load(f)
            _names["map"] = {k.upper(): str(v) for k, v in d.items()} if isinstance(d, dict) else {}
        except (OSError, ValueError):
            _names["map"] = {}
        _names["mtime"] = m
    return _names["map"]


def public_id(mac):
    """What the pages are given in place of a station's key. A console's key (its MAC) is all it takes to send
    readings as that console, and the library WiFi is open, so the key itself never leaves the Pi (13 Nov 2026)."""
    return "S" + hashlib.sha256(("alexandria weather " + mac).encode()).hexdigest()[:11].upper()


def station_key(given):
    """The station a page means: its public id, or the key itself (weather-setup.sh on the Pi uses keys)."""
    given = (given or "").upper()
    with LOCK:
        macs = [r[0] for r in CONN.execute("SELECT mac FROM stations")]
    for mac in macs:
        if given == public_id(mac):
            return mac
    return given


def model_of(stationtype):
    st = (stationtype or "").lower()
    if st.startswith("ambweatherpro"):
        return "WS-2000"
    if st.startswith("ambweatherv"):
        return "WS-2902"
    if st.startswith("ws-") or st.startswith("ws"):
        return stationtype
    return ""


def bare(key):
    """A station key without its punctuation: 02:00:00:AA:BB:01 and 020000AABB01 are the same console."""
    return "".join(ch for ch in (key or "").upper() if ch.isalnum())


def named(key):
    """The name weather-stations.json gives this key, however the key is punctuated there. None if it has none."""
    listed = names()
    if key.upper() in listed:
        return listed[key.upper()]
    b = bare(key)
    for k, v in listed.items():
        if bare(k) == b:
            return v
    return None


TURNED_AWAY = {}          # key -> [times, last time]: reports refused because the key isn't a named station (kept
                          # in memory only, at most 20; shown by weather-setup.sh --list, never to the pages)


def name_of(mac, stationtype, label=None):
    n = named(mac)
    if n:
        return n
    if label:
        return label
    return "Station " + mac[-5:]


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def parse_report(target, body):
    """Ambient sends GET <path>?&PASSKEY=..&tempf=.. (or <path>&PASSKEY=.. if the path lacks '?'),
    Weather Underground sends ?ID=..&PASSWORD=..&tempf=.., Ecowitt POSTs a form body."""
    q = ""
    for sep in ("?", "&"):
        i = target.find(sep)
        if i >= 0:
            q = target[i + 1:]
            break
    params = {}
    for src in (q, body):
        for k, v in parse_qs(src, keep_blank_values=False).items():
            params[k] = v[-1]
    key = params.pop("PASSKEY", None) or params.pop("ID", None) or ""
    params.pop("PASSWORD", None)
    key = "".join(ch for ch in key.upper() if ch.isalnum() or ch in ":-_")[:40]
    return key, params


def store(key, params):
    now = int(time.time())
    if key.startswith("SELFTEST"):
        return "OK (test, not stored)"
    if not key:
        return None
    vals = [num(params.get(k)) for k in COLS]
    if all(v is None for v in vals):
        return None
    st = params.get("stationtype", "")[:40]
    with LOCK:
        row = CONN.execute("SELECT last_seen FROM stations WHERE mac=?", (key,)).fetchone()
        if row is None:
            if names() and named(key) is None:
                # once the household's consoles are named in weather-stations.json, nobody else can add a station
                if key in TURNED_AWAY or len(TURNED_AWAY) < 20:
                    c = TURNED_AWAY.setdefault(key, [0, 0])
                    c[0], c[1] = c[0] + 1, now
                return "OK (not one of this library's stations, not stored)"
            n = CONN.execute("SELECT COUNT(*) FROM stations").fetchone()[0]
            if n >= MAX_STATIONS:
                return "OK (station limit reached, not stored)"
            CONN.execute("INSERT INTO stations (mac, stationtype, first_seen, last_seen, reports) VALUES (?,?,?,?,0)",
                         (key, st, now, now))
        else:
            last_direct = CONN.execute("SELECT last_direct FROM stations WHERE mac=?", (key,)).fetchone()[0]
            if now - (last_direct or 0) < MIN_GAP:
                return "OK"
        raw = {k[:40]: v[:40] for k, v in list(params.items())[:120]}     # a report is at most ~10 KB stored
        CONN.execute("INSERT INTO readings (station, ts, %s, raw, source) VALUES (?,?,%s,?,'console')"
                     % (",".join(COLS), ",".join("?" * len(COLS))),
                     [key, now] + vals + [json.dumps(raw, separators=(",", ":"))])
        CONN.execute("UPDATE stations SET last_seen=MAX(last_seen,?), last_direct=?, stationtype=COALESCE(?,stationtype),"
                     " reports=reports+1 WHERE mac=?", (now, now, st or None, key))
        CONN.commit()
    return "OK"


def stations_now(public=False):
    out = []
    now = int(time.time())
    with LOCK:
        sts = CONN.execute("SELECT mac, stationtype, first_seen, last_seen, reports, label, last_direct FROM stations"
                           " ORDER BY first_seen").fetchall()
        sync = {m: (t, b, c) for m, t, b, c in CONN.execute("SELECT mac, top, bottom, complete FROM awn_sync")}
        for mac, st, first, last, reports, label, last_direct in sts:
            r = CONN.execute("SELECT ts, raw, source FROM readings WHERE station=? ORDER BY ts DESC LIMIT 1",
                             (mac,)).fetchone()
            # pressure 3 hours ago, for the trend
            p3 = CONN.execute("SELECT baromrelin FROM readings WHERE station=? AND ts BETWEEN ? AND ?"
                              " AND baromrelin IS NOT NULL ORDER BY ts DESC LIMIT 1",
                              (mac, (r[0] if r else now) - 3 * 3600 - 900, (r[0] if r else now) - 3 * 3600 + 900)
                              ).fetchone()
            day0 = int(time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1)))
            hl = CONN.execute("SELECT MAX(tempf), MIN(tempf), MAX(windgustmph) FROM readings"
                              " WHERE station=? AND ts>=?", (mac, day0)).fetchone()
            latest = {}
            if r:
                latest = {k: (num(v) if num(v) is not None else v) for k, v in json.loads(r[1]).items()}
            sy = sync.get(mac)
            if public:                        # through nginx: the pages get an id and never the key
                latest = {k: v for k, v in latest.items() if k.lower() not in ("mac", "passkey", "id", "password")}
            out.append({"mac": public_id(mac) if public else mac, "name": name_of(mac, st, label), "model": model_of(st), "stationtype": st,
                        "first_seen": first, "last_seen": last, "reports": reports,
                        "ts": r[0] if r else None, "latest": latest,
                        "source": (r[2] or "console") if r else None, "last_direct": last_direct,
                        "history_from": sy[1] if sy else None, "history_complete": bool(sy and sy[2]),
                        "baro_3h_ago": p3[0] if p3 else None,
                        "today": {"high": hl[0], "low": hl[1], "gust": hl[2]}})
    res = {"now": now, "tz": time.strftime("%Z"), "stations": out, "online": dict(AWN_STATE)}
    if not public:            # on the Pi itself: which keys were refused, so a mistyped MAC can be spotted
        with LOCK:
            res["turned_away"] = [{"key": k, "times": v[0], "last": v[1]} for k, v in sorted(TURNED_AWAY.items(), key=lambda kv: -kv[1][1])]
        res["named"] = sorted(names())
    return res


def rows(station, since):
    with LOCK:
        return CONN.execute("SELECT ts, %s FROM readings WHERE station=? AND ts>=? ORDER BY ts" % ",".join(COLS),
                            (station, since)).fetchall()


def rain_steps(rs, idx):
    """Rain that fell between consecutive readings, from the console's daily total (resets at midnight)."""
    prev = None
    for r in rs:
        d = r[idx]
        if d is None:
            yield 0.0
            continue
        if prev is None:
            step = 0.0
        elif d >= prev:
            step = d - prev
        else:
            step = d          # midnight reset
        prev = d
        yield step if step < 5 else 0.0   # ignore nonsense jumps


def history(station, hours):
    hours = max(1, min(hours, 24 * 400))
    now = int(time.time())
    since = now - hours * 3600
    rs = rows(station, since)
    bucket = max(60, (hours * 3600) // 300)
    ci = {k: i + 1 for i, k in enumerate(COLS)}
    steps = list(rain_steps(rs, ci["dailyrainin"]))
    out = {}
    for r, rain in zip(rs, steps):
        b = (r[0] - since) // bucket
        o = out.get(b)
        if o is None:
            o = out[b] = {"n": {}, "s": {}, "min": None, "max": None, "gust": None, "rain": 0.0,
                          "wx": 0.0, "wy": 0.0}
        for k in ("tempf", "humidity", "baromrelin", "windspeedmph", "solarradiation", "uv", "tempinf",
                  "humidityin"):
            v = r[ci[k]]
            if v is not None:
                o["s"][k] = o["s"].get(k, 0.0) + v
                o["n"][k] = o["n"].get(k, 0) + 1
        t = r[ci["tempf"]]
        if t is not None:
            o["min"] = t if o["min"] is None else min(o["min"], t)
            o["max"] = t if o["max"] is None else max(o["max"], t)
        g = r[ci["windgustmph"]]
        if g is not None:
            o["gust"] = g if o["gust"] is None else max(o["gust"], g)
        wd, ws = r[ci["winddir"]], r[ci["windspeedmph"]]
        if wd is not None:
            w = (ws or 0) + 0.1
            o["wx"] += w * math.sin(math.radians(wd))
            o["wy"] += w * math.cos(math.radians(wd))
        o["rain"] += rain
    pts = []
    for b in sorted(out):
        o = out[b]
        p = {"t": since + b * bucket + bucket // 2}
        for k, s in o["s"].items():
            p[k] = round(s / o["n"][k], 3)
        p["tmin"], p["tmax"], p["gust"], p["rain"] = o["min"], o["max"], o["gust"], round(o["rain"], 3)
        if o["wx"] or o["wy"]:
            p["winddir"] = round(math.degrees(math.atan2(o["wx"], o["wy"])) % 360)
        pts.append(p)
    return {"station": station, "hours": hours, "bucket": bucket, "since": since, "now": now, "points": pts}


def days(station, n):
    n = max(1, min(n, 800))
    now = time.localtime()
    start = int(time.mktime((now.tm_year, now.tm_mon, now.tm_mday - (n - 1), 0, 0, 0, 0, 0, -1)))
    rs = rows(station, start)
    ci = {k: i + 1 for i, k in enumerate(COLS)}
    steps = list(rain_steps(rs, ci["dailyrainin"]))
    out = {}
    for r, rain in zip(rs, steps):
        d = time.strftime("%Y-%m-%d", time.localtime(r[0]))
        o = out.setdefault(d, {"date": d, "high": None, "low": None, "rain": 0.0, "gust": None, "n": 0})
        t, g = r[ci["tempf"]], r[ci["windgustmph"]]
        if t is not None:
            o["high"] = t if o["high"] is None else max(o["high"], t)
            o["low"] = t if o["low"] is None else min(o["low"], t)
        if g is not None:
            o["gust"] = g if o["gust"] is None else max(o["gust"], g)
        o["rain"] += rain
        o["n"] += 1
    res = sorted(out.values(), key=lambda o: o["date"], reverse=True)
    for o in res:
        o["rain"] = round(o["rain"], 2)
    return {"station": station, "days": res}


def csv_text(station, n):
    n = max(1, min(n, 800))
    rs = rows(station, int(time.time()) - n * 86400)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["local_time", "unix_time"] + COLS)
    for r in rs:
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r[0])), r[0]] +
                   ["" if v is None else v for v in r[1:]])
    return buf.getvalue()


# ---------------- online source: ambientweather.net ----------------
AWN_STATE = {"configured": False, "last_ok": None, "last_error": None, "error": None, "stations": 0}


def awn_keys():
    """Read AMBIENT_APP_KEY / AMBIENT_API_KEY (and optional AMBIENT_BACKFILL_DAYS) from the keys file each round,
    so new keys work without a restart. The keys are never logged or sent anywhere but ambientweather.net."""
    d = {}
    try:
        with open(KEYS, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        return None
    if d.get("AMBIENT_APP_KEY") and d.get("AMBIENT_API_KEY"):
        return d
    return None


class AwnError(Exception):
    pass


_last_call = [0.0]


def awn_get(path, keys, **params):
    """One API call, at most one per 1.1 s (the API allows one per second per key)."""
    wait = _last_call[0] + 1.1 - time.time()
    if wait > 0:
        time.sleep(wait)
    q = dict(params, applicationKey=keys["AMBIENT_APP_KEY"], apiKey=keys["AMBIENT_API_KEY"])
    url = AWN_BASE + path + "?" + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Alexandria-weather/1"})
    _last_call[0] = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            time.sleep(5)
        # never put the URL in the message: it holds the keys
        raise AwnError("ambientweather.net answered %d%s" % (e.code, " (check the keys)" if e.code in (401, 403) else ""))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise AwnError("can't reach ambientweather.net (no internet?)")


def awn_ts(rec):
    v = rec.get("dateutc")
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return int(v / 1000) if v > 1e11 else int(v)


def awn_insert(mac, recs, tol):
    """Insert readings from the API, skipping any within `tol` seconds of one already stored. Returns (added, oldest, newest)."""
    added, oldest, newest = 0, None, None
    now = int(time.time())
    with LOCK:
        for rec in recs:
            ts = awn_ts(rec)
            if not ts or ts > now + 300:
                continue
            oldest = ts if oldest is None else min(oldest, ts)
            newest = ts if newest is None else max(newest, ts)
            if CONN.execute("SELECT 1 FROM readings WHERE station=? AND ts BETWEEN ? AND ? LIMIT 1",
                            (mac, ts - tol, ts + tol)).fetchone():
                continue
            vals = [num(rec.get(k)) for k in COLS]
            if all(v is None for v in vals):
                continue
            raw = {k: str(v)[:40] for k, v in list(rec.items())[:120] if not isinstance(v, (dict, list))}
            CONN.execute("INSERT INTO readings (station, ts, %s, raw, source) VALUES (?,?,%s,?,'awn')"
                         % (",".join(COLS), ",".join("?" * len(COLS))),
                         [mac, ts] + vals + [json.dumps(raw, separators=(",", ":"))])
            added += 1
        if newest:
            CONN.execute("UPDATE stations SET last_seen=MAX(last_seen,?) WHERE mac=?", (newest, mac))
        CONN.commit()
    return added, oldest, newest


def awn_station(dev):
    """Make sure a station from the API has a row; keep its ambientweather.net name as the label."""
    mac = "".join(ch for ch in str(dev.get("macAddress", "")).upper() if ch.isalnum() or ch in ":-_")[:40]
    if not mac:
        return None
    info = dev.get("info") or {}
    label = str(info.get("name") or "").strip()[:40] or None
    now = int(time.time())
    with LOCK:
        row = CONN.execute("SELECT mac FROM stations WHERE mac=?", (mac,)).fetchone()
        if row is None:
            if CONN.execute("SELECT COUNT(*) FROM stations").fetchone()[0] >= MAX_STATIONS:
                return None
            CONN.execute("INSERT INTO stations (mac, stationtype, first_seen, last_seen, reports, label)"
                         " VALUES (?,?,?,?,0,?)", (mac, "", now, 0, label))
        else:
            CONN.execute("UPDATE stations SET label=? WHERE mac=?", (label, mac))
        CONN.commit()
    return mac


def awn_round(keys):
    devs = awn_get("/devices", keys)
    if not isinstance(devs, list):
        raise AwnError("unexpected answer from ambientweather.net")
    now = int(time.time())
    days = max(1, min(int(float(keys.get("AMBIENT_BACKFILL_DAYS", "365") or 365)), 3650))
    floor = now - days * 86400
    AWN_STATE["stations"] = len(devs)
    for dev in devs:
        mac = awn_station(dev)
        if not mac:
            continue
        # 1. the latest reading, unless the console is already sending here directly
        with LOCK:
            ld = CONN.execute("SELECT last_direct FROM stations WHERE mac=?", (mac,)).fetchone()[0] or 0
            sync = CONN.execute("SELECT top, bottom, complete, pages, gap_hi, gap_cur FROM awn_sync WHERE mac=?",
                                (mac,)).fetchone()
        if dev.get("lastData") and now - ld > DIRECT_FRESH:
            awn_insert(mac, [dev["lastData"]], 45)
        top, bottom, complete, pages, gap_hi, gap_cur = sync if sync else (None, None, 0, 0, None, None)
        # 2. catch up: everything since the last confirmed history (a gap while the Pi was off or offline).
        #    A long gap is worked through over several rounds: gap_cur is where to carry on, gap_hi the newest
        #    reading seen, which becomes `top` once the gap is closed.
        if gap_cur or top is None or now - top > 900:
            end, n, done = gap_cur, 0, False
            while n < AWN_PAGES:
                recs = awn_get("/devices/" + urllib.parse.quote(mac), keys, limit=288,
                               **({"endDate": end * 1000} if end else {}))
                n += 1
                if not isinstance(recs, list) or not recs:
                    done = True
                    break
                _, lo, hi = awn_insert(mac, recs, 150)
                if lo is None:
                    done = True
                    break
                gap_hi = hi if gap_hi is None else max(gap_hi, hi)
                if bottom is None or lo < bottom:
                    bottom = lo
                if top is None or lo <= top:
                    done = True               # first run: one page; older history is step 3's job
                    break
                end = lo - 1
            if done:
                top = max(t for t in (top, gap_hi) if t is not None) if (top or gap_hi) else None
                gap_hi = gap_cur = None
            else:
                gap_cur = end
            pages += n
        # 3. older history, a few pages per round, back to the backfill limit
        n = 0
        while not complete and bottom is not None and bottom > floor and n < AWN_PAGES:
            recs = awn_get("/devices/" + urllib.parse.quote(mac), keys, limit=288, endDate=(bottom - 1) * 1000)
            n += 1
            if not isinstance(recs, list) or not recs:
                complete = 1
                break
            _, lo, _ = awn_insert(mac, recs, 150)
            if lo is None or lo >= bottom:
                complete = 1
                break
            bottom = lo
        if bottom is not None and bottom <= floor:
            complete = 1
        pages += n
        with LOCK:
            CONN.execute("INSERT OR REPLACE INTO awn_sync (mac, top, bottom, complete, pages, gap_hi, gap_cur)"
                         " VALUES (?,?,?,?,?,?,?)", (mac, top, bottom, complete, pages, gap_hi, gap_cur))
            CONN.commit()


def awn_loop():
    was = None
    while True:
        keys = awn_keys()
        AWN_STATE["configured"] = bool(keys)
        delay = AWN_POLL
        if keys:
            try:
                awn_round(keys)
                AWN_STATE.update(last_ok=int(time.time()), error=None)
                if was != "ok":
                    print("weather: ambientweather.net reachable, %d station(s)" % AWN_STATE["stations"], flush=True)
                was = "ok"
            except AwnError as e:
                AWN_STATE.update(last_error=int(time.time()), error=str(e))
                if was != "err":
                    print("weather: online source paused: %s (will keep trying)" % e, flush=True)
                was = "err"
                delay = max(AWN_POLL, 300)       # offline: try every 5 minutes
            except Exception as e:                # never let the thread die
                AWN_STATE.update(last_error=int(time.time()), error="internal error: %s" % e)
                print("weather: online source error: %r" % e, flush=True)
                delay = max(AWN_POLL, 300)
        time.sleep(delay)


class H(BaseHTTPRequestHandler):
    server_version = "AlexandriaWeather/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, separators=(",", ":"))
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def report(self, body=""):
        key, params = parse_report(self.path, body)
        res = store(key, params)
        if res is None:
            self.send(400, "no station key or readings\n", "text/plain")
        else:
            self.send(200, res + "\n", "text/plain")

    def do_POST(self):
        n = min(int(self.headers.get("Content-Length") or 0), 65536)
        body = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        if self.path.startswith("/api/weather/report"):
            return self.report(body)
        self.send(404, {"error": "not found"})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        p = self.path
        try:
            if p.startswith("/api/weather/report"):
                return self.report()
            u = urlsplit(p)
            q = {k: v[-1] for k, v in parse_qs(u.query).items()}
            public = self.headers.get("X-Alx-Public") == "1"      # set by nginx on everything from a browser
            given = q.get("station", "").upper()
            st = station_key(given)
            if u.path == "/api/weather/now":
                return self.send(200, stations_now(public))
            if u.path == "/api/weather/history":
                return self.send(200, dict(history(st, int(q.get("hours", "24"))), station=given if public else st))
            if u.path == "/api/weather/days":
                return self.send(200, dict(days(st, int(q.get("days", "30"))), station=given if public else st))
            if u.path == "/api/weather/csv":
                n = int(q.get("days", "7"))
                fn = "weather-%s-%s.csv" % ((given if public else st).replace(":", "")[-6:] or "station", time.strftime("%Y%m%d"))
                return self.send(200, csv_text(st, n), "text/csv; charset=utf-8",
                                 {"Content-Disposition": 'attachment; filename="%s"' % fn})
            if u.path in ("/weather", "/weather/"):
                if u.path == "/weather":
                    return self.send(301, "", "text/plain", {"Location": "/weather/"})
                return self.file("index.html")
            if u.path.startswith("/weather/") and u.path[9:] in WEB_FILES:
                return self.file(u.path[9:])
            self.send(404, {"error": "not found"})
        except ValueError:
            self.send(400, {"error": "bad number"})

    def file(self, name):
        with open(os.path.join(WEB, name), "rb") as f:
            self.send(200, f.read(), WEB_FILES[name])


def main():
    global CONN
    CONN = db()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    threading.Thread(target=awn_loop, name="awn", daemon=True).start()
    n = CONN.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    print("weather: listening on 127.0.0.1:%d, %d readings in %s" % (PORT, n, DB), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
