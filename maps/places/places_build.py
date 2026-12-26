#!/usr/bin/env python3
"""The map's "Show on map" data: places.geojsonl (points) and crops.geojsonl / croppts.geojsonl (2025 crop areas).
Called by places-build.sh, which downloads the sources and runs tippecanoe; run that, not this.

  places_build.py places --osm OSM.geojsonl --nid NID.csv --mrds MRDS.zip --fish FISH.csv --counties COUNTY.zip --out OUT.geojsonl
  places_build.py crops  --cdl CDL-NW.tif --work DIR --out-poly POLY.geojsonl --out-pts PTS.geojsonl

Each place is a point with c (category), n (name) and d (one line of detail), plus a tippecanoe minzoom.
Categories (the map page has the same list): hospital clinic dentist pharmacy fire police shelter community |
tap lake pond dam spring | food hardware fuel camp | fish boat mine. Crop areas: k = orchard | vineyard | berry.
"""
import argparse, csv, io, json, math, os, re, sys, zipfile
from collections import Counter, defaultdict

STATES = {"washington": "WA", "oregon": "OR", "idaho": "ID", "montana": "MT", "wa": "WA", "or": "OR", "id": "ID", "mt": "MT"}
BBOX = (-124.9, 41.9, -104.0, 49.1)          # the four states, with a little room
ACRE = 4046.86

csv.field_size_limit(10 ** 8)


def inside_bbox(lon, lat):
    return BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]


def num(x):
    try:
        v = float(str(x).replace(",", "").strip())
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def fmt_int(v):
    return "{:,}".format(int(round(v)))


# ------------------------------------------------------------------ geometry (no shapely needed)
def ring_area_m2(ring):
    """Area of a lon/lat ring in square meters (local equirectangular; fine for lakes and ponds)."""
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    kx, ky = 111320.0 * math.cos(lat0), 110540.0
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        s += (x1 * kx) * (y2 * ky) - (x2 * kx) * (y1 * ky)
    return abs(s) / 2


def poly_area(poly):
    return max(0.0, ring_area_m2(poly[0]) - sum(ring_area_m2(r) for r in poly[1:]))


