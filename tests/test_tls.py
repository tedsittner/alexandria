"""The HTTPS certificate series (pi/tls): made by tls-ca.sh, moved along by cert-switch.sh. nginx is a stub."""
import functools, glob, os, shutil, subprocess, tempfile, time, unittest

TLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pi", "tls")
DAY = 86400


def read(path):
    with open(path) as f:
        return f.read()


def out(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, check=True, **kw).stdout


class Series(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp(prefix="alx-tls-test-")
        cls.env = dict(os.environ, HOME=cls.home, ALX_CA_PASS="a throwaway $pass 'phrase'", ALX_WORKBENCH=cls.home + "/none")
        subprocess.run(["bash", TLS + "/tls-ca.sh"], env=cls.env, check=True, capture_output=True)
        cls.ca = cls.home + "/alexandria-ca"
        cls.certs = sorted(glob.glob(cls.ca + "/series/*.crt"))
        cls.now = int(time.time())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def setUp(self):
        self.pi = tempfile.mkdtemp(dir=self.home)
        self.tls, self.bin = self.pi + "/tls", self.pi + "/bin"
        shutil.copytree(self.ca + "/series", self.tls + "/series")
        for a, b in (("alexandria.crt",) * 2, ("alexandria.key",) * 2, ("root.crt", "alexandria-root.crt")):
            shutil.copy(self.ca + "/" + a, self.tls + "/" + b)
        os.mkdir(self.bin)
        self.stub("systemctl", 'echo "$*" >> %s/calls' % self.pi)
        self.stub("nginx", "exit 0")

    def stub(self, name, body):
        with open(self.bin + "/" + name, "w") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(self.bin + "/" + name, 0o755)

    def switch(self, t, *args):
        env = dict(os.environ, PATH=self.bin + ":" + os.environ["PATH"], ALX_TLS_DIR=self.tls, ALX_NOW=str(int(t)))
        return subprocess.run(["bash", TLS + "/cert-switch.sh", *args], env=env, capture_output=True, text=True)

    def live(self):
        return [read(c) for c in self.certs].index(read(self.tls + "/alexandria.crt"))

    @staticmethod
    @functools.lru_cache(None)
    def dates(c):
        o = out("openssl", "x509", "-in", c, "-noout", "-dates")
        return [int(out("date", "-d", l.split("=", 1)[1], "+%s")) for l in o.strip().splitlines()]

    def test_lifetimes(self):
        d = [self.dates(c) for c in self.certs]
        for s, e in d:
            self.assertLessEqual(e - s, 825 * DAY)
        for (s1, e1), (s2, e2) in zip(d, d[1:]):
            self.assertEqual(s2 - s1, 730 * DAY)
        self.assertEqual(d[-1][1], self.dates(self.ca + "/root.crt")[1])

    def test_every_two_months_to_the_end(self):
        """Whatever day it is, the certificate in use is valid that day and, until the last, 40 days either side."""
        end, seen = self.dates(self.certs[-1])[1], []
        for t in range(self.now, end, 60 * DAY):
            r = self.switch(t)
            self.assertEqual(r.returncode, 0, r.stderr)
            seen.append(self.live())
            s, e = self.dates(self.certs[seen[-1]])
            self.assertGreater(t, s)
            self.assertGreater(e, t)
            if seen[-1] > 0:
                self.assertGreater(t - s, 40 * DAY)
            if seen[-1] < len(self.certs) - 1:
                self.assertGreater(e - t, 40 * DAY)
        self.assertEqual(sorted(set(seen)), list(range(len(self.certs))))
        self.assertEqual(seen, sorted(seen))
        calls = read(self.pi + "/calls")
        self.assertEqual(calls.count("reload nginx"), len(self.certs) - 1)      # one reload per switch, no more

    def test_clock_outside_the_series_changes_nothing(self):
        for t in (0, self.now - 400 * DAY, self.now + 9000 * DAY):
            r = self.switch(t)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Check the clock", r.stderr)
            self.assertEqual(self.live(), 0)

    def test_wrong_clock_put_right(self):
        self.switch(self.now + 3000 * DAY)
        self.assertGreater(self.live(), 0)
        self.switch(self.now)
        self.assertEqual(self.live(), 0)

    def test_nginx_refusal_puts_it_back(self):
        self.stub("nginx", "exit 1")
        r = self.switch(self.now + 1000 * DAY)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.live(), 0)

    def test_wrong_passphrase_keeps_the_old_series(self):
        r = subprocess.run(["bash", TLS + "/tls-ca.sh", "renew"], env=dict(self.env, ALX_CA_PASS="wrong"), capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("nothing was changed", r.stderr)
        self.assertEqual(sorted(glob.glob(self.ca + "/series/*.crt")), self.certs)


if __name__ == "__main__":
    unittest.main()
