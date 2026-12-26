"""Map search: the index builder (maps/bigmap/search_build.py) and the Pi's service (pi/mapsearch/mapsearch.py).
Builds a tiny index from hand-made GeoJSON lines (what `osmium export -f geojsonseq` writes), then asks the service."""
import importlib.util, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "..", "maps", "bigmap", "search_build.py")
SERVICE = os.path.join(HERE, "..", "pi", "mapsearch", "mapsearch.py")


def box(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def pt(x, y):
    return {"type": "Point", "coordinates": [x, y]}


def line(*xy):
    return {"type": "LineString", "coordinates": [list(p) for p in xy]}


def f(geom, **tags):
    return json.dumps({"type": "Feature", "geometry": geom, "properties": tags})


REGIONS = [
    f(box(-125, 45.6, -116.9, 49.0), boundary="administrative", admin_level="4", name="Washington", **{"ISO3166-2": "US-WA"}),
    f(box(-125, 42.0, -116.5, 45.6), boundary="administrative", admin_level="4", name="Oregon", **{"ISO3166-2": "US-OR"}),
    f(box(-125, 30, -100, 49), boundary="administrative", admin_level="2", name="United States", **{"ISO3166-1": "US"}),
]
WORLD_REGIONS = [f(box(-5, 42, 8, 51), boundary="administrative", admin_level="2", name="France", **{"name:en": "France", "ISO3166-1": "FR"})]
PLACES = [
    f(pt(-122.33, 47.60), place="city", name="Seattle", population="750000"),
    f(pt(-122.68, 45.52), place="city", name="Portland", population="650000"),
    f(pt(-120.66, 47.59), place="town", name="Leavenworth"),
    f(pt(-122.38, 47.67), place="suburb", name="Ballard"),
    f(pt(2.35, 48.85), place="city", name="Paris", population="2100000"),
]
FEATURES = [
    f(line((-122.330, 47.61), (-122.332, 47.61)), highway="residential", name="Main Street"),
    f(line((-122.332, 47.61), (-122.334, 47.61)), highway="residential", name="Main Street"),       # same street, joined
    f(line((-122.680, 45.52), (-122.682, 45.52)), highway="residential", name="Main Street"),       # Portland's, separate
    f(line((-122.33, 47.60), (-122.33, 47.62)), highway="footway", footway="sidewalk", name="Pike Street"),   # a sidewalk: left out
    f(line((-122.34, 47.62), (-122.34, 47.66)), highway="primary", name="Aurora Avenue North", ref="SR 99"),
    f(line((-120.30, 47.40), (-120.60, 47.60)), waterway="river", name="Wenatchee River"),
    f(pt(-121.76, 46.85), natural="peak", name="Mount Rainier", ele="4392"),
    f(box(-120.8, 47.80, -120.7, 47.84), natural="water", water="lake", name="Lake Wenatchee"),
    f(pt(-122.30, 47.45), aeroway="aerodrome", name="Seattle-Tacoma International Airport", iata="SEA"),
    f(line((-120.2, 47.3), (-120.21, 47.31)), highway="residential"),                                  # no name
]
WORLD = [
    f(pt(6.86, 45.83), natural="peak", name="Mont Blanc", ele="4808"),
    f(line((2.35, 48.85), (2.36, 48.86)), highway="residential", name="Rue de Rivoli"),                 # world: main roads only
]


class MapSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="alx-mapsearch-test-")
        work = os.path.join(cls.dir, "work")

        def run(stage, lines, *extra):
            subprocess.run([sys.executable, BUILD, stage, "--work", work] + list(extra),
                           input="\n".join(lines) + "\n", text=True, check=True, capture_output=True)

        run("regions", REGIONS)
        run("regions", WORLD_REGIONS, "--append")
        run("places", PLACES)
        run("features", FEATURES)
        run("features", WORLD, "--world")
        cls.db = os.path.join(cls.dir, "places.sqlite")
        run("finish", [], "--out", cls.db, "--sources", "test")
        os.environ["MAPSEARCH_DB"] = cls.db
        spec = importlib.util.spec_from_file_location("mapsearch_%d" % time.time_ns(), SERVICE)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), cls.m.H)
        cls.srv.daemon_threads = True
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def ask(self, q, lat=None, lon=None):
        p = {"q": q}
        if lat is not None:
            p.update(lat=lat, lon=lon)
        url = "http://127.0.0.1:%d/api/mapsearch/search?%s" % (self.srv.server_port, urllib.parse.urlencode(p))
        return json.load(urllib.request.urlopen(url))

    def names(self, q, *ll):
        return [(r["n"], r["c"]) for r in self.ask(q, *ll)["results"]]

    def test_places_have_state_and_country(self):
        self.assertEqual(self.names("seattle")[0], ("Seattle", "WA"))
        self.assertEqual(self.names("portland")[0], ("Portland", "OR"))
        self.assertEqual(self.names("paris")[0], ("Paris", "France"))
        self.assertEqual(self.names("ballard")[0], ("Ballard", "near Seattle, WA"))

    def test_street_pieces_join_and_nearby_comes_first(self):
        near_seattle = self.names("main st", 47.6, -122.3)
        self.assertEqual(near_seattle, [("Main Street", "Seattle, WA"), ("Main Street", "Portland, OR")])
        self.assertEqual(self.names("main street", 45.5, -122.6)[0], ("Main Street", "Portland, OR"))
        r = self.ask("main st", 47.6, -122.3)["results"][0]
        self.assertEqual(r["b"], [-122.334, 47.61, -122.33, 47.61])      # one box for both pieces

    def test_abbreviations_prefixes_and_road_numbers(self):
        self.assertEqual(self.names("mt rain")[0][0], "Mount Rainier")
        self.assertEqual(self.names("sr99")[0][0], "Aurora Avenue North")
        self.assertEqual(self.names("lake wen")[0][0], "Lake Wenatchee")
        self.assertEqual(self.names("seatac"), [])                            # a miss is an empty list
        self.assertEqual(self.names("seattle tacoma")[0][0], "Seattle-Tacoma International Airport")

    def test_left_out(self):
        self.assertEqual(self.names("pike"), [])                           # sidewalks
        self.assertEqual(self.names("rivoli"), [])                         # small streets outside North America
        self.assertEqual(self.names("mont blanc")[0], ("Mont Blanc", "France"))

    def test_lakes_once_and_short_queries(self):
        self.assertEqual(len(self.names("lake wenatchee")), 1)
        self.assertEqual(self.ask("x")["results"], [])
        self.assertEqual(self.ask('wen"atchee')["results"], [])             # quotes can't break the query

    def test_info(self):
        url = "http://127.0.0.1:%d/api/mapsearch/info" % self.srv.server_port
        d = json.load(urllib.request.urlopen(url))
        self.assertEqual(d["items"], 13)                  # 5 places, 7 North America things, Mont Blanc
        self.assertEqual(d["sources"], "test")


if __name__ == "__main__":
    unittest.main()
