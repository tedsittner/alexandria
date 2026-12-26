"""Mail and Calendar (apps/post/server.py): sign-in locking, PIN rules, calendar repeats."""
import datetime as dt, importlib.util, json, os, shutil, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "apps", "post", "server.py")


def load(data):
    os.environ.update(POST_DATA=data, POST_ALLOW_HTTP="1")
    spec = importlib.util.spec_from_file_location("post_server_%d" % time.time_ns(), SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Mail(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="alx-post-test-")
        self.m = load(self.data)
        self.m.init_db()
        c = self.m.db()
        for uname, pin in (("ann", "739144"), ("bob", "1234")):      # bob has an old 4-digit PIN
            c.execute("INSERT INTO users(username,name,color,pin,admin,created) VALUES (?,?,?,?,1,?)",
                      (uname, uname.title(), "#fff", self.m.hash_pin(pin), time.time()))
        c.commit(); c.close()
        class Srv(ThreadingHTTPServer):
            request_queue_size = 128                       # the burst test opens 40 connections at once
        self.srv = Srv(("127.0.0.1", 0), self.m.Handler)
        self.srv.daemon_threads = True
        self.url = "http://127.0.0.1:%d/api/post/" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.data, ignore_errors=True)

    def post(self, name, body, cookie=None):
        h = {"X-Alx": "1", "Content-Type": "application/json"}
        if cookie:
            h["Cookie"] = cookie
        req = urllib.request.Request(self.url + name, data=json.dumps(body).encode(), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.load(r), r.headers.get("Set-Cookie", "").split(";")[0]
        except urllib.error.HTTPError as e:
            with e:                                         # close the refused answer (quiets ResourceWarning)
                return e.code, json.load(e), ""

    def test_burst_of_wrong_pins_cannot_outrun_the_lock(self):
        codes = []
        def go(i):
            codes.append(self.post("signin", {"user": 1, "pin": "%06d" % i})[0])
        ths = [threading.Thread(target=go, args=(i,)) for i in range(40)]
        [t.start() for t in ths]; [t.join() for t in ths]
        self.assertEqual(codes.count(403), 5, codes)          # five PINs were checked
        self.assertEqual(codes.count(429), 35, codes)         # the rest met the lock
        self.assertEqual(self.post("signin", {"user": 1, "pin": "739144"})[0], 429)   # even the right PIN waits

    def test_strangers_cannot_lock_out_a_known_device(self):
        code, _, cookie = self.post("signin", {"user": 1, "pin": "739144"})
        self.assertEqual(code, 200); self.assertTrue(cookie.startswith("alx_dev="))
        for i in range(6):
            self.post("signin", {"user": 1, "pin": "000000"})                     # a stranger, no cookie
        self.assertEqual(self.post("signin", {"user": 1, "pin": "739144"})[0], 429)            # strangers are locked
        self.assertEqual(self.post("signin", {"user": 1, "pin": "739144"}, cookie)[0], 200)    # the household tablet isn't
        for i in range(5):
            self.assertEqual(self.post("signin", {"user": 1, "pin": "000000"}, cookie)[0], 403)
        self.assertEqual(self.post("signin", {"user": 1, "pin": "739144"}, cookie)[0], 429)    # it has its own count

    def test_right_pin_clears_the_count_and_old_short_pins_still_sign_in(self):
        for i in range(4):
            self.assertEqual(self.post("signin", {"user": 2, "pin": "0000"})[0], 403)
        self.assertEqual(self.post("signin", {"user": 2, "pin": "1234"})[0], 200)
        for i in range(4):
            self.assertEqual(self.post("signin", {"user": 2, "pin": "0000"})[0], 403)
        self.assertEqual(self.post("signin", {"user": 2, "pin": "1234"})[0], 200)

    def test_new_pins_need_six_digits(self):
        _, _, cookie = self.post("signin", {"user": 1, "pin": "739144"})
        self.assertEqual(self.post("admin/user", {"action": "pin", "id": 2, "pin": "4321"}, cookie)[0], 400)
        self.assertEqual(self.post("admin/user", {"action": "add", "name": "Cy", "pin": "12345"}, cookie)[0], 400)
        self.assertEqual(self.post("admin/user", {"action": "pin", "id": 2, "pin": "432199"}, cookie)[0], 200)
        self.assertEqual(self.post("signin", {"user": 2, "pin": "432199"})[0], 200)
        for bad in ("12345", "1234567890123", "12a456", "１２３４５６", "", None, 123456):
            self.assertFalse(self.m.valid_pin(bad), bad)
        self.assertTrue(self.m.valid_pin("123456"))

    def test_posts_need_the_page_header_and_an_unlocked_session(self):
        req = urllib.request.Request(self.url + "signin", data=b'{"user":1,"pin":"739144"}')
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(e.exception.code, 403)
        e.exception.close()
        self.assertEqual(self.post("mail/send", {"to": [2], "body": "hi"})[0], 401)


class Repeats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tempfile.mkdtemp(prefix="alx-post-test-")
        cls.m = load(cls.data)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.data, ignore_errors=True)

    def occ(self, start, end, repeat, lo, hi, until=""):
        ev = {"start": start, "end": end, "repeat": repeat, "until": until}
        d = lambda s: dt.datetime.strptime(s, "%Y-%m-%d")
        return [x.strftime("%Y-%m-%d") for x in self.m.occurrences(ev, d(lo), d(hi))]

    def test_one_time_and_weekly(self):
        self.assertEqual(self.occ("2026-11-13T09:00", "2026-11-13T10:00", "", "2026-11-01", "2026-12-01"), ["2026-11-13"])
        self.assertEqual(self.occ("2026-11-13T09:00", "2026-11-13T10:00", "", "2026-12-01", "2027-01-01"), [])
        self.assertEqual(self.occ("2020-01-06T09:00", "2020-01-06T10:00", "weekly", "2026-11-01", "2026-11-30"),
                         ["2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23"])

    def test_monthly_skips_short_months_and_until_ends_it(self):
        self.assertEqual(self.occ("2026-01-31T09:00", "2026-01-31T10:00", "monthly", "2026-01-01", "2026-06-01"),
                         ["2026-01-31", "2026-03-31", "2026-05-31"])
        self.assertEqual(self.occ("2026-11-01T09:00", "2026-11-01T10:00", "daily", "2026-11-01", "2026-12-01", "2026-11-03"),
                         ["2026-11-01", "2026-11-02", "2026-11-03"])

    def test_yearly_far_from_its_start(self):
        self.assertEqual(self.occ("1990-07-04T00:00", "1990-07-04T23:59", "yearly", "2026-01-01", "2028-01-01"),
                         ["2026-07-04", "2027-07-04"])


if __name__ == "__main__":
    unittest.main()
