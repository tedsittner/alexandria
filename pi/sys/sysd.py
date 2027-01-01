#!/usr/bin/env python3
"""Alexandria system monitor and controls (alx-sys.service on the Pi, user 'alxsys', 127.0.0.1:8097).

nginx sends /api/sys/ here (snippets/alx-sys.conf). The Systems section on Home and the System page read it.
  GET  /api/sys/now              the latest readings for the Pi and the Jetson, plus warnings
  GET  /api/sys/history?hours=N  per-minute history (kept 30 days) for the graphs
  GET  /api/sys/events           recent starts, restarts asked for, the Jetson dropping off and coming back
  POST /api/sys/act              {"target": "pi"|"jetson", "action": "reboot"|"poweroff"|"restart", "unit", "pin"}
                                 or {"target": "pi", "action": "clock", "time": seconds, "pin"} to set the clock
Actions need the control PIN and the https address (the library WiFi is open, so a PIN must never cross it in
plain text). 5 wrong PINs lock the controls for 5 minutes, doubling up to an hour. Wrong PINs are counted per
device, the way Mail does it: a device that has entered the right PIN once gets a cookie and from then on its
own count; every device without one shares a single count. So a stranger on the WiFi who guesses can lock out
other strangers, but not the household's tablets (audit 13 Nov 2026, S4).

Setting the clock is the one action that can go without a PIN and over plain http, and only after the Pi has lost the
date (its clock battery ran flat and there is no internet). Then the https certificate may be out of date, so https
can't be required, and a PIN must not cross http. See clock_state().

The Jetson is read through its agent (sysagent.py, 10.43.0.2:8098, reachable from the Pi only). Actions on it are
signed with a secret both machines hold (/etc/alexandria/sys-secret), with a one-time number from the agent.

Command line (as alxsys):  python3 sysd.py setpin      set or change the control PIN
                           python3 sysd.py pinstatus   whether a PIN is set and whether it's locked
Python standard library only.
"""
import calendar, contextlib, getpass, glob, hashlib, hmac, json, os, re, secrets, sqlite3, subprocess, sys, threading, time
import urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("SYS_PORT", "8097"))
DATA = os.environ.get("SYS_DATA", "/srv/library/_system/sys")
LIBRARY = os.environ.get("SYS_LIBRARY", "/srv/library")
JETSON = os.environ.get("SYS_JETSON", "http://10.43.0.2:8098")
SECRET_FILE = os.environ.get("SYS_SECRET", "/etc/alexandria/sys-secret")
DRYRUN = os.environ.get("SYS_DRYRUN") == "1"
ALLOW_HTTP = os.environ.get("SYS_ALLOW_HTTP") == "1"      # tests only
SYS = os.environ.get("SYS_ROOT", "")                      # prefix for /sys and /proc reads in tests
STEP = 5                                                  # seconds between readings
KEEP_DAYS = 30
OLDEST = calendar.timegm((2026, 12, 1, 0, 0, 0))          # no true date is before this; set-clock.py has the same limits
NEWEST = calendar.timegm((2047, 1, 1, 0, 0, 0))

# Services shown on the System page, and the ones the page may restart (same list as /etc/sudoers.d/alx-sys).
PI_UNITS = ["nginx.service", "kiwix.service", "pdfsearch.service", "ask.service", "llama.service", "weather.service",
            "post.service", "games.service", "alx-live.timer", "alx-forecast.timer", "NetworkManager.service"]
RESTARTABLE = {"nginx": "Web server (every page)", "kiwix": "Kiwix books", "pdfsearch": "Search inside the books",
               "ask": "Ask Alex", "llama": "The Pi's own model (Ask Alex's fallback)", "weather": "Weather stations",
               "post": "Mail and Calendar", "games": "Games"}
JETSON_ACTIONS = {"reboot", "poweroff", "restart-llama"}


def rd(path, default=None):
    try:
        with open(path if path.startswith("/proc/") else SYS + path) as f:
            return f.read().strip()
    except OSError:
        return default


def num(s, default=None):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def run(cmd, timeout=5, fail=""):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else fail
    except (OSError, subprocess.SubprocessError):
        return fail


