"""The fetch script's rules, the fetch queue's decisions, and the Factbook builder. No network."""
import importlib.util, json, os, subprocess, sys, tempfile, unittest, zipfile
from unittest import mock

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mod(name, *path):
    sp = importlib.util.spec_from_file_location(name, os.path.join(R, "acquire", *path))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


class Fetch(unittest.TestCase):
    def setUp(self):
        self.f = mod("af", "additions", "additions-fetch.py")
        self.f.allowed = lambda u: True

    def test_queue_items_exist(self):
        q = mod("fq", "queue", "fetch-queue.py")
        for item, flags in q.queue():
            self.assertIn(item, self.f.ITEMS)
            self.assertLessEqual(flags, {"night"})

    def test_push_filter(self):
        self.assertTrue(self.f.for_pi("food/sare/a.pdf"))
        self.assertFalse(self.f.for_pi("../work/hazards/a.zip"))
        self.assertFalse(self.f.for_pi("reference/ECFR-title14.xml"))

    def test_catalog_finds_pdfs(self):
        web = {"index": '<a href="/catalog/pnw-1-beans">x</a> <a href="/catalog/web-only">y</a> <a href="/about">z</a>',
               "pnw-1-beans": '<a href="/sites/default/files/PNW1.pdf?v=2">PDF</a>', "web-only": "<p>text</p>"}
        self.f.page = lambda u: web[u.rsplit("/", 1)[-1]]
        self.f.ITEMS["t"] = ("food/t", [("catalog", ["https://e.org/index"], r"^/catalog/")])
        _, out = self.f.resolve("t")
        self.assertEqual(out, [("file", "https://e.org/sites/default/files/PNW1.pdf", "pnw-1-beans.pdf", None)])

    def test_cascadia_pattern_matches_known_links(self):
        s = self.f.ITEMS["wa-cascadia"][1][0]
        for u in s[4]:
            self.assertRegex('"%s"' % u, s[2])


class Queue(unittest.TestCase):
    def setUp(self):
        self.q = mod("fq", "queue", "fetch-queue.py")

    def test_due(self):
        d = self.q.due
        self.assertTrue(d({}, set(), 100, 12, ""))
        self.assertFalse(d({}, {"night"}, 100, 12, ""))
        self.assertTrue(d({}, {"night"}, 100, 23, ""))
        self.assertFalse(d({"state": "retry", "next": 200}, set(), 100, 12, ""))
        self.assertFalse(d({"state": "done"}, set(), 100, 12, ""))
        self.assertFalse(d({"state": "by hand", "downloads": "a"}, set(), 100, 12, "a"))
        self.assertTrue(d({"state": "by hand", "downloads": "a"}, set(), 100, 12, "a|b"))

    def test_failed_pull_goes_on(self):
        said = []
        self.q.log = said.append
        results = [subprocess.TimeoutExpired("git", 120)] * 2 + [subprocess.CompletedProcess([], 0, "", "")]

        def run(cmd, **kw):
            if "pull" not in cmd:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            self.assertIn("BatchMode=yes", kw["env"]["GIT_SSH_COMMAND"])
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(self.q.subprocess, "run", run):
            self.assertEqual([self.q.pull() for _ in range(3)], [False] * 3)
        self.assertEqual(len(said), 2)                   # the failure once, and that it works again

    def test_retries_then_stuck(self):
        rec = {}
        for h in self.q.RETRY_H:
            self.q.settle(rec, {"problems": ["x"], "by_hand": []}, 1000, "")
            self.assertEqual((rec["state"], rec["next"]), ("retry", 1000 + h * 3600))
        self.assertEqual(self.q.settle(rec, None, 1000, "")["state"], "stuck")

    def test_done_and_by_hand(self):
        self.assertEqual(self.q.settle({}, {"problems": [], "by_hand": []}, 1, "")["state"], "done")
        self.assertEqual(self.q.settle({}, {"problems": [], "by_hand": [["n", "u"]]}, 1, "")["state"], "by hand")


class Factbook(unittest.TestCase):
    def test_text_and_names(self):
        b = mod("fb", "additions", "factbook_zim.py")
        self.assertEqual(b.rich('<a href="x">A</a> & <b class="q">B</b> 3 < 4'), "A &amp; <b>B</b> 3 &lt; 4")
        n = lambda t: b.name_of("zz", {"Government": {"Country name": {"conventional short form": {"text": t}}}})
        self.assertEqual(n("C&ocirc;te d'Ivoire; note"), "C\u00f4te d'Ivoire")
        self.assertEqual(b.name_of("oo", {}), "Southern Ocean")


if __name__ == "__main__":
    unittest.main()
