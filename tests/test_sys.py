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
