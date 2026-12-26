#!/usr/bin/env python3
"""Alexandria system agent for the Jetson (the Ask Alex computer). Runs ON THE JETSON as user 'alxsys'.

  GET  /now        readings: CPU, GPU, memory, temperatures, fan, power (INA3221), power mode, model server, disk
  GET  /challenge  a one-time number for an action (expires in 30 s)
  POST /act        {"nonce", "action", ...} signed with the secret the Pi holds (header X-Alx-Sig: hex HMAC-SHA256
                   of the body). Actions: reboot, poweroff, restart-llama. The PIN is checked on the Pi; this only
                   accepts requests the Pi signed, so a tablet on the house network can't talk to it directly.

Port 8098 is opened to the Pi (10.43.0.1) only, by the nftables table alx_sys (sys-jetson-setup.sh).
Python standard library only. Privileged steps go through sudo rules in /etc/sudoers.d/alx-sys.
"""
import glob, hashlib, hmac, json, os, re, secrets, subprocess, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("SYS_PORT", "8098"))
HOST = os.environ.get("SYS_HOST", "0.0.0.0")
SECRET_FILE = os.environ.get("SYS_SECRET", "/etc/alexandria/sys-secret")
LLM_ENV = os.environ.get("SYS_LLM_ENV", "/etc/alexandria/llm.env")
LLM_PORT = os.environ.get("SYS_LLM_PORT", "8093")
DRYRUN = os.environ.get("SYS_DRYRUN") == "1"
SYS = os.environ.get("SYS_ROOT", "")          # prefix for /sys and /proc reads in tests
UNITS = ["llama.service", "alx-gpu-fw.service", "alx-sys-fw.service", "alx-sysagent.service"]
ACTIONS = {
    "reboot": ["sudo", "-n", "/usr/bin/systemctl", "reboot"],
    "poweroff": ["sudo", "-n", "/usr/bin/systemctl", "poweroff"],
    "restart-llama": ["sudo", "-n", "/usr/bin/systemctl", "restart", "llama.service"],
}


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


# ------------------------------------------------------------------ CPU sampling (background)
class Cpu:
    def __init__(self):
        self.prev = None
        self.pct = None
        self.cores = []
        self.lock = threading.Lock()

    @staticmethod
    def read():
        out = {}
        for line in (rd("/proc/stat", "") or "").splitlines():
            if line.startswith("cpu"):
                p = line.split()
                v = [int(x) for x in p[1:9]]
                idle = v[3] + v[4]
                out[p[0]] = (sum(v), idle)
        return out

    def sample(self):
        cur = self.read()
        if self.prev:
            def pct(k):
                if k not in cur or k not in self.prev:
                    return None
                dt, di = cur[k][0] - self.prev[k][0], cur[k][1] - self.prev[k][1]
                return round(100.0 * (dt - di) / dt, 1) if dt > 0 else 0.0
            with self.lock:
                self.pct = pct("cpu")
                self.cores = [pct(k) for k in sorted((k for k in cur if k != "cpu"), key=lambda k: int(k[3:]))]
        self.prev = cur


CPU = Cpu()


def sampler():
    while True:
        CPU.sample()
        time.sleep(2.5)


# ------------------------------------------------------------------ readings
def meminfo():
    m = {}
    for line in (rd("/proc/meminfo", "") or "").splitlines():
        k, _, v = line.partition(":")
        m[k] = int(v.split()[0]) * 1024 if v.split() else 0
    tot, av = m.get("MemTotal"), m.get("MemAvailable")
    st, sf = m.get("SwapTotal", 0), m.get("SwapFree", 0)
    return {"mem_total": tot, "mem_avail": av, "mem_pct": round(100.0 * (tot - av) / tot, 1) if tot else None,
            "swap_total": st, "swap_used": st - sf}


def temps():
    out = {}
    for z in sorted(glob.glob(SYS + "/sys/class/thermal/thermal_zone*")):
        t = num(rd(z[len(SYS):] + "/temp"))
        name = (rd(z[len(SYS):] + "/type") or os.path.basename(z)).replace("-thermal", "").lower()
        if t is None or t <= -40000 or t > 150000:        # unused zones read -256 C or similar
            continue
        out[name] = round(t / 1000.0, 1)
    return out


def hwmons():
    for h in glob.glob(SYS + "/sys/class/hwmon/hwmon*"):
        yield (rd(h[len(SYS):] + "/name") or ""), h[len(SYS):]


