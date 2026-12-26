#!/usr/bin/env python3
"""The map's search index: places, streets, trails, water, peaks, parks and useful buildings, from the same
OpenStreetMap files the big maps were built from. Called by bigmap-build.sh search; run that, not this.

Each stage reads `osmium export -f geojsonseq` on stdin and keeps its results in a work database:

  search_build.py regions  --work DIR     countries and states/provinces (admin_level 2 and 4)
  search_build.py places   --work DIR     cities, towns, villages, hamlets, neighborhoods, islands ...
  search_build.py features --work DIR [--world]
                                          streets, trails, rivers, lakes, peaks, parks, airports, hospitals ...
  search_build.py finish   --work DIR --out places.sqlite

Run them in that order: places look up their state and country, and features their nearest town.
The output (read by pi/mapsearch/mapsearch.py on the Pi):
  items(id, name, kind, ctx, x, y, w, s, e, n, z, rank)   x/y and the box w/s/e/n in 1e-5 degrees; z = zoom to show it
  names  FTS5 (name, place), contentless, rowid = items.id; ids run from the most to the least important
  meta(k, v)
Python standard library only.
"""
import argparse, json, math, os, pickle, re, sqlite3, sys, time, unicodedata
from bisect import bisect_right

ROW = 0.01                      # region lookup rows, degrees of latitude (about 1 km)
CELL = 0.1                      # nearest-town grid, degrees
E5 = 100000