def point_in_ring(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def point_in_poly(x, y, poly):
    return point_in_ring(x, y, poly[0]) and not any(point_in_ring(x, y, r) for r in poly[1:])


def rep_point(poly):
    """A point inside the polygon: the centroid if it's inside, else the middle of the widest crossing at that latitude."""
    ring = poly[0]
    a = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        f = x1 * y2 - x2 * y1
        a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
    if abs(a) < 1e-14:
        return ring[0]
    cx, cy = cx / (3 * a), cy / (3 * a)
    if point_in_poly(cx, cy, poly):
        return [cx, cy]
    for y in (cy, (cy + min(p[1] for p in ring)) / 2, (cy + max(p[1] for p in ring)) / 2):
        xs = []
        for r in poly:
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                if (y1 > y) != (y2 > y):
                    xs.append((x2 - x1) * (y - y1) / (y2 - y1) + x1)
        xs.sort()
        best = max(((xs[i + 1] - xs[i], (xs[i] + xs[i + 1]) / 2) for i in range(0, len(xs) - 1, 2)), default=None)
        if best:
            return [best[1], y]
    return ring[0]


def geom_point_area(g):
    """(point, area m2) for a GeoJSON Point / Polygon / MultiPolygon; area 0 for points."""
    t, c = g.get("type"), g.get("coordinates")
    if t == "Point":
        return c, 0.0
    if t == "Polygon":
        return rep_point(c), poly_area(c)
    if t == "MultiPolygon":
        areas = [poly_area(p) for p in c]
        i = max(range(len(c)), key=lambda k: areas[k])
        return rep_point(c[i]), sum(areas)
    return None, 0.0


# ------------------------------------------------------------------ OpenStreetMap places
FOOD = {"supermarket": "Supermarket", "convenience": "Convenience store", "greengrocer": "Produce", "butcher": "Butcher",
        "general": "General store", "farm": "Farm shop", "deli": "Deli", "bakery": "Bakery", "health_food": "Health food",
        "frozen_food": "Frozen food", "seafood": "Seafood", "wholesale": "Wholesale"}
HARDWARE = {"hardware": "Hardware store", "doityourself": "Home improvement", "agrarian": "Farm supply", "trade": "Building supply"}
SHELTER = {"basic_hut": "Basic hut", "lean_to": "Lean-to", "weather_shelter": "Weather shelter", "rock_shelter": "Rock shelter"}
SHELTER_SKIP = {"public_transport", "picnic_shelter", "gazebo", "pavilion", "field_shelter", "sun_shelter", "changing_rooms", "parking"}
COMMUNITY = {"community_centre": "Community center", "townhall": "Town hall", "library": "Library"}
NOT_STANDING = {"river", "stream", "canal", "ditch", "drain", "wastewater", "lock", "rapids", "basin", "moat",
                "reflecting_pool", "stream_pool", "fountain", "pool", "swimming_pool", "lagoon"}


def osm_category(t, is_area):
    a, hc, sh = t.get("amenity"), t.get("healthcare"), t.get("shop")
    if a == "hospital" or hc == "hospital":
        return "hospital"
    if a in ("clinic", "doctors") or hc in ("clinic", "doctor"):
        return "clinic"
    if a == "dentist" or hc == "dentist":
        return "dentist"
    if a == "pharmacy" or hc == "pharmacy":
        return "pharmacy"
    if a == "fire_station":
        return "fire"
    if a == "police":
        return "police"
    if a == "shelter":
        # Emergency help wants a roof you can get under: huts, lean-tos, weather shelters, and untyped ones (the tap says which);
        # not bus stops, picnic shelters, gazebos, pavilions or livestock field shelters
        if t.get("shelter_type") in SHELTER_SKIP or t.get("public_transport") or t.get("highway") == "bus_stop" or t.get("bus") == "yes":
            return None
        return "shelter"
    if t.get("social_facility") == "shelter":
        return "shelter"
    if a in COMMUNITY:
        return "community"
    if (a == "drinking_water" or t.get("man_made") == "water_tap") and t.get("drinking_water") != "no":
        return "tap"
    if t.get("natural") == "spring":
        return "spring"
    if sh in FOOD:
        return "food"
    if sh in HARDWARE:
        return "hardware"
    if a == "fuel":
        return "fuel"
    if t.get("tourism") == "camp_site":
        return "camp"
    if t.get("leisure") in ("slipway", "marina"):
        return "boat"
    if t.get("natural") == "water" or t.get("landuse") == "reservoir":
        if t.get("intermittent") == "yes" or t.get("seasonal") not in (None, "no") or t.get("tidal") == "yes":
            return None
        if t.get("water") in NOT_STANDING:
            return None
        return "water"           # sorted into lake / pond once the area is known
    return None


def addr(t):
    s = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
    city = t.get("addr:city")
    return ", ".join(x for x in (s, city) if x)


def osm_detail(c, t, acres):
    bits = []
    if c == "food":
        bits.append(FOOD.get(t.get("shop"), ""))
    elif c == "hardware":
        bits.append(HARDWARE.get(t.get("shop"), ""))
    elif c == "community":
        bits.append(COMMUNITY.get(t.get("amenity"), ""))
    elif c == "shelter":
        if t.get("social_facility") == "shelter":
            who = (t.get("social_facility:for") or "").replace(";", ", ").replace("_", " ")
            bits.append("Shelter (social services)" + (" for " + who if who else ""))
        else:
            bits.append(SHELTER.get(t.get("shelter_type"), "Shelter"))
    elif c == "hospital" and t.get("emergency") == "yes":
        bits.append("Emergency room")
    elif c == "clinic" and t.get("healthcare:speciality"):
        bits.append(t["healthcare:speciality"].replace(";", ", ").replace("_", " "))
    elif c == "boat":
        bits.append("Boat launch" if t.get("leisure") == "slipway" else "Marina")
    elif c == "camp":
        if t.get("fee") == "no":
            bits.append("No fee")
    elif c == "fuel":
        f = sorted({lab for k, lab in (("fuel:diesel", "diesel"), ("fuel:lpg", "propane"), ("fuel:propane", "propane")) if t.get(k) == "yes"})
        if f:
            bits.append("Also " + ", ".join(f))
    elif c == "tap":
        bits.append("Drinking water" + (" (seasonal)" if t.get("seasonal") not in (None, "no") else ""))
    elif c == "spring":
        bits.append("Untested water: treat before drinking")
    elif c in ("lake", "pond") and acres:
        kind = {"reservoir": "Reservoir", "pond": "Pond"}.get(t.get("water"), "Reservoir" if t.get("landuse") == "reservoir" else "")
        bits.append(", ".join(x for x in (kind, fmt_int(acres) + " acres" if acres >= 1 else "") if x))
    for k in ("operator",):
        if t.get(k) and t.get(k) != t.get("name"):
            bits.append(t[k])
    a = addr(t)
    if a:
        bits.append(a)
    if t.get("phone"):
        bits.append(t["phone"])
    if t.get("opening_hours"):
        bits.append(t["opening_hours"])
    return " · ".join(b for b in bits if b)[:240]


OSM_MINZOOM = {"hospital": 6, "fire": 8, "police": 9, "clinic": 10, "pharmacy": 10, "dentist": 11, "community": 10,
               "shelter": 12, "tap": 12, "spring": 11, "food": 10, "hardware": 10, "fuel": 10, "camp": 10, "boat": 10}


def read_osm(path):
    """osmium export -f geojsonseq output -> place features; also returns the named lakes for the fish matching."""
    out, lakes, seen, n_in = [], [], {}, Counter()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            try:
                ft = json.loads(line)
            except ValueError:
                continue
            g, t = ft.get("geometry") or {}, ft.get("properties") or {}
            if g.get("type") not in ("Point", "Polygon", "MultiPolygon"):
                continue
            c = osm_category(t, g.get("type") != "Point")
            if not c:
                continue
            pt, area = geom_point_area(g)
            if not pt or not inside_bbox(pt[0], pt[1]):
                continue
            name = (t.get("name") or t.get("brand") or "").strip()
            acres = area / ACRE if area else 0
            mz = OSM_MINZOOM.get(c, 10)
            if c == "water":
                if name:
                    c = "lake"
                    mz = 7 if acres >= 1000 else 9 if acres >= 100 else 11
                elif g.get("type") != "Point" and area >= ACRE:
                    c, mz = "pond", 12
                else:
                    continue
                name = (t.get("name") or "").strip()
            # the same place drawn twice (a point inside its own building outline): keep one
            if name:
                near = seen.setdefault((c, name.lower()), [])
                if any(abs(pt[0] - x) < 0.004 and abs(pt[1] - y) < 0.003 for x, y in near):   # within about 300 m
                    continue
                near.append((pt[0], pt[1]))
            d = osm_detail(c, t, acres)
            f2 = feature(pt, c, name, d, mz)
            out.append(f2)
            n_in[c] += 1
            if c in ("lake", "pond") and name:          # with the other names it goes by, for the fish matching
                alts = [x.strip() for k in ("alt_name", "official_name", "old_name", "short_name", "loc_name")
                        for x in (t.get(k) or "").split(";") if x.strip()]
                lakes.append((name, pt, acres, alts))
    return out, lakes, n_in


def feature(pt, c, name, d, mz):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(pt[0], 6), round(pt[1], 6)]},
            "properties": {k: v for k, v in (("c", c), ("n", name), ("d", d)) if v},
            "tippecanoe": {"minzoom": mz}}


