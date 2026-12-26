"""Weather receiver (apps/weather/server.py): who may add a station, and how much one report can store."""
import importlib.util, json, os, shutil, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "apps", "weather", "server.py")


class Weather(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="alx-weather-test-")
        self.names = os.path.join(self.dir, "stations.json")
        os.environ.update(WEATHER_DB=os.path.join(self.dir, "w.sqlite"), WEATHER_NAMES=self.names,
                          AMBIENT_KEYS=os.path.join(self.dir, "none.env"))
        spec = importlib.util.spec_from_file_location("weather_server_%d" % time.time_ns(), SRC)
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m.CONN = self.m.db()

    def tearDown(self):
        self.m.CONN.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def stations(self):
        return [r[0] for r in self.m.CONN.execute("SELECT mac FROM stations ORDER BY mac")]

    def test_open_until_stations_are_named_then_closed(self):
        self.assertEqual(self.m.store("AA:AA", {"tempf": "50"}), "OK")
        with open(self.names, "w") as f:
            json.dump({"bb:bb": "House"}, f)
        self.assertIn("not stored", self.m.store("CC:CC", {"tempf": "50"}))     # a stranger's made-up station
        self.assertEqual(self.m.store("BB:BB", {"tempf": "50"}), "OK")          # the named console
        self.m.CONN.execute("UPDATE stations SET last_direct=0")
        self.assertEqual(self.m.store("AA:AA", {"tempf": "51"}), "OK")          # one already known keeps reporting
        self.assertEqual(self.stations(), ["AA:AA", "BB:BB"])

    def test_station_cap_and_report_size(self):
        for i in range(self.m.MAX_STATIONS + 3):
            self.m.store("ST%02d" % i, {"tempf": "50"})
        self.assertEqual(len(self.stations()), self.m.MAX_STATIONS)
        big = {"tempf": "50"}
        big.update({"k%03d" % i + "x" * 500: "v" * 500 for i in range(300)})
        self.m.CONN.execute("UPDATE stations SET last_direct=0")
        self.m.store("ST00", big)
        raw = self.m.CONN.execute("SELECT raw FROM readings WHERE station='ST00' ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        self.assertLess(len(raw), 12000)

    def test_reports_without_a_key_or_a_reading_are_refused(self):
        self.assertIsNone(self.m.store("", {"tempf": "50"}))
        self.assertIsNone(self.m.store("AA:AA", {"note": "hello"}))
        key, params = self.m.parse_report("/api/weather/report?&PASSKEY=ab:cd<script>&PASSWORD=x&tempf=1", "")
        self.assertEqual(key, "AB:CDSCRIPT"); self.assertNotIn("PASSWORD", params)

    def test_pages_get_an_id_and_never_the_key(self):
        self.m.store("AA:BB:CC:DD:EE:FF", {"tempf": "50", "MAC": "AA:BB:CC:DD:EE:FF", "humidity": "40"})
        pub = self.m.stations_now(public=True)["stations"][0]
        self.assertNotIn("AA:BB:CC", json.dumps(pub))
        self.assertEqual(self.m.station_key(pub["mac"]), "AA:BB:CC:DD:EE:FF")       # the id still finds its history
        self.assertEqual(len(self.m.history(self.m.station_key(pub["mac"]), 24)["points"]), 1)
        self.assertEqual(self.m.stations_now()["stations"][0]["mac"], "AA:BB:CC:DD:EE:FF")   # on the Pi itself: the key
        self.m.CONN.execute("UPDATE stations SET last_direct=0")
        self.assertIn("OK", self.m.store(pub["mac"], {"tempf": "99"}))             # the id is not a key:
        self.assertEqual(self.m.history("AA:BB:CC:DD:EE:FF", 24)["points"][0]["tempf"], 50)   # the real station is untouched

    def test_names_match_however_the_mac_is_punctuated_and_refusals_are_listed_on_the_pi(self):
        with open(self.names, "w") as f:
            json.dump({"02:00:00:AA:BB:01": "House", "02:00:00:AA:BB:02": "Cabin"}, f)
        self.assertEqual(self.m.store("020000AABB01", {"tempf": "50"}), "OK")          # a console that sends no colons
        self.assertEqual(self.m.store("02-00-00-aa-bb-02".upper(), {"tempf": "41"}), "OK")
        self.assertIn("not stored", self.m.store("DE:AD:BE:EF:00:01", {"tempf": "99"}))
        self.assertIn("not stored", self.m.store("DE:AD:BE:EF:00:01", {"tempf": "99"}))
        direct = self.m.stations_now()
        self.assertEqual(sorted(s["name"] for s in direct["stations"]), ["Cabin", "House"])
        self.assertEqual([(r["key"], r["times"]) for r in direct["turned_away"]], [("DE:AD:BE:EF:00:01", 2)])
        public = self.m.stations_now(public=True)
        self.assertNotIn("turned_away", public); self.assertNotIn("named", public)
        self.assertNotIn("DE:AD", json.dumps(public)); self.assertNotIn("40F5", json.dumps(public))


if __name__ == "__main__":
    unittest.main()