# ------------------------------------------------------------------ Pi readings
class Cpu:
    def __init__(self):
        self.prev, self.pct, self.cores = None, None, []

    def sample(self):
        cur = {}
        for line in (rd("/proc/stat", "") or "").splitlines():
            if line.startswith("cpu"):
                p = line.split()
                v = [int(x) for x in p[1:9]]
                cur[p[0]] = (sum(v), v[3] + v[4])
        if self.prev:
            def pct(k):
                if k not in self.prev:
                    return None
                dt, di = cur[k][0] - self.prev[k][0], cur[k][1] - self.prev[k][1]
                return round(100.0 * (dt - di) / dt, 1) if dt > 0 else 0.0
            self.pct = pct("cpu")
            self.cores = [pct(k) for k in sorted((k for k in cur if k != "cpu"), key=lambda k: int(k[3:]))]
        self.prev = cur


def meminfo():
    m = {}
    for line in (rd("/proc/meminfo", "") or "").splitlines():
        k, _, v = line.partition(":")
        m[k] = int(v.split()[0]) * 1024 if v.split() else 0
    tot, av = m.get("MemTotal"), m.get("MemAvailable")
    st, sf = m.get("SwapTotal", 0), m.get("SwapFree", 0)
    return {"mem_total": tot, "mem_avail": av, "mem_pct": round(100.0 * (tot - av) / tot, 1) if tot else None,
            "swap_total": st, "swap_used": st - sf}


THROTTLE_BITS = [(0, "Under-voltage now"), (1, "Speed capped now"), (2, "Throttled now"), (3, "Temperature limit now"),
                 (16, "Under-voltage since start"), (17, "Speed capped since start"), (18, "Throttled since start"),
                 (19, "Temperature limit since start")]


def throttled():
    out = run(["vcgencmd", "get_throttled"])
    m = re.search(r"=\s*(0x[0-9a-fA-F]+)", out)
    if not m:
        return None
    v = int(m.group(1), 16)
    return {"raw": m.group(1), "flags": [t for b, t in THROTTLE_BITS if v & (1 << b)]}


# A dip while the Pi powers on, and none since, is a note rather than a warning. In the field case the power bank
# gives 5 V for a moment before the trigger cable gets 15 V from it, and the Pi's 5 V converter can't make a full
# 5 V from that, so power-ons can set the Pi's "since start" flags with nothing wrong (case notes, 9 Dec 2026).
# Flags already set at this monitor's first reading after a boot count as power-on; a flag that turns up later,
# or any "now" flag, counts as while running and is a warning as before. Kept per boot in the kv table, so a
# restart of this monitor doesn't forget. Limit: once power-on has set a flag, a dip shorter than the 5 s between
# readings can go unseen; the supply reading and its low-supply warning still catch a lasting sag.
_th_boot = {}


def power_on_split(th, boot_id):
    """Add 'power_on' and 'later' to a throttled() reading: which "since start" flags date from power-on."""
    if not th or not boot_id:
        return th
    v = int(th["raw"], 16)
    sticky = [t for b, t in THROTTLE_BITS if b >= 16 and v & (1 << b)]
    now = {t for b, t in THROTTLE_BITS if b >= 16 and v & (1 << (b - 16))}     # a "now" flag marks its "since start" twin
    s = _th_boot
    try:
        if s.get("boot") != boot_id:
            saved = kv_get("throttle_boot") or {}
            s.clear()
            s.update(saved if saved.get("boot") == boot_id else {"boot": boot_id, "first": sticky, "later": []})
            if saved.get("boot") != boot_id:
                kv_set("throttle_boot", s)
        later = set(s["later"]) | (set(sticky) - set(s["first"])) | now
        if later != set(s["later"]):
            s["later"] = [t for b, t in THROTTLE_BITS if t in later]
            kv_set("throttle_boot", s)
    except (OSError, sqlite3.Error, ValueError, KeyError) as e:   # never lose a reading over this
        print("power_on_split: %r" % e, file=sys.stderr, flush=True)
        return th
    th["later"] = [t for t in sticky if t in later]
    th["power_on"] = [t for t in sticky if t not in later]
    return th


_pmic = {"t": 0, "v": None}