# ------------------------------------------------------------------ CSV helpers
def open_csv_rows(path_or_bytes, name_hint=None):
    """Rows (dicts with lower-case keys) from a CSV, a zip holding one, or bytes. Skips a title line above the header."""
    if isinstance(path_or_bytes, bytes):
        raw = path_or_bytes
    elif zipfile.is_zipfile(path_or_bytes):
        z = zipfile.ZipFile(path_or_bytes)
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if name_hint:
            names.sort(key=lambda n: (name_hint not in n.lower(), len(n)))
        if not names:
            sys.exit("STOP: no CSV inside %s" % path_or_bytes)
        raw = z.read(names[0])
    else:
        raw = open(path_or_bytes, "rb").read()
    text = raw.decode("utf-8-sig", errors="replace")
    lines = text.splitlines(True)
    start = 0
    for i, l in enumerate(lines[:5]):                 # the NID file puts a title line above its header
        if re.search(r"(^|,)\"?(latitude|lat|site_name|release_location)\"?(,|$)", l, re.I):
            start = i
            break
    rdr = csv.DictReader(io.StringIO("".join(lines[start:])))
    for r in rdr:
        yield {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}


def pick(cols, *cands):
    """The first column whose name matches one of the candidates (case-insensitive), else None."""
    low = {c.lower(): c for c in cols}
    for c in cands:
        if c.lower() in low:
            return low[c.lower()]
    return None


# ------------------------------------------------------------------ National Inventory of Dams
def read_nid(path):
    out, cols, report = [], None, {}
    for r in open_csv_rows(path):
        if cols is None:
            cols = list(r.keys())
            C = {k: pick(cols, *v) for k, v in {
                "lat": ("latitude",), "lon": ("longitude",), "name": ("name", "damname", "dam name"),
                "state": ("state", "stateabbr", "statekey"), "storage": ("nidstorage", "nid storage (acre-ft)", "nid_storage"),
                "normal": ("normalstorage", "normal storage (acre-ft)"), "purposes": ("purposes", "purposeids"),
                "primary": ("primarypurpose", "primary purpose"), "hazard": ("hazardpotentialclassification", "hazard potential classification"),
                "height": ("nidheight", "damheight", "nid height (ft.)", "dam height (ft)"), "year": ("yearcompleted", "year completed"),
                "river": ("rivername", "riverorstreamname", "river or stream name"), "id": ("nidid", "nid id")}.items()}
            report = {k: v for k, v in C.items()}
            missing = [k for k in ("lat", "lon", "name") if not C[k]]
            if missing:
                sys.exit("STOP: the dams file has no %s column; its columns are: %s" % (", ".join(missing), ", ".join(cols[:40])))
        lat, lon = num(r.get(C["lat"])), num(r.get(C["lon"]))
        if lat is None or lon is None or not inside_bbox(lon, lat):
            continue
        st = (r.get(C["state"]) or "").strip().lower() if C["state"] else ""
        if C["state"] and STATES.get(st) is None:
            continue
        name = (r.get(C["name"]) or "").title().replace("'S ", "'s ")
        bits = []
        sto = num(r.get(C["storage"])) if C["storage"] else None
        if sto:
            bits.append("Storage %s acre-ft" % fmt_int(sto))
        pur = (r.get(C["purposes"]) or r.get(C["primary"]) or "") if (C["purposes"] or C["primary"]) else ""
        if pur:
            bits.append(", ".join(p.strip() for p in re.split(r"[;,]", pur) if p.strip()))
        hz = r.get(C["hazard"]) if C["hazard"] else ""
        if hz:
            bits.append("%s hazard" % hz)
        h = num(r.get(C["height"])) if C["height"] else None
        if h:
            bits.append("%s ft high" % fmt_int(h))
        y = num(r.get(C["year"])) if C["year"] else None
        if y and y > 1700:
            bits.append("built %d" % y)
        if C["river"] and r.get(C["river"]):
            bits.append(r[C["river"]].title())
        out.append(feature([lon, lat], "dam", name, " · ".join(bits)[:240], 7 if (sto or 0) >= 10000 else 9))
    return out, report