def power():
    """INA3221 rails (Orin Nano: VDD_IN = the whole module, VDD_CPU_GPU_CV, VDD_SOC), in watts."""
    rails = {}
    paths = [p for n, p in hwmons() if n == "ina3221"]
    paths += [p[len(SYS):] for p in glob.glob(SYS + "/sys/bus/i2c/drivers/ina3221/*/hwmon/hwmon*")]
    for h in dict.fromkeys(paths):
        for lab in glob.glob(SYS + h + "/in*_label"):
            n = re.search(r"in(\d+)_label$", lab).group(1)
            label = rd(lab[len(SYS):])
            mv, ma = num(rd(h + "/in%s_input" % n)), num(rd(h + "/curr%s_input" % n))
            if label and mv is not None and ma is not None and not label.lower().startswith("sum"):
                rails[label] = round(mv * ma / 1e6, 2)
    return rails


def fan():
    for n, h in hwmons():
        if "pwm" in n and "fan" in n or n == "pwmfan":
            p = num(rd(h + "/pwm1"))
            if p is not None:
                return {"pct": round(100.0 * p / 255), "rpm": num(rd(h + "/rpm"))}
    for n, h in hwmons():
        if "tach" in n:
            return {"pct": None, "rpm": num(rd(h + "/rpm") or rd(h + "/fan1_input"))}
    return None


def gpu_sysfs():
    for p in ["/sys/devices/platform/bus@0/17000000.gpu/load", "/sys/devices/platform/17000000.gpu/load",
              "/sys/devices/platform/17000000.ga10b/load", "/sys/devices/gpu.0/load"] + \
             [g[len(SYS):] for pat in ("/sys/devices/platform/*gpu*/load", "/sys/devices/platform/*/*gpu*/load",
                                       "/sys/devices/platform/*/*/*gpu*/load") for g in glob.glob(SYS + pat)]:
        v = num(rd(p))
        if v is not None:
            f = None
            for d in glob.glob(SYS + "/sys/class/devfreq/*"):
                if "gpu" in d or "17000000" in d:
                    f = num(rd(d[len(SYS):] + "/cur_freq"))
                    break
            return {"pct": round(v / 10.0, 1), "mhz": round(f / 1e6) if f else None, "src": "sysfs"}
    return None


_tegra = {"t": 0, "v": None}


def tegrastats():
    """One line of tegrastats, cached 5 s: the fallback when the GPU load file isn't where we expect."""
    if time.time() - _tegra["t"] < 5:
        return _tegra["v"]
    _tegra["t"] = time.time()
    line = ""
    try:
        p = subprocess.Popen(["tegrastats", "--interval", "500"], stdout=subprocess.PIPE, text=True)
        try:
            t0 = time.time()
            while time.time() - t0 < 3:
                line = p.stdout.readline()
                if line:
                    break
        finally:
            p.kill()
            p.wait(timeout=2)
    except (OSError, subprocess.SubprocessError):
        line = ""
    v = {}
    m = re.search(r"GR3D_FREQ (\d+)%(?:@\[?(\d+))?", line)
    if m:
        v["gpu"] = {"pct": float(m.group(1)), "mhz": int(m.group(2)) if m.group(2) else None, "src": "tegrastats"}
    m = re.search(r"VDD_IN (\d+)mW", line)
    if m:
        v["vdd_in"] = int(m.group(1)) / 1000.0
    _tegra["v"] = v
    return v


def gpu_smi():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,clocks.gr", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=4)
        a = [x.strip() for x in r.stdout.strip().split(",")]
        if r.returncode == 0 and len(a) >= 1 and num(a[0]) is not None:
            return {"pct": num(a[0]), "mhz": num(a[1]) if len(a) > 1 else None, "src": "nvidia-smi"}
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def power_mode():
    st = rd("/var/lib/nvpmodel/status") or ""
    m = re.search(r"pmode:(\d+)", st)
    if not m:
        return None
    mode = int(m.group(1))
    conf = rd("/etc/nvpmodel.conf") or ""
    for mm in re.finditer(r"<\s*POWER_MODEL\s+ID=(\d+)\s+NAME=([^\s>]+)", conf):
        if int(mm.group(1)) == mode:
            return mm.group(2)
    return "mode %d" % mode


def units():
    try:
        r = subprocess.run(["systemctl", "show", "-p", "Id,LoadState,ActiveState,SubState", "--"] + UNITS,
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    out, cur = [], {}
    for line in r.stdout.splitlines() + [""]:
        if not line.strip():
            if cur:
                out.append(cur)
            cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k] = v
    return [{"unit": u.get("Id", ""), "state": u.get("ActiveState", ""), "sub": u.get("SubState", "")}
            for u in out if u.get("LoadState") == "loaded"]