def pmic():
    """Supply voltage and the PMIC's own rails (chips on the board; USB devices and the NVMe HAT not included)."""
    if time.time() - _pmic["t"] < 15:
        return _pmic["v"]
    _pmic["t"] = time.time()
    out = run(["vcgencmd", "pmic_read_adc"])
    a, v = {}, {}
    for m in re.finditer(r"^\s*(\S+?)_([AV])\s+\w+\(\d+\)=([\d.]+)", out, re.M):
        (a if m.group(2) == "A" else v)[m.group(1)] = float(m.group(3))
    if not a and not v:
        _pmic["v"] = None
        return None
    watts = sum(a[k] * v[k] for k in a if k in v)
    _pmic["v"] = {"supply_v": v.get("EXT5V"), "rtc_batt_v": v.get("BATT"), "chip_w": round(watts, 2) if a else None}
    return _pmic["v"]


def hwmon(name):
    for h in glob.glob(SYS + "/sys/class/hwmon/hwmon*"):
        if rd(h[len(SYS):] + "/name") == name:
            return h[len(SYS):]
    return None


def fan_rpm():
    for p in glob.glob(SYS + "/sys/devices/platform/cooling_fan/hwmon/hwmon*/fan1_input"):
        return num(rd(p[len(SYS):]))
    return None


def nvme_temp():
    h = hwmon("nvme")
    t = num(rd(h + "/temp1_input")) if h else None
    return round(t / 1000.0, 1) if t is not None else None


def disk(path):
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    tot, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    return {"total": tot, "free": free, "pct": round(100.0 * (tot - free) / tot, 1) if tot else None}


def wifi_clients():
    dev = None
    for block in run(["iw", "dev"]).split("Interface ")[1:]:
        if "type AP" in block:
            dev = block.split()[0]
    if dev:
        out = run(["iw", "dev", dev, "station", "dump"], fail=None)
        if out is not None:
            return {"dev": dev, "clients": out.count("Station ")}
    t, n = time.time(), 0
    for f in glob.glob("/var/lib/NetworkManager/dnsmasq-wlan*.leases"):
        for line in (rd(f, "") or "").splitlines():
            if line.split() and num(line.split()[0], 0) > t:
                n += 1
    return {"dev": None, "clients": n}


def link(dev):
    c = rd("/sys/class/net/%s/carrier" % dev)
    if c is None:
        return None
    ips = re.findall(r"inet (\d+\.\d+\.\d+\.\d+)/", run(["ip", "-4", "-o", "addr", "show", "dev", dev]))
    return {"up": c == "1", "speed": num(rd("/sys/class/net/%s/speed" % dev)), "ips": ips}


def units(names):
    out, cur = [], {}
    for line in run(["systemctl", "show", "-p", "Id,LoadState,ActiveState,SubState", "--"] + names).splitlines() + [""]:
        if not line.strip():
            if cur:
                out.append(cur)
            cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k] = v
    return [{"unit": u.get("Id", ""), "state": u.get("ActiveState", ""), "sub": u.get("SubState", "")}
            for u in out if u.get("LoadState") == "loaded"]


def os_name():
    for line in (rd("/etc/os-release", "") or "").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip('"')
    return None


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.cpu = Cpu()
        self.pi, self.jetson = {}, {"ok": False, "why": "not read yet"}
        self.units = []
        self.units_t = 0
        self.j_last_ok = 0
        self.j_boot = None
        self.j_down_logged = False
        self.minute = []


ST = State()


def read_pi():
    ST.cpu.sample()
    temp = num(rd("/sys/class/thermal/thermal_zone0/temp"))
    boot_id = rd("/proc/sys/kernel/random/boot_id")
    if time.time() - ST.units_t > 30:
        ST.units, ST.units_t = units(PI_UNITS + ["alx-sys.service"]), time.time()
    d = {"ok": True, "time": int(time.time()), "host": os.uname().nodename, "model": (rd("/proc/device-tree/model") or "").rstrip("\x00"),
         "cpu": ST.cpu.pct, "cores": ST.cpu.cores, "load": [round(x, 2) for x in os.getloadavg()],
         "temp": round(temp / 1000.0, 1) if temp is not None else None, "fan_rpm": fan_rpm(),
         "throttled": power_on_split(throttled(), boot_id), "pmic": pmic(), "nvme_temp": nvme_temp(),
         "disk_root": disk("/"), "disk_library": disk(LIBRARY), "wifi": wifi_clients(),
         "eth0": link("eth0"), "gpulink": link("eth1"), "units": ST.units,
         "uptime": int(num((rd("/proc/uptime") or "0").split(" ")[0], 0)), "boot_id": boot_id,
         "os": os_name(), "kernel": os.uname().release}
    d.update(meminfo())
    return d