# ------------------------------------------------------------------ USGS mineral sites
def read_mrds(path):
    out = []
    C = None
    for r in open_csv_rows(path, name_hint="mrds"):
        if C is None:
            cols = list(r.keys())
            C = {k: pick(cols, *v) for k, v in {
                "lat": ("latitude",), "lon": ("longitude",), "name": ("site_name", "name"), "state": ("state",),
                "stat": ("dev_stat",), "c1": ("commod1",), "c2": ("commod2",), "c3": ("commod3",), "oper": ("oper_type",)}.items()}
            if not (C["lat"] and C["lon"]):
                sys.exit("STOP: the mineral sites file has no latitude/longitude columns; columns: %s" % ", ".join(cols[:40]))
        lat, lon = num(r.get(C["lat"])), num(r.get(C["lon"]))
        if lat is None or lon is None or not inside_bbox(lon, lat):
            continue
        if C["state"] and STATES.get((r.get(C["state"]) or "").strip().lower()) is None:
            continue
        com = []
        for k in ("c1", "c2", "c3"):
            if C[k] and r.get(C[k]):
                com += [x.strip() for x in r[C[k]].split(",") if x.strip()]
        seen, coms = set(), []
        for x in com:
            if x.lower() not in seen:
                seen.add(x.lower()); coms.append(x)
        stat = r.get(C["stat"]) if C["stat"] else ""
        bits = [b for b in (stat, ", ".join(coms[:5]), r.get(C["oper"]) if C["oper"] else "") if b]
        mz = 9 if stat and "producer" in stat.lower() else 11
        out.append(feature([lon, lat], "mine", r.get(C["name"], "") if C["name"] else "", " · ".join(bits)[:240], mz))
    return out


# ------------------------------------------------------------------ WDFW fish releases, placed at their lakes
# WDFW writes "BEAVER LK LTL (OKAN) T34"; OpenStreetMap writes "Little Beaver Lake". Both sides are reduced to the same
# set of canonical words (order ignored, lake/pond words dropped), with a few looser tries after that.
ABBR = {"lk": "lake", "lks": "lakes", "lake": "lake", "lakes": "lakes", "pd": "pond", "pds": "ponds", "res": "reservoir",
        "rsvr": "reservoir", "cr": "creek", "ck": "creek", "r": "river", "sl": "slough", "co": "county",
        "pk": "pk", "prk": "pk", "park": "pk", "peak": "pk",                 # WDFW's PK is a park or a peak; match either
        "mt": "mt", "mtn": "mt", "mount": "mt", "mountain": "mt", "st": "st", "saint": "st",
        "spr": "spring", "sprs": "springs", "spgs": "springs", "n": "north", "no": "north", "s": "south", "e": "east", "w": "west",
        "upr": "upper", "up": "upper", "lwr": "lower", "lw": "lower", "mid": "middle", "midl": "middle",
        "lt": "little", "ltl": "little", "lil": "little", "bg": "big", "ft": "fort", "jr": "junior", "isl": "island",
        "ph": "pothole", "phs": "potholes", "hrbr": "harbor", "1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth",
        "5th": "fifth"}
WATER_WORDS = {"lake", "lakes", "pond", "ponds", "reservoir", "the", "of", "and"}
MODIFIERS = {"upper", "lower", "middle", "north", "south", "east", "west"}   # parts of one lake group; "little"/"big" are other lakes
RUNNING = {"river", "creek", "slough", "hatchery", "hatch", "channel", "trib", "trb", "acclimation", "acclima", "accl", "net",
           "pens", "pen", "bay", "sound", "inlet", "canal", "ditch", "fork", "dam", "marina", "outfall", "rd", "evnt", "event"}