# ------------------------------------------------------------------ helpers
def tokens(s):
    """The words FTS5's unicode61 tokenizer (remove_diacritics 2) makes of s, near enough."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.findall(r"[^\W_]+", s)


def norm(s):
    return " ".join(tokens(s))


def num(x):
    try:
        v = float(str(x).replace(",", "").split(";")[0].strip())
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def geom_info(g):
    """(center lon, center lat, bbox or None, list of rings for polygons)"""
    t, c = g.get("type"), g.get("coordinates")
    if not c:
        return None
    if t == "Point":
        return c[0], c[1], None
    if t == "LineString":
        pts = c
    elif t in ("MultiLineString", "Polygon"):
        pts = [p for part in c for p in part]
    elif t == "MultiPolygon":
        pts = [p for poly in c for ring in poly[:1] for p in ring]
    else:
        return None
    if not pts:
        return None
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    box = (min(xs), min(ys), max(xs), max(ys))
    if t == "LineString":
        mid = pts[len(pts) // 2]
        return mid[0], mid[1], box
    if t == "MultiLineString":
        part = max(c, key=len)
        mid = part[len(part) // 2]
        return mid[0], mid[1], box
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, box


def km(lon1, lat1, lon2, lat2):
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32
    dy = (lat2 - lat1) * 110.57
    return math.hypot(dx, dy)


def names_of(p):
    """the name, then other names it goes by (English name, alternatives, road numbers)"""
    name = (p.get("name") or "").strip()
    alts = []
    for k in ("name:en", "alt_name", "official_name", "short_name", "old_name", "ref"):
        for v in (p.get(k) or "").split(";"):
            v = v.strip()
            if v and v != name and v not in alts:
                alts.append(v)
    if not name and p.get("name:en"):
        name = p["name:en"]; alts = [a for a in alts if a != name]
    return name, alts


def read_features(stream):
    n = 0
    for line in stream:
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        try:
            f = json.loads(line)
        except ValueError:
            continue
        n += 1
        if n % 2000000 == 0:
            print("   %s read" % format(n, ","), file=sys.stderr, flush=True)
        yield f.get("properties") or {}, f.get("geometry") or {}


def work_db(work):
    c = sqlite3.connect(os.path.join(work, "search-work.sqlite"))
    c.execute("PRAGMA journal_mode=OFF"); c.execute("PRAGMA synchronous=OFF")
    c.execute("PRAGMA temp_store=FILE"); c.execute("PRAGMA cache_size=-262144")
    c.executescript("""
      CREATE TABLE IF NOT EXISTS places(id INTEGER PRIMARY KEY, name TEXT, alts TEXT, cls TEXT, lon REAL, lat REAL,
        box TEXT, pop INTEGER, region INTEGER, ctx TEXT, words TEXT);
      CREATE TABLE IF NOT EXISTS raw(name TEXT, alts TEXT, kind TEXT, grp TEXT, rank INTEGER, z INTEGER,
        lon REAL, lat REAL, w REAL, s REAL, e REAL, n REAL, near INTEGER, dist REAL, region INTEGER);
    """)
    return c


# ------------------------------------------------------------------ regions: countries and states
class Regions:
    """Which country and state/province a point is in: every boundary is cut into ROW-high strips once,
    then a lookup is a binary search in the point's strip."""

    def __init__(self):
        self.meta = {}                     # id -> dict(level, name, en, code, country)
        self.rows = {2: {}, 4: {}}         # level -> row -> list of (x0, x1, id)
        self.keys = {}

    def add(self, rid, level, rings):
        cross = {}
        for ring in rings:
            for i in range(len(ring) - 1):
                x1, y1 = ring[i][0], ring[i][1]
                x2, y2 = ring[i + 1][0], ring[i + 1][1]
                if y1 == y2:
                    continue
                lo, hi = (y1, y2) if y1 < y2 else (y2, y1)
                r0 = math.ceil(lo / ROW - 0.5); r1 = math.ceil(hi / ROW - 0.5)
                for r in range(r0, r1):
                    yc = (r + 0.5) * ROW
                    cross.setdefault(r, []).append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        rows = self.rows[level]
        for r, xs in cross.items():
            xs.sort()
            lst = rows.setdefault(r, [])
            for j in range(0, len(xs) - 1, 2):
                lst.append((xs[j], xs[j + 1], rid))

    def done(self):
        for level in self.rows:
            for r, lst in self.rows[level].items():
                lst.sort()
        self.keys = {lv: {r: [t[0] for t in lst] for r, lst in rows.items()} for lv, rows in self.rows.items()}

    def at(self, lon, lat, level):
        r = math.floor(lat / ROW)
        lst = self.rows[level].get(r)
        if not lst:
            return None
        i = bisect_right(self.keys[level][r], lon) - 1
        for j in range(i, max(-1, i - 60), -1):        # strips of different regions rarely overlap; look back a little
            x0, x1, rid = lst[j]
            if x0 <= lon <= x1:
                return rid
        return None

    def ctx(self, lon, lat):
        """(display text, search words, region id) for a point"""
        c = self.at(lon, lat, 2); s = self.at(lon, lat, 4)
        cm = self.meta.get(c) or {}; sm = self.meta.get(s) or {}
        cc = (cm.get("code") or (sm.get("code") or "")[:2]).upper()
        words = " ".join(x for x in (sm.get("name"), sm.get("en"), sm.get("short"), cm.get("name"), cm.get("en"), cc) if x)
        if cc in ("US", "CA") and sm.get("short"):
            disp = sm["short"]                                  # Wenatchee, WA / Kelowna, BC
        else:
            sn = sm.get("en") or sm.get("name"); cn = cm.get("en") or cm.get("name")
            disp = ", ".join(x for x in (sn, cn) if x)
        return disp, words, (s or c)