def read_jetson():
    try:
        with urllib.request.urlopen(JETSON + "/now", timeout=2.5) as r:
            d = json.load(r)
        d["ok"] = True
        return d
    except Exception as e:
        return {"ok": False, "why": "no answer" if isinstance(e, (urllib.error.URLError, OSError)) else str(e)[:80]}


# ------------------------------------------------------------------ the clock
def clock_state():
    """How far the Pi's date can be trusted:
      net   set from the internet since start
      ok    kept by the battery clock
      lost  the battery clock started again from 1970 (or there is none), so the date is only the last one saved
      open  lost, then set from a device without a PIN; for a day it can be set again the same way, in case that
            device was wrong too
    "floor" is the date the Pi had when it lost track: the true one can't be earlier."""
    if os.path.exists(SYS + "/run/systemd/timesync/synchronized"):
        if kv_get("clock_open"):
            kv_set("clock_open", None)
        return {"state": "net"}
    o, boot = kv_get("clock_open"), rd("/proc/sys/kernel/random/boot_id")
    rtc = num(rd("/sys/class/rtc/rtc0/since_epoch"))
    gone = (rtc is None or rtc < OLDEST) and kv_get("clock_boot") != boot     # once set, a start stays set
    if gone:
        if not o or o.get("set"):
            o = {"floor": max(int(time.time()), OLDEST)}
            kv_set("clock_open", o)
        return {"state": "lost", "floor": o["floor"]}
    if o and o.get("set") and abs(time.time() - o["set"]) < 86400:
        return {"state": "open", "floor": o["floor"]}
    if o:
        kv_set("clock_open", None)
    return {"state": "ok"}


def set_clock(t):
    """Runs the root helper. Returns None, or what went wrong."""
    if DRYRUN:
        return None
    try:
        r = subprocess.run(["sudo", "-n", "/usr/local/sbin/alx-set-clock"], input="%d\n" % t, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return "The clock could not be set."
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr, flush=True)
    return None if r.returncode == 0 else "The clock could not be set (see: journalctl -u alx-sys)."


def clock_moved(by, state, t):
    """After a set: carry over what was measured by the old clock, and remember how it was set."""
    with PIN_LOCK:
        p = kv_get("pin")
        for d in (p or {}).get("devices", {}).values():
            if d.get("lock_until"):
                d["lock_until"] += by                     # a PIN lock lasts as long as it would have
        if p:
            kv_set("pin", p)
    _pmic["t"] = ST.units_t = 0
    kv_set("clock_boot", rd("/proc/sys/kernel/random/boot_id"))
    kv_set("clock_open", {"floor": state["floor"], "set": t} if state["state"] in ("lost", "open") else None)


def warnings(pi, j, clock=None):
    w = []
    if (clock or {}).get("state") == "lost":
        w.append(("bad", "The library lost track of the date while it was off. Set it on the System page, or the secure "
                         "address (https) may stop working."))
    t = pi.get("temp")
    if t is not None and t >= 80:
        w.append(("bad", "Pi is hot: %.0f °C (it slows itself down above 85)" % t))
    elif t is not None and t >= 72:
        w.append(("warn", "Pi is running warm: %.0f °C" % t))
    th = pi.get("throttled") or {}
    now_flags = [f for f in th.get("flags", []) if f.endswith("now")]
    later = th.get("later", [f for f in th.get("flags", []) if f.endswith("since start")])
    if now_flags:
        w.append(("bad", "Pi: " + ", ".join(now_flags).lower() + ". Check the power bank, its leads, the Pi's 5 V converter "
                         "and the cooling."))
    elif any("Under-voltage" in f for f in later):
        w.append(("warn", "Pi saw low voltage while running. Check the power bank, its leads and the Pi's 5 V converter."))
    elif any("Under-voltage" in f for f in th.get("power_on", [])):
        w.append(("info", "Pi saw low voltage for a moment at power-on and none since. That's normal in the case: "
                          "the power bank starts at 5 V before it switches to 15 V."))
    sv = (pi.get("pmic") or {}).get("supply_v")
    if sv is not None and sv < 4.85:
        w.append(("warn", "Pi supply is low: %.2f V (should be about 5.1)" % sv))
    lib = pi.get("disk_library") or {}
    if lib.get("pct") is not None and lib["pct"] > 75:
        w.append(("warn", "Library drive is %.0f%% full (keep a quarter free)" % lib["pct"]))
    if pi.get("mem_pct") is not None and pi["mem_pct"] > 92:
        w.append(("warn", "Pi memory is nearly full (%.0f%%)" % pi["mem_pct"]))
    failed = [u["unit"].rsplit(".", 1)[0] for u in pi.get("units", []) if u["state"] == "failed"]
    if failed:
        w.append(("bad", "Stopped with an error on the Pi: " + ", ".join(failed)))
    split = len(w)
    if j.get("ok"):
        jt = max((j.get("temps") or {}).values(), default=None)
        if jt is not None and jt >= 90:
            w.append(("bad", "Jetson is hot: %.0f °C" % jt))
        elif jt is not None and jt >= 80:
            w.append(("warn", "Jetson is running warm: %.0f °C" % jt))
        lh = (j.get("llama") or {}).get("health")
        if lh not in (None, "ready", "loading"):
            w.append(("warn", "Ask Alex's model on the Jetson isn't answering, so the Pi's slower model is answering instead"))
        if j.get("mem_avail") is not None and j["mem_avail"] < 300e6:
            w.append(("warn", "Jetson memory is nearly full"))
        jf = [u["unit"].rsplit(".", 1)[0] for u in j.get("units", []) if u["state"] == "failed"]
        if jf:
            w.append(("bad", "Stopped with an error on the Jetson: " + ", ".join(jf)))
    else:
        w.append(("info", "Jetson isn't answering, so Ask Alex uses the Pi's own model (slower). "
                          "Normal in field mode if the Jetson is off."))
    return [{"who": "pi" if i < split else "jetson", "level": a, "text": b} for i, (a, b) in enumerate(w)]


