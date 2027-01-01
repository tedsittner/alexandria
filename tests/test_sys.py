"""System controls (pi/sys/sysd.py): the control PIN's wrong-PIN counts. Nothing is restarted (SYS_DRYRUN)."""
import importlib.util, json, os, shutil, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "pi", "sys", "sysd.py")
PIN = "482915"


class Controls(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alx-sys-test-")
        os.environ.update(SYS_DATA=self.data, SYS_ALLOW_HTTP="1", SYS_DRYRUN="1", SYS_JETSON="http://127.0.0.1:9")
        spec = importlib.util.spec_from_file_location("sysd_%d" % time.time_ns(), SRC)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.run_later = lambda cmd: self.ran.append(cmd)          # record, never run
        self.ran = []
        self.m.init_db()
        self.m.kv_set("pin", {"hash": self.m.hash_pin(PIN), "set": time.time(), "devices": {}})

        class Srv(ThreadingHTTPServer):
            request_queue_size = 128
        self.srv = Srv(("127.0.0.1", 0), self.m.H)
        self.srv.daemon_threads = True
        self.url = "http://127.0.0.1:%d/api/sys/act" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.data, ignore_errors=True)

    def act(self, pin, cookie=None, unit="kiwix"):
        h = {"Content-Type": "application/json"}
        if cookie:
            h["Cookie"] = cookie
        req = urllib.request.Request(self.url, data=json.dumps({"target": "pi", "action": "restart", "unit": unit, "pin": pin}).encode(), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.headers.get("Set-Cookie", "")
        except urllib.error.HTTPError as e:
            with e:
                return e.code, ""

    def test_right_pin_acts_and_remembers_the_device(self):
        code, setc = self.act(PIN)
        self.assertEqual(code, 200)
        self.assertEqual(self.ran, [["sudo", "-n", "/usr/bin/systemctl", "restart", "kiwix.service"]])
        self.assertTrue(setc.startswith("alx_ctl="))
        for part in ("HttpOnly", "SameSite=Strict", "Path=/api/sys/"):
            self.assertIn(part, setc)
        code, again = self.act(PIN, setc.split(";")[0])
        self.assertEqual((code, again), (200, ""))                   # a known device isn't given a second cookie

    def test_strangers_cannot_lock_out_a_known_device(self):
        _, setc = self.act(PIN)
        mine = setc.split(";")[0]
        for i in range(5):
            self.assertEqual(self.act("000000")[0], 403)
        self.assertEqual(self.act(PIN)[0], 429)                      # strangers are locked, right PIN or not
        self.assertEqual(self.act(PIN, mine)[0], 200)                # the household's tablet is not
        self.assertEqual(self.act(PIN, "alx_ctl=made-up-token")[0], 429)   # a made-up cookie is a stranger
        for i in range(5):
            self.assertEqual(self.act("000000", mine)[0], 403)
        self.assertEqual(self.act(PIN, mine)[0], 429)                # a known device still has its own five tries

    def test_burst_cannot_outrun_the_lock_and_nothing_runs(self):
        codes = []
        ths = [threading.Thread(target=lambda i=i: codes.append(self.act("%06d" % i)[0])) for i in range(30)]
        [t.start() for t in ths]; [t.join() for t in ths]
        self.assertEqual(codes.count(403), 5, codes)
        self.assertEqual(codes.count(429), 25, codes)
        self.assertEqual(self.ran, [])

    def test_unknown_units_and_plain_http_are_refused_before_the_pin(self):
        self.assertEqual(self.act(PIN, unit="sshd")[0], 400)
        self.m.ALLOW_HTTP = False
        self.assertEqual(self.act(PIN)[0], 403)
        self.assertEqual(self.ran, [])
        self.assertEqual(self.m.kv_get("pin")["devices"], {})        # neither attempt counted against anyone



class Clock(Controls):
    """Setting the Pi's clock from a device: free only after the Pi has lost the date, otherwise https and the PIN."""
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="alx-sys-root-")
        self.m.SYS, self.m.ALLOW_HTTP, self.sets = self.root, False, []
        self.now = time.time()
        self.m.set_clock = lambda t: self.sets.append(t)
        self.rtc(self.now)

    def tearDown(self):
        super().tearDown()
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.root + path), exist_ok=True)
        with open(self.root + path, "w") as f:
            f.write(text)

    def rtc(self, t):
        self.put("/sys/class/rtc/rtc0/since_epoch", "%d\n" % t)

    def clock(self, t, https=False, pin=""):
        req = urllib.request.Request(self.url, method="POST", headers={"X-Forwarded-Proto": "https" if https else "http"},
                                     data=json.dumps({"target": "pi", "action": "clock", "time": t, "pin": pin}).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            with e:
                return e.code

    def warned(self):
        return any("lost track" in w["text"] for w in self.m.warnings({}, {"ok": True}, self.m.clock_state()))

    def test_good_clock_needs_https_and_the_pin(self):
        t = self.now + 9999
        self.assertEqual(self.clock(t), 403)
        self.assertEqual(self.clock(t, https=True), 403)
        self.assertEqual(self.clock(t, https=True, pin="000000"), 403)
        self.assertEqual(self.sets, [])
        self.assertEqual(self.clock(t, https=True, pin=PIN), 200)
        self.assertEqual(self.sets, [t])
        self.assertEqual(self.m.clock_state(), {"state": "ok"})
        self.assertFalse(self.warned())

    def test_lost_clock_can_be_set_and_corrected_without_a_pin(self):
        self.rtc(5000)                                               # the battery clock started again from 1970
        self.assertTrue(self.warned())
        self.assertEqual(self.clock(self.now - 90 * 86400), 400)     # before the last date the Pi knew
        self.assertEqual(self.clock(self.now + 99999 * 86400), 400)
        self.assertEqual(self.clock("soon"), 400)
        self.assertEqual(self.sets, [])
        self.assertEqual(self.clock(self.now + 60), 200)
        self.rtc(self.now + 60)                                      # what the real helper does
        self.assertEqual(self.m.clock_state()["state"], "open")
        self.assertFalse(self.warned())
        self.assertEqual(self.clock(self.now + 30), 200)             # a second device puts the first one right
        self.rtc(5000)                                               # even if the battery clock can't be written
        self.assertEqual(self.m.clock_state()["state"], "open")
        o = self.m.kv_get("clock_open")
        self.m.kv_set("clock_open", dict(o, set=self.now - 90000))   # a day later
        self.assertEqual(self.m.clock_state(), {"state": "ok"})
        self.assertEqual(self.clock(self.now + 30), 403)

    def test_internet_time_wins(self):
        self.rtc(5000)
        self.assertEqual(self.m.clock_state()["state"], "lost")
        self.put("/run/systemd/timesync/synchronized", "")
        self.assertEqual(self.m.clock_state(), {"state": "net"})
        self.assertEqual(self.clock(self.now + 60), 409)
        self.assertEqual(self.sets, [])

    def test_no_battery_clock_at_all(self):
        os.remove(self.root + "/sys/class/rtc/rtc0/since_epoch")
        self.assertEqual(self.m.clock_state()["state"], "lost")
        self.assertEqual(self.clock(self.now + 60), 200)
        self.assertEqual(self.m.clock_state()["state"], "open")

    def test_pin_lock_keeps_its_length(self):
        for _ in range(5):
            self.clock(self.now, https=True, pin="000000")
        before = self.m.kv_get("pin")["devices"][""]["lock_until"]
        self.rtc(5000)
        self.assertEqual(self.clock(self.now + 1e6), 200)
        self.assertAlmostEqual(self.m.kv_get("pin")["devices"][""]["lock_until"] - before, 1e6, delta=30)

    def test_lost_clock_opens_nothing_else(self):
        self.rtc(5000)
        req = {"target": "pi", "action": "reboot", "time": "clock", "pin": PIN}
        r = urllib.request.Request(self.url, method="POST", data=json.dumps(req).encode())
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(r)
        e.exception.close()
        self.assertEqual(e.exception.code, 403)
        self.assertEqual(self.ran, [])


# Clock reuses Controls' setup; its tests run once, there.
for _n in [n for n in dir(Controls) if n.startswith("test_")]:
    setattr(Clock, _n, None)


class PowerOnDip(unittest.TestCase):
    """The Pi's "since start" flags: set at power-on only is a note; set or seen while running is a warning (9 Dec 2026)."""
    UV = 0x50000          # under-voltage since start + throttled since start
    UV_NOW = 0x50005      # the same, with under-voltage now + throttled now

    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alx-sys-test-")
        os.environ.update(SYS_DATA=self.data, SYS_DRYRUN="1", SYS_JETSON="http://127.0.0.1:9")
        self.m = self.load()

    def tearDown(self):
        shutil.rmtree(self.data, ignore_errors=True)

    def load(self):
        spec = importlib.util.spec_from_file_location("sysd_%d" % time.time_ns(), SRC)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.init_db()
        return m

    def read(self, raw, boot="boot-a", m=None):
        m = m or self.m
        th = {"raw": hex(raw), "flags": [t for b, t in m.THROTTLE_BITS if raw & (1 << b)]}
        th = m.power_on_split(th, boot)
        pi_warn = [w for w in m.warnings({"throttled": th}, {"ok": True}) if w["who"] == "pi"]
        return th, [(w["level"], w["text"].split(".")[0]) for w in pi_warn]

    def test_power_on_dip_is_a_note(self):
        th, w = self.read(self.UV)
        self.assertEqual(th["power_on"], ["Under-voltage since start", "Throttled since start"])
        self.assertEqual(th["later"], [])
        self.assertEqual(w, [("info", "Pi saw low voltage for a moment at power-on and none since")])
        self.assertEqual(self.read(self.UV)[1], w)                       # and stays a note while nothing changes

    def test_dip_while_running_is_a_warning_and_stays_one(self):
        self.read(self.UV)
        th, w = self.read(self.UV_NOW)
        self.assertEqual(w[0][0], "bad")
        self.assertEqual(th["power_on"], [])
        th, w = self.read(self.UV)                                       # the dip is over, but it happened while running
        self.assertEqual(w, [("warn", "Pi saw low voltage while running")])

    def test_flag_appearing_after_a_clean_start_is_a_warning(self):
        self.assertEqual(self.read(0)[1], [])
        self.assertEqual(self.read(self.UV)[1], [("warn", "Pi saw low voltage while running")])

    def test_a_restart_of_the_monitor_remembers_this_boot(self):
        self.read(self.UV)
        self.read(self.UV_NOW)
        again = self.load()                                              # alx-sys restarted, same boot
        self.assertEqual(self.read(self.UV, m=again)[1], [("warn", "Pi saw low voltage while running")])
        self.assertEqual(self.read(self.UV, boot="boot-b", m=again)[1][0][0], "info")   # a new boot starts fresh

    def test_old_readings_without_the_split_still_warn(self):
        th = {"raw": hex(self.UV), "flags": ["Under-voltage since start", "Throttled since start"]}
        w = [x for x in self.m.warnings({"throttled": th}, {"ok": True}) if x["who"] == "pi"]
        self.assertEqual(w[0]["level"], "warn")


if __name__ == "__main__":
    unittest.main()