STREAM_CODE = re.compile(r"\d{1,2}\.\d{3,4}")       # WDFW stream catalog numbers ("SAMMAMISH TR 08.0104"): running water
NOT_A_LAKE = re.compile(r"boat (basin|ramp)|rel\.? ?site|release site")


def canon(w):
    w = ABBR.get(w, w)
    return w[:-1] if len(w) > 4 and w.endswith("s") and w not in ("lakes", "ponds", "springs", "potholes") else w


def name_key(s):
    """A lake name -> its canonical words, in order (used for OpenStreetMap names)."""
    s = s.lower().replace("&", " and ").replace("+", " and ").replace("'", "").replace("’", "")
    return [canon(w) for w in re.findall(r"[a-z0-9]+", s)]


def loc_keys(loc, county_prefixes):
    """A WDFW release location -> (keys to try, most exact first; township number or None; running water?)."""
    s = loc.lower()
    if STREAM_CODE.search(s) or NOT_A_LAKE.search(s):
        return [], None, True
    s = s.split("@")[0]                                    # "ROOSEVELT LK@KELLER FERRY NP": the lake, not the spot
    m = re.search(r"\bt(\d{1,2})\b", s)
    town = int(m.group(1)) if m else None
    extra = []
    for p in re.findall(r"\(([^)]*)\)?", s):           # (SNOH), (LINC/ADAM), (1), (UPPER), (MALTBY), (M-24-2)
        ws = re.findall(r"[a-z]+", p)
        if ws and not all(w[:4] in county_prefixes or len(w) <= 2 for w in ws):
            extra += [canon(w) for w in ws]
    s = re.sub(r"\([^)]*\)?", " ", s)
    words = name_key(s)
    if any(w in RUNNING for w in words):
        return [], town, True
    core = [w for w in words if w not in WATER_WORDS and not re.fullmatch(r"[ts]?\d+[a-z]?", w)]
    keys = []
    for ws in (core + extra, core, [w for w in core if w not in MODIFIERS]):
        k = frozenset(ws)
        if k and k not in keys:
            keys.append(k)
    return keys, town, False


def town_band(n):
    """Willamette Meridian township n north -> (south, north) latitude, with a little room."""
    s = 45.5196 + (n - 1) * 0.0869
    return s - 0.01, s + 0.0869 + 0.01


def read_counties(path):
    """Washington's counties (TIGER cartographic boundary zip) -> {name: [polygons]} using ogr."""
    from osgeo import ogr
    ogr.UseExceptions()
    ds = ogr.Open("/vsizip/" + path)
    if ds is None:
        sys.exit("STOP: can't open %s" % path)
    lyr = ds.GetLayer(0)
    out = {}
    for f in lyr:
        if f.GetField("STATEFP") != "53":
            continue
        g = json.loads(f.GetGeometryRef().ExportToJson())
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        xs = [p[0] for poly in polys for p in poly[0]]
        ys = [p[1] for poly in polys for p in poly[0]]
        out[f.GetField("NAME").lower()] = (polys, (min(xs), min(ys), max(xs), max(ys)))
    return out


def county_of(pt, counties, hint=None):
    order = ([hint] if hint in counties else []) + [k for k in counties if k != hint]
    for k in order:
        polys, (x0, y0, x1, y1) = counties[k]
        if x0 <= pt[0] <= x1 and y0 <= pt[1] <= y1 and any(point_in_poly(pt[0], pt[1], p) for p in polys):
            return k
    return None


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
STAGE = {"legals": "catchable size", "legal": "catchable size", "jumbo": "jumbo", "trophy": "trophy size"}


def fish_label(r):
    """'Rainbow' of type 'Trout/Kokanee' -> 'Rainbow trout'; 'Brown Trout' stays; 'Coho' of type 'Salmon' -> 'Coho salmon'."""
    sp, ty = (r.get("species") or "").strip(), (r.get("species_type") or "").strip().lower()
    s = sp or ty or "Fish"
    low = s.lower()
    if not any(w in low for w in ("trout", "kokanee", "salmon", "steelhead", "catfish", "muskie", "sturgeon")):
        if "trout" in ty:
            s += " trout"
        elif "salmon" in ty:
            s += " salmon"
    st = (r.get("lifestage") or "").strip().lower()
    if st:
        s += ", " + STAGE.get(st, st)
    return s[:1].upper() + s[1:].lower()


def iso_date(s):
    """'2026-11-30', '2026-11-30T00:00:00.000' or '11/30/2026 12:00:00 AM' -> '2026-11-30' (else '')."""
    s = (s or "").strip()
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", s)
    if m:
        return m.group(0)
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    return "%s-%02d-%02d" % (m.group(3), int(m.group(1)), int(m.group(2))) if m else ""