def stage_regions(a):
    reg = Regions()
    n = 0
    for p, g in read_features(sys.stdin):
        if p.get("boundary") != "administrative" or p.get("admin_level") not in ("2", "4"):
            continue
        t, c = g.get("type"), g.get("coordinates")
        if t == "Polygon":
            rings = c
        elif t == "MultiPolygon":
            rings = [ring for poly in c for ring in poly]
        else:
            continue
        level = int(p["admin_level"])
        name = p.get("name") or p.get("name:en")
        if not name:
            continue
        rid = len(reg.meta) + 1
        code = p.get("ISO3166-2") or p.get("ISO3166-1:alpha2") or p.get("ISO3166-1") or ""
        short = code.split("-", 1)[1] if level == 4 and "-" in code else None
        reg.meta[rid] = dict(level=level, name=name, en=p.get("name:en") if p.get("name:en") != name else None,
                             code=code, short=short)
        reg.add(rid, level, rings)
        n += 1
    reg.done()
    path = os.path.join(a.work, "regions.pickle")
    old = None
    if a.append and os.path.exists(path):
        old = pickle.load(open(path, "rb"))
    if old:                                   # a second file (the world after North America): join the two
        off = max(old.meta) if old.meta else 0
        for rid, m in reg.meta.items():
            old.meta[rid + off] = m
        for lv in reg.rows:
            for r, lst in reg.rows[lv].items():
                old.rows[lv].setdefault(r, []).extend((x0, x1, rid + off) for x0, x1, rid in lst)
        old.done()
        reg = old
    pickle.dump(reg, open(path + ".part", "wb"), protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(path + ".part", path)
    print("   %d countries and states" % n)


def load_regions(work):
    p = os.path.join(work, "regions.pickle")
    return pickle.load(open(p, "rb")) if os.path.exists(p) else Regions()


# ------------------------------------------------------------------ places
PLACE = {   # class: (label, rank, zoom)
    "continent": ("Continent", 100, 3), "country": ("Country", 100, 5), "state": ("State", 92, 6),
    "province": ("Province", 92, 6), "ocean": ("Ocean", 80, 4), "sea": ("Sea", 76, 6), "region": ("Region", 50, 8),
    "county": ("County", 62, 9), "city": ("City", 80, 11), "municipality": ("Municipality", 56, 12),
    "borough": ("Borough", 58, 13), "town": ("Town", 66, 12), "village": ("Village", 52, 13),
    "suburb": ("Neighborhood", 50, 14), "quarter": ("Neighborhood", 44, 15), "neighbourhood": ("Neighborhood", 38, 15),
    "hamlet": ("Hamlet", 40, 14), "locality": ("Place", 26, 14), "island": ("Island", 48, 12),
    "islet": ("Island", 26, 15), "archipelago": ("Islands", 50, 9), "isolated_dwelling": ("Homestead", 16, 16),
    "farm": ("Farm", 14, 16), "square": ("Square", 22, 17), "plot": ("Place", 10, 17),
}
SUB = {"suburb", "quarter", "neighbourhood", "locality", "isolated_dwelling", "farm", "square", "plot", "islet"}
TOWNS = {"city": 4.0, "town": 2.5, "village": 1.4, "hamlet": 1.0, "borough": 2.0, "municipality": 1.5}


def pop_bonus(pop):
    return int(min(20, max(0, 4 * math.log10(pop / 1000.0)))) if pop and pop > 1000 else 0


def stage_places(a):
    reg = load_regions(a.work)
    c = work_db(a.work)
    rows, n = [], 0
    for p, g in read_features(sys.stdin):
        cls = p.get("place")
        if cls not in PLACE:
            continue
        name, alts = names_of(p)
        gi = geom_info(g)
        if not name or not gi:
            continue
        lon, lat, box = gi
        pop = num(p.get("population"))
        disp, words, rid = reg.ctx(lon, lat)
        rows.append((name, "\t".join(alts), cls, lon, lat, json.dumps([round(v, 5) for v in box]) if box else None,
                     int(pop) if pop else None, rid, disp, words))
        n += 1
        if len(rows) >= 50000:
            c.executemany("INSERT INTO places(name,alts,cls,lon,lat,box,pop,region,ctx,words) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            rows = []
    c.executemany("INSERT INTO places(name,alts,cls,lon,lat,box,pop,region,ctx,words) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    c.commit()
    print("   %s places" % format(n, ","))


# ------------------------------------------------------------------ features
ROADS = {"motorway": ("Highway", 46), "trunk": ("Highway", 44), "primary": ("Road", 42), "secondary": ("Road", 38),
         "tertiary": ("Road", 34), "unclassified": ("Road", 28), "residential": ("Street", 28),
         "living_street": ("Street", 26), "road": ("Road", 24), "pedestrian": ("Street", 24), "service": ("Road", 16),
         "track": ("Track", 20), "busway": ("Road", 16)}
TRAILS = {"path": 26, "footway": 22, "bridleway": 26, "cycleway": 24}
WORLD_ROADS = {"motorway", "trunk", "primary"}
WATERWAY = {"river": ("River", 44, True), "canal": ("Canal", 30, True), "stream": ("Stream", 26, True),
            "drain": ("Ditch", 14, True), "ditch": ("Ditch", 14, True), "dam": ("Dam", 34, False),
            "waterfall": ("Waterfall", 36, False), "rapids": ("Rapids", 28, False)}
NATURAL = {"peak": ("Peak", 38), "volcano": ("Volcano", 50), "saddle": ("Pass", 30), "ridge": ("Ridge", 28),
           "bay": ("Bay", 34), "strait": ("Strait", 40), "cape": ("Cape", 30), "glacier": ("Glacier", 40),
           "spring": ("Spring", 24), "hot_spring": ("Hot spring", 32), "beach": ("Beach", 26), "arch": ("Arch", 26),
           "valley": ("Valley", 30), "cave_entrance": ("Cave", 22), "wetland": ("Wetland", 18), "cliff": ("Cliff", 18),
           "hill": ("Hill", 26), "plateau": ("Plateau", 30), "peninsula": ("Peninsula", 34), "isthmus": ("Isthmus", 30),
           "rock": ("Rock", 18), "wood": ("Forest", 22)}
WATER = {"lake": "Lake", "reservoir": "Reservoir", "pond": "Pond", "lagoon": "Lagoon", "oxbow": "Lake", "river": None,
         "canal": None, "stream": None}
POI = {
    "amenity": {"hospital": ("Hospital", 52, 16), "clinic": ("Clinic", 32, 17), "doctors": ("Doctor", 22, 17),
                "pharmacy": ("Pharmacy", 30, 17), "school": ("School", 30, 16), "college": ("College", 34, 16),
                "university": ("University", 44, 15), "fire_station": ("Fire station", 32, 17),
                "police": ("Police", 32, 17), "townhall": ("Town hall", 34, 17), "library": ("Library", 32, 17),
                "community_centre": ("Community center", 26, 17), "post_office": ("Post office", 28, 17),
                "fuel": ("Gas station", 24, 17), "place_of_worship": ("Place of worship", 24, 17),
                "grave_yard": ("Cemetery", 22, 16), "ranger_station": ("Ranger station", 34, 16),
                "shelter": ("Shelter", 18, 17), "marketplace": ("Market", 24, 17),
                "ferry_terminal": ("Ferry terminal", 38, 16), "bus_station": ("Bus station", 28, 17),
                "veterinary": ("Veterinarian", 22, 17), "courthouse": ("Courthouse", 30, 17),
                "prison": ("Prison", 26, 16), "drinking_water": ("Drinking water", 18, 17)},
    "tourism": {"camp_site": ("Campground", 32, 16), "museum": ("Museum", 34, 17), "viewpoint": ("Viewpoint", 28, 16),
                "alpine_hut": ("Hut", 30, 16), "wilderness_hut": ("Hut", 28, 16), "attraction": ("Attraction", 30, 16),
                "hotel": ("Hotel", 24, 17), "motel": ("Motel", 22, 17), "picnic_site": ("Picnic area", 20, 17),
                "zoo": ("Zoo", 34, 16), "caravan_site": ("RV park", 24, 16)},
    "shop": {"supermarket": ("Grocery", 28, 17), "hardware": ("Hardware store", 26, 17),
             "doityourself": ("Hardware store", 26, 17), "convenience": ("Store", 20, 17), "farm": ("Farm store", 20, 17),
             "outdoor": ("Outdoor store", 22, 17), "general": ("Store", 22, 17)},
    "leisure": {"park": ("Park", 30, 15), "nature_reserve": ("Nature reserve", 40, 12), "golf_course": ("Golf course", 26, 15),
                "marina": ("Marina", 28, 16), "stadium": ("Stadium", 32, 16), "slipway": ("Boat launch", 24, 17)},
    "boundary": {"national_park": ("National park", 62, 10), "protected_area": ("Protected area", 40, 11)},
    "aeroway": {"aerodrome": ("Airport", 54, 13), "heliport": ("Heliport", 22, 16)},
    "railway": {"station": ("Station", 40, 16), "halt": ("Station", 28, 16)},
    "historic": {"fort": ("Fort", 34, 16), "ruins": ("Ruins", 24, 16), "monument": ("Monument", 26, 17),
                 "battlefield": ("Battlefield", 32, 14), "castle": ("Castle", 40, 16)},
    "man_made": {"lighthouse": ("Lighthouse", 34, 16), "pier": ("Pier", 22, 17)},
    "landuse": {"reservoir": ("Reservoir", 36, 13), "cemetery": ("Cemetery", 22, 16)},
}
LINEAR_KINDS = {"Highway", "Road", "Street", "Track", "Trail", "River", "Canal", "Stream", "Ditch", "Ridge", "Valley"}
WORLD_POI = {"aeroway": {"aerodrome"}, "boundary": {"national_park", "protected_area"}}


def classify(p, g, world):
    """(kind label, rank, zoom) or None"""
    t = g.get("type")
    line = t in ("LineString", "MultiLineString")
    if p.get("place") or (p.get("boundary") == "administrative"):
        return None                                   # places and regions have their own stages
    hw = p.get("highway")
    if hw:
        if world and hw not in WORLD_ROADS:
            return None
        if hw in ROADS and line:
            k, r = ROADS[hw]
            return k, r, 15
        if hw in TRAILS and line and not world:
            if p.get("footway") in ("sidewalk", "crossing") or p.get("cycleway") in ("lane", "crossing"):
                return None
            return "Trail", TRAILS[hw], 15
        if p.get("mountain_pass") == "yes":
            return "Pass", 34, 14
        return None
    if p.get("mountain_pass") == "yes":
        return "Pass", 34, 14
    ww = p.get("waterway")
    if ww in WATERWAY:
        k, r, lin = WATERWAY[ww]
        if lin and not line:
            return None
        return k, r, 14 if lin else 16
    nat = p.get("natural")
    if nat == "water":
        w = p.get("water") or "lake"
        lab = WATER.get(w, "Lake")
        if lab is None:
            return None                              # river areas: the river line is the one to find
        return lab, 36 if lab != "Pond" else 22, 13
    if nat in NATURAL:
        k, r = NATURAL[nat]
        if world and nat not in ("peak", "volcano", "glacier", "water"):
            return None
        if nat == "peak":
            e = num(p.get("ele")) or 0
            r += 10 if e >= 4000 else 7 if e >= 3000 else 4 if e >= 2000 else 2 if e >= 1000 else 0
        return k, r, 14 if nat in ("peak", "volcano", "saddle", "spring", "hot_spring", "cave_entrance", "arch", "rock") else 13
    for key, table in POI.items():
        v = p.get(key)
        if v in table:
            if world and v not in WORLD_POI.get(key, ()):
                continue
            k, r, z = table[v]
            if key == "aeroway" and v == "aerodrome" and p.get("iata"):
                r += 10
            return k, r, z
    return None


class Towns:
    """nearest city, town, village or hamlet, weighted so a city reaches farther than a hamlet"""

    def __init__(self, c):
        self.grid, self.info = {}, {}
        for pid, name, cls, lon, lat, ctx, region in c.execute(
                "SELECT id, name, cls, lon, lat, ctx, region FROM places WHERE cls IN (%s)" % ",".join("'%s'" % k for k in TOWNS)):
            self.grid.setdefault((math.floor(lon / CELL), math.floor(lat / CELL)), []).append((lon, lat, TOWNS[cls], pid))
            self.info[pid] = (name, ctx, region)

    def near(self, lon, lat):
        gx, gy = math.floor(lon / CELL), math.floor(lat / CELL)
        for reach in (2, 5):
            best = None
            for dx in range(-reach, reach + 1):
                for dy in range(-reach, reach + 1):
                    for tl, ta, wgt, pid in self.grid.get((gx + dx, gy + dy), ()):
                        d = km(lon, lat, tl, ta)
                        s = d / wgt
                        if best is None or s < best[0]:
                            best = (s, d, pid)
            if best:
                return best[2], best[1]
        return None, None


def stage_features(a):
    reg = load_regions(a.work)
    c = work_db(a.work)
    towns = Towns(c)
    rows, n, seen = [], 0, 0
    sql = "INSERT INTO raw VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    for p, g in read_features(sys.stdin):
        seen += 1
        if not p.get("name") and not p.get("name:en"):
            continue
        cl = classify(p, g, a.world)
        if not cl:
            continue
        name, alts = names_of(p)
        gi = geom_info(g)
        if not name or not gi:
            continue
        kind, rank, z = cl
        lon, lat, box = gi
        if box and kind in ("Lake", "Reservoir", "Glacier", "Park", "Nature reserve", "National park", "Protected area"):
            size = km(box[0], box[1], box[2], box[3])
            rank += int(min(16, max(0, 5 * math.log10(max(size, 0.1) / 0.5))))
        near, dist = towns.near(lon, lat)
        region = None if near else reg.ctx(lon, lat)[2]
        if kind in LINEAR_KINDS:
            grp = "%s|%s|%s" % (norm(name), kind, near if near else "r%s" % region)
        else:
            grp = None
        if not box:
            box = (lon, lat, lon, lat)
        rows.append((name, "\t".join(alts), kind, grp, rank, z, lon, lat, box[0], box[1], box[2], box[3], near, dist, region))
        n += 1
        if len(rows) >= 50000:
            c.executemany(sql, rows); rows = []
    c.executemany(sql, rows)
    c.commit()
    print("   %s things kept of %s read" % (format(n, ","), format(seen, ",")))


# ------------------------------------------------------------------ finish: one row per thing, best first
def zoom_for_box(w, s, e, n, z):
    span = max(e - w, (n - s) * 1.4, 1e-6)
    zz = int(math.floor(math.log2(360.0 / span))) + 1
    return max(3, min(z, zz, 17))


def stage_finish(a):
    reg = load_regions(a.work)
    c = work_db(a.work)
    t0 = time.time()
    print("   joining street and river pieces")
    c.execute("DROP TABLE IF EXISTS grouped")
    c.execute("""CREATE TABLE grouped AS
        SELECT MIN(name) AS name, MAX(alts) AS alts, kind, MAX(rank) + (CASE WHEN COUNT(*) > 30 THEN 4 WHEN COUNT(*) > 8 THEN 2 ELSE 0 END) AS rank,
               MAX(z) AS z, AVG(lon) AS lon, AVG(lat) AS lat, MIN(w) AS w, MIN(s) AS s, MAX(e) AS e, MAX(n) AS n,
               near, MIN(dist) AS dist, MAX(region) AS region
        FROM raw WHERE grp IS NOT NULL GROUP BY grp""")
    c.execute("""INSERT INTO grouped SELECT name, alts, kind, rank, z, lon, lat, w, s, e, n, near, dist, region
                 FROM raw WHERE grp IS NULL""")
    c.commit()
    towns = {pid: (name, ctx) for pid, name, ctx in c.execute(
        "SELECT id, name, ctx FROM places WHERE cls IN (%s)" % ",".join("'%s'" % k for k in TOWNS))}
    words_of = dict(c.execute("SELECT id, words FROM places WHERE cls IN (%s)" % ",".join("'%s'" % k for k in TOWNS)))
    region_cache = {}

    def region_text(rid):
        if rid not in region_cache:
            m = reg.meta.get(rid) or {}
            region_cache[rid] = m.get("short") or m.get("en") or m.get("name") or ""
        return region_cache[rid]

    tmp = a.out + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    o = sqlite3.connect(tmp)
    o.execute("PRAGMA journal_mode=OFF"); o.execute("PRAGMA synchronous=OFF"); o.execute("PRAGMA page_size=4096")
    o.executescript("""
      CREATE TABLE items(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, ctx TEXT, x INTEGER, y INTEGER,
        w INTEGER, s INTEGER, e INTEGER, n INTEGER, z INTEGER, rank INTEGER);
      CREATE VIRTUAL TABLE names USING fts5(name, place, content='', detail='none', columnsize=0,
        tokenize="unicode61 remove_diacritics 2", prefix='2 3');
      CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    print("   writing the index, most important first")
    # places and features together, ordered by rank, so the lowest ids are the ones most worth showing
    c.execute("DROP TABLE IF EXISTS ordered")
    c.execute("CREATE TABLE ordered(src TEXT, sid INTEGER, rank INTEGER)")
    batch = []
    for pid, cls, pop in c.execute("SELECT id, cls, pop FROM places").fetchall():
        batch.append(("p", pid, PLACE[cls][1] + pop_bonus(pop)))
    c.executemany("INSERT INTO ordered VALUES (?,?,?)", batch); batch = None
    c.execute("INSERT INTO ordered SELECT 'f', rowid, rank FROM grouped")
    c.commit()
    near_town = Towns(c)
    out_items, out_fts, nid = [], [], 0
    pc = c.cursor()
    kinds = {}
    for src, sid, rank in c.execute("SELECT src, sid, rank FROM ordered ORDER BY rank DESC, src, sid"):
        if src == "p":
            name, alts, cls, lon, lat, box, pop, ctx, words = pc.execute(
                "SELECT name, alts, cls, lon, lat, box, pop, ctx, words FROM places WHERE id=?", (sid,)).fetchone()
            label, _, z = PLACE[cls]
            b = json.loads(box) if box else None
            if b:
                z = zoom_for_box(b[0], b[1], b[2], b[3], z)
            place_words = words or ""
            if cls in SUB:                                  # Ballard -> Seattle, WA
                tp, d = near_town.near(lon, lat)
                if tp and tp in towns and towns[tp][0] != name:
                    tn, tctx = towns[tp]
                    ctx = ("near " if d > 3 else "") + ", ".join(x for x in (tn, tctx) if x)
                    place_words = tn + " " + place_words
            elif not ctx:
                tp, d = near_town.near(lon, lat)
                if tp in towns:
                    ctx = towns[tp][1]
            if cls in ("continent", "ocean") or ctx == name:
                ctx = ""
        else:
            name, alts, kind, rank_, lon, lat, z, boxs, near, dist, region = pc.execute(
                "SELECT name, alts, kind, rank, lon, lat, z, w || ',' || s || ',' || e || ',' || n, near, dist, region FROM grouped WHERE rowid=?",
                (sid,)).fetchone()
            label = kind
            b = [float(v) for v in boxs.split(",")]
            if b[2] - b[0] < 1e-7 and b[3] - b[1] < 1e-7:
                b = None
            else:
                z = zoom_for_box(b[0], b[1], b[2], b[3], z)
            if near in towns:
                tn, tctx = towns[near]
                pre = "near " if dist is not None and dist > 3 else ""
                ctx = pre + ", ".join(x for x in (tn, tctx) if x)
                place_words = tn + " " + (words_of.get(near) or "")
            else:
                ctx = region_text(region)
                place_words = ctx
        nid += 1
        kinds[label] = kinds.get(label, 0) + 1
        bi = [int(round(v * E5)) for v in b] if b else [None] * 4
        out_items.append((nid, name, label, ctx or "", int(round(lon * E5)), int(round(lat * E5)), bi[0], bi[1], bi[2], bi[3], z, rank))
        out_fts.append((nid, " ".join([name] + (alts.split("\t") if alts else [])), place_words))
        if len(out_items) >= 50000:
            o.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", out_items)
            o.executemany("INSERT INTO names(rowid, name, place) VALUES (?,?,?)", out_fts)
            out_items, out_fts = [], []
            if nid % 1000000 == 0:
                print("   %s written" % format(nid, ","), flush=True)
    o.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", out_items)
    o.executemany("INSERT INTO names(rowid, name, place) VALUES (?,?,?)", out_fts)
    o.execute("CREATE INDEX items_y ON items(y)")
    meta = {"built": time.strftime("%Y-%m-%d %H:%M"), "items": str(nid), "kinds": json.dumps(kinds, sort_keys=True),
            "sources": a.sources or ""}
    o.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
    o.commit()
    print("   optimizing the word index")
    o.execute("INSERT INTO names(names) VALUES ('optimize')")
    o.commit()
    o.execute("VACUUM")
    o.close()
    os.replace(tmp, a.out)
    print("   %s entries, %.1f GB, %d min" % (format(nid, ","), os.path.getsize(a.out) / 1e9, (time.time() - t0) / 60))
    top = sorted(kinds.items(), key=lambda kv: -kv[1])[:12]
    print("   most: " + ", ".join("%s %s" % (k, format(v, ",")) for k, v in top))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["regions", "places", "features", "finish"])
    ap.add_argument("--work", required=True)
    ap.add_argument("--world", action="store_true", help="features: the world overview (fewer kinds)")
    ap.add_argument("--append", action="store_true", help="regions: add to the ones already read")
    ap.add_argument("--out")
    ap.add_argument("--sources")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    if a.stage == "finish" and not a.out:
        ap.error("finish needs --out")
    {"regions": stage_regions, "places": stage_places, "features": stage_features, "finish": stage_finish}[a.stage](a)


if __name__ == "__main__":
    main()