def j_watts(j):
    return j.get("watts") if j.get("ok") else None


def j_temp(j):
    return max((j.get("temps") or {}).values(), default=None) if j.get("ok") else None


# ------------------------------------------------------------------ storage: history, events, PIN
@contextlib.contextmanager
def db():
    """One connection for one piece of work: saved if it went well, and always closed."""
    c = sqlite3.connect(os.path.join(DATA, "sys.sqlite"), timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init_db():
    os.makedirs(DATA, exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS minutes(t INTEGER PRIMARY KEY, pc REAL, pt REAL, pm REAL, pw REAL,
            jc REAL, jg REAL, jt REAL, jm REAL, jw REAL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, t REAL, who TEXT, kind TEXT, text TEXT, src TEXT);
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
        """)


def kv_get(k, default=None):
    with db() as c:
        r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return json.loads(r["v"]) if r else default


def kv_set(k, v):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO kv(k, v) VALUES (?,?)", (k, json.dumps(v)))


def event(who, kind, text, src=""):
    with db() as c:
        c.execute("INSERT INTO events(t, who, kind, text, src) VALUES (?,?,?,?,?)", (time.time(), who, kind, text, src))


def avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def store_minute(samples):
    t = int(samples[-1][0] // 60 * 60)
    row = [t] + [avg([s[i] for s in samples]) for i in range(1, 10)]
    with db() as c:
        c.execute("INSERT OR REPLACE INTO minutes VALUES (?,?,?,?,?,?,?,?,?,?)", row)
        if t % 3600 == 0:
            c.execute("DELETE FROM minutes WHERE t < ?", (t - KEEP_DAYS * 86400,))
            c.execute("DELETE FROM events WHERE t < ?", (t - 365 * 86400,))


def hash_pin(pin, salt=None):
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return "scrypt$%s$%s" % (salt.hex(), h.hex())


def check_pin(pin, stored):
    try:
        _, salt, h = stored.split("$")
        return hmac.compare_digest(hash_pin(pin, bytes.fromhex(salt)), stored)
    except (ValueError, AttributeError):
        return False


PIN_LOCK = threading.Lock()
CLOCK_LOCK = threading.Lock()


COOKIE = "alx_ctl"
MAX_DEVICES = 24          # devices remembered for the controls; the one unused longest makes room for a new one


def tok_hash(t):
    return hashlib.sha256(t.encode()).hexdigest()


def verify_pin(pin, token=None):
    """Checks the control PIN for one device. Returns (None, token to hand the device or None) if right, else
    (the message, None). `token` is the device's cookie, if it sent one. 5 wrong in a row lock that device's
    count for 5 min, doubling to 1 h; devices without a known cookie share the count kept under "" ."""
    with PIN_LOCK:
        p = kv_get("pin")
        if not p:
            return "No control PIN is set yet. On the Pi: bash ~/sys/sys-setup.sh --set-pin", None
        t = time.time()
        devs = p.setdefault("devices", {})
        key = tok_hash(token) if token and tok_hash(token) in devs else ""
        if key == "" and "" not in devs:          # the strangers' count; starts from the lock an older version kept
            devs[""] = {"fails": p.get("fails", 0), "lock_until": p.get("lock_until", 0), "lock_n": p.get("lock_n", 0)}
        d = devs[key]
        if d.get("lock_until", 0) > t:
            return "Too many wrong PINs. Try again in %d min." % max(1, round((d["lock_until"] - t) / 60)), None
        if re.fullmatch(r"\d{4,12}", pin or "") and check_pin(pin, p["hash"]):
            d.update(fails=0, lock_until=0, lock_n=0, seen=t)
            new = None
            if key == "":                         # first right PIN on this device: remember it
                new = secrets.token_urlsafe(32)
                devs[tok_hash(new)] = {"fails": 0, "lock_until": 0, "lock_n": 0, "seen": t}
                known = sorted((k for k in devs if k), key=lambda k: devs[k].get("seen", 0))
                for k in known[:max(0, len(known) - MAX_DEVICES)]:
                    del devs[k]
            kv_set("pin", p)
            return None, new
        d["fails"] = d.get("fails", 0) + 1
        msg = "Wrong PIN."
        if d["fails"] >= 5:
            n = d.get("lock_n", 0)
            d["lock_until"], d["lock_n"], d["fails"] = t + min(3600, 300 * 2 ** n), n + 1, 0
            msg = "Wrong PIN. Controls locked for %d min." % (min(3600, 300 * 2 ** n) // 60)
        kv_set("pin", p)
        return msg, None


# ------------------------------------------------------------------ the loop
def loop():
    while True:
        t0 = time.time()
        try:
            pi = read_pi()
            j = read_jetson()
            with ST.lock:
                if j.get("ok"):
                    if ST.j_boot and j.get("boot_id") and j["boot_id"] != ST.j_boot:
                        event("jetson", "boot", "Jetson started")
                    if ST.j_down_logged:
                        event("jetson", "up", "Jetson answering again")
                    ST.j_boot, ST.j_last_ok, ST.j_down_logged = j.get("boot_id") or ST.j_boot, t0, False
                    if ST.j_boot:
                        kv_set("jetson_boot", ST.j_boot)
                elif ST.j_last_ok and t0 - ST.j_last_ok > 30 and not ST.j_down_logged:
                    event("jetson", "down", "Jetson stopped answering")
                    ST.j_down_logged = True
                j["last_ok"] = int(ST.j_last_ok) or None
                ST.pi, ST.jetson = pi, j
                ST.minute.append((t0, pi.get("cpu"), pi.get("temp"), pi.get("mem_pct"), (pi.get("pmic") or {}).get("chip_w"),
                                  j.get("cpu") if j.get("ok") else None, (j.get("gpu") or {}).get("pct") if j.get("ok") else None,
                                  j_temp(j), j.get("mem_pct") if j.get("ok") else None, j_watts(j)))
                if int(ST.minute[0][0] // 60) != int(t0 // 60) or len(ST.minute) >= 60 // STEP:
                    store_minute(ST.minute)
                    ST.minute = []
        except Exception as e:                       # never let one bad reading stop the monitor
            print("loop: %r" % e, file=sys.stderr, flush=True)
        time.sleep(max(0.5, STEP - (time.time() - t0)))


def secret():
    try:
        with open(SECRET_FILE, "rb") as f:
            s = f.read().strip()
        return s if len(s) >= 32 else None
    except OSError:
        return None


def jetson_act(action):
    key = secret()
    if not key:
        return "The Pi has no Jetson secret yet (run sys-install.sh again)."
    try:
        with urllib.request.urlopen(JETSON + "/challenge", timeout=3) as r:
            nonce = json.load(r)["nonce"]
        body = json.dumps({"nonce": nonce, "action": action}).encode()
        req = urllib.request.Request(JETSON + "/act", data=body, method="POST", headers={
            "Content-Type": "application/json", "X-Alx-Sig": hmac.new(key, body, hashlib.sha256).hexdigest()})
        with urllib.request.urlopen(req, timeout=5) as r:
            json.load(r)
        return None
    except urllib.error.HTTPError as e:
        try:
            return "The Jetson refused: " + json.load(e).get("error", str(e.code))
        except ValueError:
            return "The Jetson refused (%s)." % e.code
    except Exception:
        return "The Jetson isn't answering, so it can't be told to restart. If it's hung, unplug its power for 10 seconds."


def run_later(cmd):
    def go():
        time.sleep(2)
        if DRYRUN:
            print("DRYRUN would run: %s" % " ".join(cmd), flush=True)
        else:
            subprocess.run(cmd, timeout=120)
    threading.Thread(target=go, daemon=True).start()


class Fail(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send(self, obj, code=200, headers=()):
        b = json.dumps(obj, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def https(self):
        return ALLOW_HTTP or self.headers.get("X-Forwarded-Proto", "") == "https"

    def cookie_token(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and v:
                return v
        return None

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/api/sys/now":
            with ST.lock:
                pi, j = dict(ST.pi), dict(ST.jetson)
            clock = clock_state()
            return self.send({"time": int(time.time()), "pi": pi, "jetson": j, "warnings": warnings(pi, j, clock), "clock": clock,
                              "pin_set": bool(kv_get("pin")), "https": self.https(), "dryrun": DRYRUN,
                              "restartable": RESTARTABLE})
        if u.path == "/api/sys/history":
            hours = max(1, min(24 * KEEP_DAYS, int(num((q.get("hours") or ["24"])[0], 24))))
            with db() as c:
                rows = c.execute("SELECT * FROM minutes WHERE t >= ? ORDER BY t", (time.time() - hours * 3600,)).fetchall()
            step = max(1, len(rows) // 360)
            out = {k: [] for k in ("t", "pc", "pt", "pm", "pw", "jc", "jg", "jt", "jm", "jw")}
            for i in range(0, len(rows), step):
                chunk = rows[i:i + step]
                out["t"].append(chunk[-1]["t"])
                for k in list(out)[1:]:
                    out[k].append(avg([r[k] for r in chunk]))
            return self.send(out)
        if u.path == "/api/sys/events":
            with db() as c:
                rows = c.execute("SELECT t, who, kind, text FROM events ORDER BY t DESC LIMIT 40").fetchall()
            return self.send({"events": [dict(r) for r in rows]})
        self.send({"error": "not found"}, 404)

    def move_clock(self, t, state, src):
        if isinstance(t, bool) or not isinstance(t, (int, float)) or not OLDEST <= t <= NEWEST:
            raise Fail(400, "This device's date can't be right. Set the date on this device first.")
        before = time.time()
        err = set_clock(t)
        if err:
            raise Fail(502, err)
        clock_moved(t - before, state, t)
        event("pi", "act", "Clock set from a device (it said %s)" % time.strftime("%b %d %Y, %H:%M", time.localtime(before)), src)

    def clock(self, raw):
        """Sets the clock without a PIN if the Pi has lost the date. True if it did; False means the PIN is needed."""
        try:
            b = json.loads(raw)
        except ValueError:
            return False
        if not isinstance(b, dict) or b.get("target") != "pi" or b.get("action") != "clock":
            return False
        with CLOCK_LOCK:
            st = clock_state()
            if st["state"] == "net":
                raise Fail(409, "The library's clock is set from the internet. Check the date on this device.")
            if st["state"] == "ok":
                return False
            if isinstance(b.get("time"), (int, float)) and b["time"] < st["floor"] - 86400:
                raise Fail(400, "This device's date is earlier than the last one the library knew, so it can't be right. "
                                "Set the date on this device first.")
            self.move_clock(b.get("time"), st, self.headers.get("X-Real-IP", self.client_address[0]))
        self.send({"ok": True, "message": "The library's clock is set."})
        return True

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n > 0 else b""          # always drain the body (keep-alive)
        try:
            if urllib.parse.urlsplit(self.path).path != "/api/sys/act":
                raise Fail(404, "not found")
            if n <= 2048 and b'"clock"' in raw and self.clock(raw):
                return
            if not self.https():
                raise Fail(403, "Controls work only on the secure address: https://alexandria.lan/status/")
            if n > 2048:
                raise Fail(413, "too big")
            try:
                b = json.loads(raw or b"{}")
            except ValueError:
                raise Fail(400, "bad request")
            target, action, unit = b.get("target"), b.get("action"), (b.get("unit") or "").strip()
            if target == "pi" and action in ("reboot", "poweroff"):
                cmd, what = ["sudo", "-n", "/usr/bin/systemctl", action], {"reboot": "Restart", "poweroff": "Shut down"}[action] + " the Pi"
            elif target == "pi" and action == "restart" and unit in RESTARTABLE:
                cmd, what = ["sudo", "-n", "/usr/bin/systemctl", "restart", unit + ".service"], "Restart " + RESTARTABLE[unit]
            elif target == "pi" and action == "clock":
                cmd, what = "clock", "Set the clock"
            elif target == "jetson" and action in ("reboot", "poweroff", "restart-llama"):
                cmd, what = None, {"reboot": "Restart the Jetson", "poweroff": "Shut down the Jetson",
                                   "restart-llama": "Restart Ask Alex's model on the Jetson"}[action]
            else:
                raise Fail(400, "Unknown action.")
            bad, new_token = verify_pin(str(b.get("pin", "")), self.cookie_token())
            src = self.headers.get("X-Real-IP", self.client_address[0])
            if bad:
                if bad.startswith("Wrong"):
                    event(target, "pin", "Wrong PIN for: " + what, src)
                raise Fail(403 if not bad.startswith("Too many") else 429, bad)
            if cmd == "clock":
                self.move_clock(b.get("time"), {"state": "ok"}, src)
            elif cmd is None:
                err = jetson_act(action)
                if err:
                    event(target, "fail", what + ": " + err, src)
                    raise Fail(502, err)
            else:
                run_later(cmd)
            if cmd != "clock":
                event(target, "act", what, src)
            with ST.lock:
                bid = (ST.pi if target == "pi" else ST.jetson).get("boot_id")
            hs = []
            if new_token:                         # this device now has its own wrong-PIN count
                hs.append(("Set-Cookie", "%s=%s; Path=/api/sys/; Max-Age=315360000; HttpOnly; SameSite=Strict%s"
                           % (COOKIE, new_token, "" if ALLOW_HTTP else "; Secure")))
            self.send({"ok": True, "message": "The library's clock is set." if cmd == "clock" else what + ": on its way.", "boot_id": bid}, headers=hs)
        except Fail as f:
            self.send({"error": f.msg}, f.code)


def cli(args):
    init_db()
    if args[0] == "setpin":
        while True:
            a = getpass.getpass("New control PIN (6-12 digits): ")
            if not re.fullmatch(r"[0-9]{6,12}", a):
                print("  Digits only, 6 to 12 of them.")
                continue
            if getpass.getpass("Same PIN again: ") != a:
                print("  They didn't match.")
                continue
            break
        kv_set("pin", {"hash": hash_pin(a), "set": time.time(), "devices": {}})     # a new PIN forgets every device
        event("pi", "pin", "Control PIN set")
        print("  Control PIN set.")
    elif args[0] == "pinstatus":
        p = kv_get("pin")
        if not p:
            print("  no control PIN set")
        else:
            devs = p.get("devices", {})
            lk = (devs.get("") or p).get("lock_until", 0) - time.time()
            mine = sum(1 for k, d in devs.items() if k and d.get("lock_until", 0) > time.time())
            print("  control PIN set, %d device(s) remembered%s%s" % (
                sum(1 for k in devs if k),
                ", new devices locked for %d more min" % (lk // 60 + 1) if lk > 0 else "",
                ", %d remembered device(s) locked" % mine if mine else ""))
    elif args[0] == "unlock":
        p = kv_get("pin")
        if p:
            p.update(fails=0, lock_until=0, lock_n=0)
            for d in p.get("devices", {}).values():
                d.update(fails=0, lock_until=0, lock_n=0)
            kv_set("pin", p)
        print("  controls unlocked")
    else:
        print(__doc__)


def main():
    if len(sys.argv) > 1:
        return cli(sys.argv[1:])
    init_db()
    bid = rd("/proc/sys/kernel/random/boot_id")
    if bid and kv_get("pi_boot") != bid:
        event("pi", "boot", "Pi started")
        kv_set("pi_boot", bid)
    ST.j_boot = kv_get("jetson_boot")
    ST.cpu.sample()
    threading.Thread(target=loop, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    print("alx-sys on 127.0.0.1:%d, Jetson at %s%s" % (PORT, JETSON, " (dry run)" if DRYRUN else ""), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