def read_fish(path, lakes, counties, years=5, log=None):
    """WDFW stocking releases of the last `years` years -> one mark per lake they could be placed at.
    lakes: (name, point, acres, other names) for Washington's named waters from OpenStreetMap."""
    import difflib
    # data.wa.gov's CSV header uses display names ("Release Location"); make them field names ("release_location")
    rows = [{re.sub(r"[^a-z0-9]+", "_", k).strip("_"): v for k, v in r.items()} for r in open_csv_rows(path)]
    if not rows:
        return [], {}
    need = [k for k in ("release_year", "release_location", "county") if k not in rows[0]]
    if need:
        sys.exit("STOP: the WDFW fish file has no %s column; its columns are: %s" % (", ".join(need), ", ".join(list(rows[0])[:30])))
    yr = [int(num(r.get("release_year")) or 0) for r in rows]
    last = max(yr)
    first = last - years + 1
    groups = defaultdict(list)
    for r, y in zip(rows, yr):
        if y >= first and (r.get("release_location") or "").strip():
            groups[(r["release_location"].strip(), (r.get("county") or "").strip().lower())].append(r)
    prefixes = {k[:4] for k in counties} | {"pend", "gray", "walla", "wall"}
    # every name a lake goes by -> its key; each lake's county worked out once
    idx = defaultdict(list)
    lake_county = {}
    by_county = defaultdict(list)
    for lk in lakes:
        name, pt, acres = lk[0], lk[1], lk[2]
        if not (-124.9 <= pt[0] <= -116.9 and 45.5 <= pt[1] <= 49.1):
            continue
        cty = county_of(pt, counties)
        lake_county[id(lk)] = cty
        keys = set()
        for nm in [name] + list(lk[3] if len(lk) > 3 else []):
            k = frozenset(w for w in name_key(nm) if w not in WATER_WORDS)
            if k:
                keys.add(k)
        for k in keys:
            idx[k].append(lk)
            by_county[cty].append((k, lk))

    def near_county(lk, cty):
        """Within 3 km of the county (50 km for a big reservoir, whose middle can sit well outside it); Washington lakes only."""
        if cty not in counties or lake_county.get(id(lk)) is None:
            return False
        if lake_county[id(lk)] == cty:
            return True
        lim = 3.0 if lk[2] < 1000 else 50.0
        x, y = lk[1]
        kx = 111.32 * math.cos(math.radians(y))
        x0, y0, x1, y1 = counties[cty][1]
        if not (x0 - lim / kx <= x <= x1 + lim / kx and y0 - lim / 111.0 <= y <= y1 + lim / 111.0):
            return False
        best = 1e9
        for poly in counties[cty][0]:
            for ring in poly:
                for (ax, ay), (bx, by) in zip(ring, ring[1:]):
                    ax, ay, bx, by = (ax - x) * kx, (ay - y) * 111.0, (bx - x) * kx, (by - y) * 111.0
                    dx, dy = bx - ax, by - ay
                    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
                    best = min(best, math.hypot(ax + t * dx, ay + t * dy))
        return best <= lim

    def pick(cands, town, kind, k):
        cands = list({id(c): c for c in cands}.values())
        if town and len(cands) > 1:                    # "BEAVER LK (OKAN) T34": the township gives the latitude
            lo, hi = town_band(town)
            cands = [c for c in cands if lo <= c[1][1] <= hi] or cands
        if kind and len(cands) > 1:                    # "CONCONULLY RES" vs "CONCONULLY LK", "LONGS PD" vs "LONG LK"
            cands = [c for c in cands if kind & set(name_key(c[0]))] or cands
        if len(cands) > 1:                             # its own name first (not another name it goes by), then the biggest
            cands.sort(key=lambda c: (frozenset(w for w in name_key(c[0]) if w not in WATER_WORDS) != k, -c[2]))
            close = all(abs(c[1][0] - cands[0][1][0]) < 0.025 and abs(c[1][1] - cands[0][1][1]) < 0.02 for c in cands)
            if close or cands[0][2] >= 4 * max(cands[1][2], 0.1):    # a cluster of lakes, or one clearly the big one
                cands = cands[:1]
        return cands

    def find(loc, county):
        keys, town, running = loc_keys(loc, prefixes)
        if running:
            return "running", []
        lw = name_key(re.sub(r"\([^)]*\)?", " ", loc.lower()))
        kind = ({"reservoir"} if "reservoir" in lw else {"pond", "ponds"} if {"pond", "ponds"} & set(lw)
                else {"lake", "lakes"} if {"lake", "lakes"} & set(lw) else None)
        best = []
        for k in keys:                                 # 1. same name, in the release's county
            inc = pick([c for c in idx.get(k, []) if not county or lake_county[id(c)] == county], town, kind, k)
            if len(inc) == 1:
                return "placed at their lake", inc
            if inc and not best:
                best = inc
        if best:
            return "ambiguous", best
        for k in keys:                                 # 2. the only lake of that name in or next to the county
            allc = pick([c for c in idx.get(k, []) if not county or near_county(c, county)], town, kind, k)
            if len(allc) == 1:
                return "placed at their lake (just over the county line)", allc
        if county and keys:                            # 3. a near spelling in the county ("LAVENDAR LK" -> Lavender Lake)
            want = " ".join(sorted(keys[0]))
            if len(want) >= 5:
                sc = sorted(((difflib.SequenceMatcher(None, want, " ".join(sorted(k))).ratio(), id(lk), lk)
                             for k, lk in by_county.get(county, [])), key=lambda x: -x[0])
                if sc and sc[0][0] >= 0.88 and (len(sc) == 1 or sc[1][0] < sc[0][0] - 0.04 or id(sc[1][2]) == sc[0][1]):
                    return "placed at their lake (near spelling)", [sc[0][2]]
        return "none", []

    stats = Counter()
    placed = {}                                         # one mark per lake, even when WDFW names it two ways
    unmatched = []
    for (loc, county), rs in sorted(groups.items()):
        how, got = find(loc, county)
        if how == "running":
            stats["river, saltwater or hatchery releases (not mapped)"] += 1
            continue
        if how in ("none", "ambiguous"):
            stats["ambiguous (several lakes of that name)" if how == "ambiguous" else "no lake of that name found"] += 1
            unmatched.append((loc, county, len(got)))
            continue
        stats[how] += 1
        lk = got[0]
        placed.setdefault((lk[0], lk[1][0], lk[1][1]), (lk, []))[1].extend(rs)
    out = []
    for (name, x, y), (lk, rs) in sorted(placed.items()):
        sp = Counter()
        lastd = ""
        for r in rs:
            sp[fish_label(r)] += int(num(r.get("number_released")) or 0)
            d = iso_date(r.get("release_end_date")) or iso_date(r.get("release_start_date"))
            lastd = max(lastd, d)
        bits = ["; ".join("%s %s" % (k, fmt_int(v)) for k, v in sp.most_common(4))]
        if re.match(r"\d{4}-\d\d-\d\d$", lastd):
            bits.append("last %d %s %s" % (int(lastd[8:10]), MONTHS[int(lastd[5:7]) - 1], lastd[:4]))
        d = "Stocked %d to %d: %s" % (first, last, " · ".join(bits))
        out.append(feature(lk[1], "fish", name, d[:240], 9))
    stats["lakes marked"] = len(out)
    if log:
        with open(log, "w", encoding="utf-8") as f:
            f.write("release_location\tcounty\tcandidates\n")
            for loc, county, n in unmatched:
                f.write("%s\t%s\t%d\n" % (loc, county, n))
    return out, stats