def llama():
    model = None
    for line in (rd(LLM_ENV, "") or "").splitlines():
        if line.startswith("MODEL="):
            model = os.path.basename(line.split("=", 1)[1].strip().strip('"'))
    code = None
    try:
        with urllib.request.urlopen("http://127.0.0.1:%s/health" % LLM_PORT, timeout=1.5) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception:
        code = None
    return {"model": model, "health": {200: "ready", 503: "loading"}.get(code, "down" if code is None else "error %s" % code)}


def disk(path="/"):
    try:
        st = os.statvfs(path)
    except OSError:
        return None
    tot, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
    return {"total": tot, "free": free, "pct": round(100.0 * (tot - free) / tot, 1) if tot else None}


def uptime():
    u = num((rd("/proc/uptime") or "").split(" ")[0])
    return int(u) if u is not None else None


def l4t():
    m = re.search(r"R(\d+).*?REVISION:\s*([\d.]+)", rd("/etc/nv_tegra_release") or "")
    return "L4T R%s.%s" % m.groups() if m else None


def now():
    g = gpu_sysfs() or gpu_smi()
    rails = power()
    ts = None
    if not g or "VDD_IN" not in rails:
        ts = tegrastats()
        g = g or ts.get("gpu")
    with CPU.lock:
        cpu, cores = CPU.pct, list(CPU.cores)
    la = os.getloadavg()
    d = {"ok": True, "time": int(time.time()), "host": os.uname().nodename, "cpu": cpu, "cores": cores,
         "load": [round(x, 2) for x in la], "gpu": g, "temps": temps(), "fan": fan(),
         "power": rails, "watts": rails.get("VDD_IN", (ts or {}).get("vdd_in")), "power_mode": power_mode(),
         "llama": llama(), "units": units(), "disk": disk("/"), "uptime": uptime(),
         "boot_id": rd("/proc/sys/kernel/random/boot_id"), "l4t": l4t(),
         "kernel": os.uname().release}
    d.update(meminfo())
    return d


# ------------------------------------------------------------------ signed actions
NONCES = {}
NLOCK = threading.Lock()


def secret():
    try:
        with open(SECRET_FILE, "rb") as f:
            s = f.read().strip()
        return s if len(s) >= 32 else None
    except OSError:
        return None


def run_later(cmd):
    def go():
        time.sleep(1.5)
        if DRYRUN:
            print("DRYRUN would run: %s" % " ".join(cmd), flush=True)
        else:
            subprocess.run(cmd, timeout=120)
    threading.Thread(target=go, daemon=True).start()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n > 0 else b""        # always drain, or keep-alive breaks
        return raw if n <= 4096 else b""

    def do_GET(self):
        if self.path == "/now":
            return self.send(now())
        if self.path == "/challenge":
            n = secrets.token_hex(16)
            t = time.time()
            with NLOCK:
                for k in [k for k, v in NONCES.items() if t - v > 30]:
                    del NONCES[k]
                NONCES[n] = t
            return self.send({"nonce": n})
        self.send({"error": "not found"}, 404)

    def do_POST(self):
        raw = self.body()
        if self.path != "/act":
            return self.send({"error": "not found"}, 404)
        key = secret()
        if not key:
            return self.send({"error": "no secret installed on the Jetson"}, 503)
        sig = self.headers.get("X-Alx-Sig", "")
        if not hmac.compare_digest(sig, hmac.new(key, raw, hashlib.sha256).hexdigest()):
            return self.send({"error": "bad signature"}, 403)
        try:
            b = json.loads(raw)
        except ValueError:
            return self.send({"error": "bad request"}, 400)
        with NLOCK:
            t = NONCES.pop(b.get("nonce", ""), None)
        if t is None or time.time() - t > 30:
            return self.send({"error": "expired; try again"}, 403)
        cmd = ACTIONS.get(b.get("action"))
        if not cmd:
            return self.send({"error": "unknown action"}, 400)
        run_later(cmd)
        self.send({"ok": True, "action": b["action"]})


def main():
    CPU.sample()
    threading.Thread(target=sampler, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), H)
    srv.daemon_threads = True
    print("alx-sysagent on %s:%d%s" % (HOST, PORT, " (dry run)" if DRYRUN else ""), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