# ------------------------------------------------------------------ crops (2025 Cropland Data Layer)
CROPS = {  # code: (kind, name)
    66: ("orchard", "Cherries"), 67: ("orchard", "Peaches"), 68: ("orchard", "Apples"), 71: ("orchard", "Other tree crops (often hazelnuts)"),
    74: ("orchard", "Pecans"), 75: ("orchard", "Almonds"), 76: ("orchard", "Walnuts"), 77: ("orchard", "Pears"), 204: ("orchard", "Pistachios"),
    210: ("orchard", "Prunes"), 211: ("orchard", "Olives"), 212: ("orchard", "Oranges"), 72: ("orchard", "Citrus"), 215: ("orchard", "Avocados"),
    217: ("orchard", "Pomegranates"), 218: ("orchard", "Nectarines"), 220: ("orchard", "Plums"), 223: ("orchard", "Apricots"),
    69: ("vineyard", "Grapes"),
    55: ("berry", "Caneberries (raspberries, blackberries)"), 221: ("berry", "Strawberries"), 242: ("berry", "Blueberries"),
    250: ("berry", "Cranberries"), 207: ("berry", "Asparagus"),
}


def build_crops(cdl, work, out_poly, out_pts, min_acres=1.0):
    from osgeo import gdal, ogr, osr
    import numpy as np
    gdal.UseExceptions()
    src = gdal.Open(cdl)
    b = src.GetRasterBand(1)
    xs, ys = src.RasterXSize, src.RasterYSize
    drv = gdal.GetDriverByName("GTiff")
    keep = os.path.join(work, "crops-keep.tif")
    dst = drv.Create(keep, xs, ys, 1, gdal.GDT_Byte, ["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
    dst.SetGeoTransform(src.GetGeoTransform()); dst.SetProjection(src.GetProjection())
    ob = dst.GetRasterBand(1); ob.SetNoDataValue(0)
    lut = np.zeros(256, dtype=np.uint8)
    for code in CROPS:
        lut[code] = code
    step = 2048
    counts = Counter()
    for y in range(0, ys, step):
        h = min(step, ys - y)
        a = b.ReadAsArray(0, y, xs, h)
        o = lut[a.astype(np.uint8)]
        ob.WriteArray(o, 0, y)
        u, n = np.unique(o, return_counts=True)
        for k, v in zip(u, n):
            if k:
                counts[int(k)] += int(v)
    ob.FlushCache()
    print("   crop pixels found: " + ", ".join("%s %s" % (CROPS[k][1].split(" (")[0], fmt_int(v)) for k, v in counts.most_common()))
    # clumps under 5 pixels (about an acre) are mostly misclassified fields: fold them into their neighbors
    sv = os.path.join(work, "crops-sieved.tif")
    dsv = drv.Create(sv, xs, ys, 1, gdal.GDT_Byte, ["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
    dsv.SetGeoTransform(src.GetGeoTransform()); dsv.SetProjection(src.GetProjection())
    gdal.SieveFilter(ob, None, dsv.GetRasterBand(1), 5, 8)
    dsv.GetRasterBand(1).SetNoDataValue(0)
    dsv.FlushCache()
    gp = os.path.join(work, "crops-poly.gpkg")
    if os.path.exists(gp):
        os.remove(gp)
    vds = ogr.GetDriverByName("GPKG").CreateDataSource(gp)
    srs = osr.SpatialReference(); srs.ImportFromWkt(src.GetProjection())
    lyr = vds.CreateLayer("crops", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("code", ogr.OFTInteger))
    sb = dsv.GetRasterBand(1)
    gdal.Polygonize(sb, sb.GetMaskBand(), lyr, 0, [], callback=None)
    vds.SyncToDisk()
    wgs = osr.SpatialReference(); wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(srs, wgs)
    n_poly = n_pt = 0
    acres = Counter()
    with open(out_poly, "w", encoding="utf-8") as fp, open(out_pts, "w", encoding="utf-8") as fq:
        lyr.ResetReading()
        for f in lyr:
            code = f.GetField("code")
            if code not in CROPS:
                continue
            g = f.GetGeometryRef()
            ac = g.GetArea() / ACRE                    # Albers equal-area: square meters
            if ac < min_acres:
                continue
            kind, name = CROPS[code]
            acres[kind] += ac
            p = g.PointOnSurface()
            g = g.SimplifyPreserveTopology(15)
            g.Transform(tr); p.Transform(tr)
            props = {"k": kind, "crop": name, "ac": round(ac, 1)}
            fp.write(json.dumps({"type": "Feature", "geometry": json.loads(g.ExportToJson()), "properties": props}) + "\n")
            n_poly += 1
            if ac >= 2:
                fq.write(json.dumps({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(p.GetX(), 6), round(p.GetY(), 6)]},
                                     "properties": props, "tippecanoe": {"minzoom": 10 if ac < 40 else 8}}) + "\n")
                n_pt += 1
    print("   %s crop areas of %s acre or more (%s marked as places): %s" % (
        fmt_int(n_poly), min_acres, fmt_int(n_pt), ", ".join("%s %s acres" % (k, fmt_int(v)) for k, v in acres.most_common())))


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("places")
    p.add_argument("--osm", required=True); p.add_argument("--nid"); p.add_argument("--mrds"); p.add_argument("--fish")
    p.add_argument("--counties"); p.add_argument("--out", required=True); p.add_argument("--fish-log")
    c = sub.add_parser("crops")
    c.add_argument("--cdl", required=True); c.add_argument("--work", required=True)
    c.add_argument("--out-poly", required=True); c.add_argument("--out-pts", required=True)
    a = ap.parse_args()
    if a.cmd == "crops":
        build_crops(a.cdl, a.work, a.out_poly, a.out_pts)
        return
    feats, lakes, n = read_osm(a.osm)
    print("   OpenStreetMap: " + ", ".join("%s %s" % (k, fmt_int(v)) for k, v in sorted(n.items())))
    if a.nid:
        d, cols = read_nid(a.nid)
        feats += d
        print("   dams (National Inventory of Dams): %s" % fmt_int(len(d)))
        lost = [k for k, v in cols.items() if not v]
        if lost:
            print("   (dams file lacks: %s; those details are left out)" % ", ".join(lost))
    if a.mrds:
        m = read_mrds(a.mrds)
        feats += m
        print("   mineral sites (USGS MRDS): %s" % fmt_int(len(m)))
    if a.fish and a.counties:
        fsh, st = read_fish(a.fish, lakes, read_counties(a.counties), log=a.fish_log)
        feats += fsh
        print("   fish-stocking lakes (WDFW): " + ", ".join("%s %s" % (k, fmt_int(v)) for k, v in st.most_common()))
    with open(a.out, "w", encoding="utf-8") as f:
        for ft in feats:
            f.write(json.dumps(ft, ensure_ascii=False) + "\n")
    print("   %s places written" % fmt_int(len(feats)))


if __name__ == "__main__":
    main()
