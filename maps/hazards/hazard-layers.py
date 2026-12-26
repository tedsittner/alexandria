#!/usr/bin/env python3
"""Build the geologic hazard layers for the library map from Washington DNR's five data downloads.

    python3 hazard-layers.py                      # all five
    python3 hazard-layers.py volcano faults       # just these

Reads work/hazards/ger_portal_*.zip (saved by hand; see additions-fetch.py, item wa-hazards) and writes
staging/maps/layers/<name>.pmtiles, each with one layer of the same name:

  tsunami     modeled flood depth for each scenario, the studied hazard area, walking routes, assembly places, arrival times
  landslide   mapped landslides, debris fans, rockfall and recent slides, and the slopes modeled as likely to slide
  liquefy     how likely the ground is to turn soft in an earthquake (liquefaction)
  faults      active faults and folds, and earthquakes of magnitude 3 and up
  volcano     lahar, ash and near-volcano zones for the five Washington volcanoes, with what to do

Every feature has k (what it is), z (the zoom it shows from) and, where they apply, n (name), d (detail) and v (a number or class to color by).
Faults the state has withdrawn, and landslides it has taken off its own map, are left out. The unzipped data goes to
~/alx-scratch/hazards on the internal disk (about 5 GB) and is removed at the end. Finished layers are added to
work/additions/new-files.txt, so additions-push.sh sends them to the Pi. Needs ogr2ogr, tippecanoe and python3-gdal.
"""
import argparse, glob, json, multiprocessing, os, re, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "catalog"))
import sitecfg as S

SRC = os.path.join(S.WORKBENCH, "work", "hazards")
OUT = os.path.join(S.STAGING, "maps", "layers")
NEW_LIST = os.path.join(S.WORKBENCH, "work", "additions", "new-files.txt")
SCRATCH = os.path.expanduser("~/alx-scratch/hazards")


def clean(v):
    v = re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""
    return "" if v.lower() in ("<null>", "null", "none", "n/a", "unknown", "-9999") else v


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def first(p, *names):
    return next((clean(p[n]) for n in names if clean(p.get(n))), "")


# ---- one function per source layer: attributes -> (kind, {n, d, v}, first zoom), or None to leave the feature out
def tsu_area(p):
    return "area", {"n": first(p, "TSUNAMI_SCENARIO_NAME")}, 5


def tsu_depth(p):
    r = clean(p.get("DEPTH_RANGE_FT"))
    m = re.search(r"\d+(?:\.\d+)?", r)
    if not m or "exposed" in r.lower():
        return None
    return "depth", {"n": first(p, "TSUNAMI_SCENARIO_NAME"), "d": r, "v": float(m.group(0))}, 8


def tsu_route(p):
    return "route", {"n": first(p, "ROAD_NAME", "HIGHWAY_NAME")}, 9


def tsu_place(p):
    t = clean(p.get("SITE_TYPE"))
    safe = re.search(r"assembly|vertical|stair|shelter", t, re.I)
    return ("safe" if safe else "site"), {"n": first(p, "SITE_NAME"), "d": t}, 9 if safe else 11


def tsu_arrival(p):
    amp = num(p.get("MAX_AMPLITUDE_FT"))
    d = "first flooding wave after " + clean(p.get("INUNDATING_WAVE_ARRIVAL_TIME")) if clean(p.get("INUNDATING_WAVE_ARRIVAL_TIME")) else ""
    if amp and amp > 0:
        d += ("; " if d else "") + "highest wave about %g ft" % round(amp, 1)
    return ("arrival", {"n": first(p, "LOCATION"), "s": first(p, "TSUNAMI_SCENARIO_NAME"), "d": d}, 8) if d else None


def slide(kind, zoom, *name):
    def f(p):
        if clean(p.get("DISPLAY_ON_PORTAL")).lower() == "no":
            return None
        d = "; ".join(x for x in (clean(p.get("MATERIAL")), clean(p.get("MOVEMENT")), clean(p.get("RELATIVE_AGE")),
                                  "confidence: " + first(p, "CONFIDENCE", "DATA_CONFIDENCE").lower() if first(p, "CONFIDENCE", "DATA_CONFIDENCE") else "") if x)
        return kind, {"n": first(p, *name) if name else "", "d": d}, zoom
    return f


def liquefy(p):
    t = clean(p.get("LIQUEFACTION_SUSCEPT")).lower()
    v = {"high": 5, "moderate to high": 4, "moderate": 3, "low to moderate": 2, "low": 1, "very low to low": 0, "very low": 0}.get(t)
    if v is None and "peat" in t:
        v = 6
    return ("ground", {"d": t, "v": v}, 6) if v is not None else None         # bedrock, water and ice are left clear


def fault(p):
    return "fault", {"n": first(p, "FAULT_NAME"), "d": "; ".join(x for x in (clean(p.get("FAULT_TYPE")), clean(p.get("FAULT_AGE")),
                     clean(p.get("FAULT_CONFIDENCE"))) if x), "v": 1 if re.search("holocene", clean(p.get("FAULT_AGE")), re.I) else 0}, 5


def fold(p):
    return "fold", {"n": first(p, "FOLD_NAME"), "d": clean(p.get("FOLD_TYPE"))}, 6


def quake(p):
    m, z = num(p.get("EARTHQUAKE_MAGNITUDE")), num(p.get("EARTHQUAKE_DEPTH_KM"))
    if m is None or m < 3:
        return None
    return "quake", {"v": round(m, 1), "d": "%g miles deep" % round(z * 0.621371, 1) if z is not None and z > 0 else ""}, 6 if m >= 5 else 7 if m >= 4 else 9


def volcano(p):
    t = clean(p.get("HAZARD_TYPE"))
    return "zone", {"n": first(p, "VOLCANO"), "t": t, "d": clean(p.get("DEFINITION")),
                    "do": " ".join(x for x in (clean(p.get("WHATTODO%d" % i)) for i in range(1, 5)) if x)}, 4


# layer -> zip, last zoom, more tippecanoe options, [(database, table, fields that must exist, function)],
#          [(database, function that turns its grids into shapes)]
LAYERS = {
    "tsunami": ("tsunami_hazard", 14, [], [
        ("WGS_TSUNAMI_HAZARD.gdb", "TSU_HAZARD_AREAS", ["TSUNAMI_SCENARIO_NAME", "STUDY_TYPE"], tsu_area),
        ("WGS_TSUNAMI_HAZARD.gdb", "TSU_MIN_DEPTH", ["TSUNAMI_SCENARIO_NAME", "DEPTH_RANGE_FT"], tsu_depth),
        ("WGS_TSUNAMI_HAZARD.gdb", "TSU_EVAC_ROUTES", ["ROAD_NAME", "HIGHWAY_NAME"], tsu_route),
        ("WGS_TSUNAMI_HAZARD.gdb", "TSU_FACILITIES", ["SITE_TYPE", "SITE_NAME"], tsu_place),
        ("WGS_TSUNAMI_HAZARD.gdb", "TSU_ARRIVAL_TIME", ["LOCATION", "INUNDATING_WAVE_ARRIVAL_TIME", "MAX_AMPLITUDE_FT"], tsu_arrival)], [("TSU_RASTERS.gdb", "depth_grids")]),
    "landslide": ("landslide_database", 14, ["--coalesce-smallest-as-needed"], [
        ("Washington_State_Landslide_Inventory_Database.gdb", "Landslide_Compilation", ["LANDSLIDE_NAME", "DATA_CONFIDENCE"], slide("slide", 8, "LANDSLIDE_NAME")),
        ("Washington_State_Landslide_Inventory_Database.gdb", "Landslide_Deposit", ["MATERIAL", "MOVEMENT", "CONFIDENCE", "RELATIVE_AGE"], slide("slide", 8)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "SLIP_Landslides", [], slide("slide", 8)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "Scarps_and_Flanks", ["DISPLAY_ON_PORTAL"], slide("scarp", 11)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "Fans", [], slide("fan", 10)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "SLIP_Fans", [], slide("fan", 10)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "Rock_Fall_Deposits", [], slide("rockfall", 10)),
        ("Washington_State_Landslide_Inventory_Database.gdb", "Recent_Landslides", [], slide("recent", 7))], [("WGS_LS_SUSCEPTIBILITY.gdb", "slope_grids")]),
    "liquefy": ("ground_response", 13, ["--detect-shared-borders"], [
        ("ground_response.gdb", "liquefaction_susceptibility", ["LIQUEFACTION_SUSCEPT"], liquefy)], []),
    "faults": ("earthquakes_faults", 13, [], [
        ("WGS_Earthquakes_Faults.gdb", "QUATERNARY_ACTIVE_FAULTS", ["FAULT_NAME", "FAULT_AGE", "FAULT_TYPE", "FAULT_CONFIDENCE"], fault),
        ("WGS_Earthquakes_Faults.gdb", "active_folds", ["FOLD_NAME", "FOLD_TYPE"], fold),
        ("WGS_Earthquakes_Faults.gdb", "earthquakes_pnsn", ["EARTHQUAKE_MAGNITUDE", "EARTHQUAKE_DEPTH_KM"], quake)], []),
    "volcano": ("volcano_hazards", 12, [], [
        ("simple_volcanic_hazards.gdb", "volcanic_hazards_usgs", ["VOLCANO", "HAZARD_TYPE", "DEFINITION"], volcano)], []),
}


# show a feature from zoom z on. (Tippecanoe's own per-feature minzoom loses other features in the same tile: 2.49, Dec 2026.)
FROM_ZOOM = ["any"] + [["all", ["==", "z", z], [">=", "$zoom", z]] for z in range(4, 15)]


def unpack(name, dbs):
    """Unzip only the databases needed. -> {database: folder}"""
    z = os.path.join(SRC, "ger_portal_%s.zip" % name)
    if not os.path.isfile(z):
        sys.exit("STOP: %s is not there" % z)
    where = {}
    with zipfile.ZipFile(z) as f:
        for n in f.namelist():
            m = re.search(r"(?:^|/)([^/]+\.gdb)/[^/]+$", n)
            if m and m.group(1) in dbs:
                d = where.setdefault(m.group(1), os.path.join(SCRATCH, m.group(1)))
                os.makedirs(d, exist_ok=True)
                with f.open(n) as a, open(os.path.join(d, os.path.basename(n)), "wb") as b:
                    shutil.copyfileobj(a, b, 1 << 20)
    gone = set(dbs) - set(where)
    if gone:
        sys.exit("STOP: %s has no %s" % (z, ", ".join(gone)))
    return where


def fields(gdb, table):
    r = subprocess.run(["ogrinfo", "-ro", "-so", gdb, table], capture_output=True, text=True)
    if r.returncode:
        sys.exit("STOP: can't read %s in %s: %s" % (table, gdb, r.stderr.strip()))
    return set(re.findall(r"^(\w+): (?:String|Integer|Integer64|Real|Date|DateTime|Binary)\b", r.stdout, re.M))


def convert(gdb, table, need, fn, out):
    """One table -> GeoJSON lines appended to out. -> features written"""
    gone = set(need) - fields(gdb, table)
    if gone:
        sys.exit("STOP: %s has no field %s: the state changed its data, so this script needs a look" % (table, ", ".join(sorted(gone))))
    p = subprocess.Popen(["ogr2ogr", "-f", "GeoJSONSeq", "/vsistdout/", gdb, table, "-dim", "XY", "-t_srs", "EPSG:4326",
                          "-lco", "COORDINATE_PRECISION=6"], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    seen = n = 0
    for ln in p.stdout:
        ln = ln.strip().lstrip("\x1e")
        if not ln:
            continue
        seen += 1
        f = json.loads(ln)
        got = fn(f["properties"]) if f.get("geometry") else None
        if got:
            k, props, zoom = got
            f = {"type": "Feature", "geometry": f["geometry"],
                 "properties": dict({"k": k, "z": zoom}, **{a: b for a, b in props.items() if b not in ("", None)})}
            out.write(json.dumps(f, separators=(",", ":"), ensure_ascii=False) + "\n")
            n += 1
    if p.wait():
        sys.exit("STOP: ogr2ogr failed on %s" % table)
    if not n:
        sys.exit("STOP: nothing usable in %s (%d features read)" % (table, seen))
    print("  %-36s %8d of %d" % (table, n, seen), flush=True)
    return n


# ---- grids -> shapes, one window at a time, so that no single shape gets enormous
WIN = 1500                                        # cells a side
SLOPE_FT = 30                                     # the slope grids have 3 ft cells; the map needs far less
_open = {}                                        # per process: what this worker has open


def grid(gdb, want):
    """The database's one grid whose name matches want."""
    from osgeo import gdal
    gdal.UseExceptions()
    subs = [n for n, _ in gdal.OpenEx(gdb, gdal.OF_RASTER).GetSubDatasets()]
    got = [n for n in subs if re.search(want, n.rsplit(":", 1)[-1], re.I)]
    if len(got) != 1:
        sys.exit("STOP: %d grids match %s in %s: %s" % (len(got), want, gdb, ", ".join(subs)))
    return got[0]


def shapes(arr, gt, wkt, prop):
    """An array of classes (0 = nothing) -> GeoJSON lines. prop: class -> properties. Specks under 4 cells join their surroundings."""
    from osgeo import gdal, ogr, osr
    if not arr.any():
        return []
    h, w = arr.shape
    m = gdal.GetDriverByName("MEM").Create("", w, h, 1, gdal.GDT_Byte)
    m.SetGeoTransform(gt)
    m.SetProjection(wkt)
    band = m.GetRasterBand(1)
    band.WriteArray(arr)
    gdal.SieveFilter(band, None, band, 4, 4)
    src, dst = osr.SpatialReference(wkt=wkt), osr.SpatialReference()
    dst.ImportFromEPSG(4326)
    for r in (src, dst):
        r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    turn = osr.CoordinateTransformation(src, dst)
    mem = (ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")).CreateDataSource("x")
    lay = mem.CreateLayer("x", src, ogr.wkbPolygon)
    lay.CreateField(ogr.FieldDefn("c", ogr.OFTInteger))
    gdal.Polygonize(band, band, lay, 0)           # the band as its own mask: class 0 makes no shapes
    out = []
    for f in lay:
        g = f.GetGeometryRef()
        g.Transform(turn)
        out.append('{"type":"Feature","geometry":%s,"properties":%s}' % (
            g.ExportToJson(["COORDINATE_PRECISION=6"]), json.dumps(prop(f.GetField("c")), separators=(",", ":"))))
    return out


def windows(ds):
    return [(x, y, min(WIN, ds.RasterXSize - x), min(WIN, ds.RasterYSize - y))
            for y in range(0, ds.RasterYSize, WIN) for x in range(0, ds.RasterXSize, WIN)]


def corner(gt, x, y):
    return (gt[0] + x * gt[1], gt[1], 0, gt[3] + y * gt[5], 0, gt[5])


def slope_open(name):
    from osgeo import gdal
    gdal.UseExceptions()
    if name not in _open:
        _open[name] = gdal.Warp("", name, format="VRT", xRes=SLOPE_FT, yRes=SLOPE_FT, resampleAlg="mode")
    return _open[name]


def slope_window(job):
    kind, name, (x, y, w, h) = job
    ds = slope_open(name)
    a = ds.GetRasterBand(1).ReadAsArray(x, y, w, h)
    a[(a != 2) & (a != 3)] = 0
    return shapes(a, corner(ds.GetGeoTransform(), x, y), ds.GetProjection(), lambda c: {"k": kind, "z": 10 if c == 3 else 12, "v": c})


def run(jobs, fn, label, out):
    n = 0
    _open.clear()                                 # each worker opens its own copy: a shared one would mix up their reads
    with multiprocessing.Pool(min(8, os.cpu_count() or 2)) as pool:
        for got in pool.imap_unordered(fn, jobs):
            n += len(got)
            out.writelines(x + "\n" for x in got)
    if not n:
        sys.exit("STOP: nothing usable in the grid %s" % label)
    print("  %-36s %8d shapes from the grid" % (label, n), flush=True)


def slope_grids(where, out):
    gdb = where["WGS_LS_SUSCEPTIBILITY.gdb"]
    for kind in ("shallow", "deep"):
        name = grid(gdb, "^WASLID_%s_SUSCEPTIBILITY$" % kind)
        run([(kind, name, w) for w in windows(slope_open(name))], slope_window, "slopes, " + kind, out)


# the grid's name, the scenario's name in the state's tables, and what the map calls it
SCENARIOS = [("Seattle_Fault", "Seattle Fault", "Seattle Fault large magnitude scenario"), ("Cascadia", "Cascadia", "Cascadia subduction zone M9.0"),
             ("Alaska", "Alaska", "Alaska subduction zone M9.2")]
DEEPEST = 60                                      # feet; deeper cells at the edge are harbor, not flooded land


def water(ds):
    """Sea, lakes and rivers from OpenStreetMap, in the grid's coordinates. -> file. The sea comes from the shoreline
    file the street map build keeps (work/planetiler), lakes, rivers and piers from the library's Washington and Oregon map data (the grids reach into Oregon)."""
    sea = sorted(glob.glob(os.path.join(S.WORKBENCH, "work", "planetiler", "**", "water-polygons-split-3857.zip"), recursive=True))
    osm = [sorted(glob.glob(os.path.join(S.STAGING, "maps", st + "-*.osm.pbf"))) for st in ("washington", "oregon")]
    if not sea or not all(osm):
        sys.exit("STOP: need work/planetiler/**/water-polygons-split-3857.zip and, in staging/maps, washington-*.osm.pbf and oregon-*.osm.pbf")
    with zipfile.ZipFile(sea[-1]) as z:
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
    out = os.path.join(SCRATCH, "water.gpkg")
    prj = os.path.join(SCRATCH, "grid.prj")
    with open(prj, "w") as f:
        f.write(ds.GetProjection())
    base = ["ogr2ogr", "-q", "-f", "GPKG", "-t_srs", prj, "-spat_srs", "EPSG:4326", "-spat", "-125.2", "45.4", "-121.8", "49.2",
            "-nln", "water", "-nlt", "PROMOTE_TO_MULTI"]
    subprocess.run(base + ["-select", "", out, "/vsizip/%s/%s" % (sea[-1], shp)], check=True)
    for f in osm:
        subprocess.run(base + ["-append", "-where", "natural = 'water' OR man_made = 'pier'", out, f[-1], "multipolygons"], check=True)
    return out


def cut_out(name, gdb, wet, word):
    """One grid of 0 = leave out, 1 = flooded land, 2 = water, over the whole depth grid. -> file
    The state drew depth shapes for some places only. Its depth grids cover the rest, but they include open water, so a
    cell counts only on land, inside the state's own hazard area for that scenario and outside the shapes it drew."""
    from osgeo import gdal
    gdal.UseExceptions()
    gdal.SetCacheMax(1 << 30)
    ds = gdal.Open(name)
    out = os.path.join(SCRATCH, "cut-%s.tif" % word.split()[0])
    m = gdal.GetDriverByName("GTiff").Create(out, ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Byte, ["COMPRESS=LZW", "TILED=YES", "BIGTIFF=IF_SAFER"])
    m.SetGeoTransform(ds.GetGeoTransform())
    m.SetProjection(ds.GetProjection())
    whole = "CHUNKYSIZE=%d" % ds.RasterYSize      # one go over the large shapes, not one per strip
    vec, w = gdal.OpenEx(gdb, gdal.OF_VECTOR), gdal.OpenEx(wet, gdal.OF_VECTOR)
    like = "TSUNAMI_SCENARIO_NAME LIKE '%" + word + "%'"
    for src, table, burn, only in ((vec, "TSU_HAZARD_AREAS", 1, like + " AND STUDY_TYPE NOT ILIKE '%maritime%'"), (vec, "TSU_MIN_DEPTH", 0, like),
                                   (w, "water", 2, None)):
        lay = src.GetLayerByName(table)
        lay.SetAttributeFilter(only)
        gdal.RasterizeLayer(m, [1], lay, burn_values=[burn], options=[whole] + (["ALL_TOUCHED=TRUE"] if burn == 2 else []))
    m = None
    return out


def around(a, r):
    """The sum of a over the square of cells within r of each cell."""
    import numpy as np
    t = np.pad(np.cumsum(np.cumsum(np.pad(a.astype(np.float64), r), 0), 1), ((1, 0), (1, 0)))
    n = 2 * r + 1
    return t[n:, n:] - t[:-n, n:] - t[n:, :-n] + t[:-n, :-n]


NEAR, WIDE = 4, 30                                # cells of about 29 ft: the strip beside the water, and the ground to compare it with


def depth_window(job):
    import numpy as np
    from osgeo import gdal
    gdal.UseExceptions()
    name, cut, label, (x, y, w, h) = job
    for f in (name, cut):
        if f not in _open:
            _open[f] = gdal.Open(f)
    ds = _open[name]
    if not (_open[cut].GetRasterBand(1).ReadAsArray(x, y, w, h) == 1).any():
        return []
    x0, y0 = max(0, x - WIDE), max(0, y - WIDE)   # read a margin, so the windows' edges are judged like everywhere else
    x1, y1 = min(ds.RasterXSize, x + w + WIDE), min(ds.RasterYSize, y + h + WIDE)
    m = _open[cut].GetRasterBand(1).ReadAsArray(x0, y0, x1 - x0, y1 - y0)
    a = ds.GetRasterBand(1).ReadAsArray(x0, y0, x1 - x0, y1 - y0)
    ok = (m == 1) & (a > 0) & (a <= DEEPEST)
    # Wharves and fill count as land in the shoreline but hold the harbor's depth in the grid. Beside the water, a cell far
    # deeper than the flooded ground behind it (or deep with no flooded ground behind it) is harbor, not flooding.
    shore = around(m == 2, NEAR) > 0.5
    inland = ok & ~shore
    n = around(inland, WIDE)
    mean = around(np.where(inland, a, 0), WIDE) / np.maximum(n, 1)
    ok &= ~(shore & (a > np.where(n > 0.5, mean + 12, 9)))
    c = np.zeros(a.shape, dtype=np.uint8)
    c[ok] = np.ceil(a[ok] / 3).astype(np.uint8)
    c = c[y - y0:y - y0 + h, x - x0:x - x0 + w]
    return shapes(np.ascontiguousarray(c), corner(ds.GetGeoTransform(), x, y), ds.GetProjection(),
                  lambda c: {"k": "depth", "z": 8, "n": label, "d": "%d - %d" % (c * 3 - 3, c * 3), "v": c * 3 - 3})


def depth_grids(where, out):
    from osgeo import gdal
    wet = None
    for g, word, label in SCENARIOS:
        name = grid(where["TSU_RASTERS.gdb"], "(?=.*flowdepth)(?=.*%s)" % g)
        wet = wet or water(gdal.Open(name))
        cut = cut_out(name, where["WGS_TSUNAMI_HAZARD.gdb"], wet, word)
        run([(name, cut, label, w) for w in windows(gdal.Open(name))], depth_window, "depths, " + label, out)


def build(name):
    zname, maxz, extra, tables, grids = LAYERS[name]
    print("== %s" % name, flush=True)
    where = unpack(zname, {t[0] for t in tables + grids})
    lines, tiles = os.path.join(SCRATCH, name + ".geojsonl"), os.path.join(SCRATCH, name + ".pmtiles")
    with open(lines, "w", encoding="utf-8") as out:
        for db, table, need, fn in tables:
            convert(where[db], table, need, fn, out)
        for db, fn in grids:
            globals()[fn](where, out)
    minz = 4 if name == "volcano" else 5
    size = ["--no-tile-size-limit", "--no-feature-limit"] if name == "volcano" else ["--drop-densest-as-needed"] if not extra or "coalesce" not in extra[0] else []
    subprocess.run(["tippecanoe", "--force", "--quiet", "--read-parallel", "-o", tiles, "-l", name, "-n", name, "-Z%d" % minz, "-z%d" % maxz,
                    "-t", SCRATCH, "-r1", "-j", json.dumps({name: FROM_ZOOM})] + size + extra + [lines], check=True)
    with open(tiles, "rb") as f:
        h = f.read(127)
    if h[:7] != b"PMTiles" or h[7] != 3:
        sys.exit("STOP: %s is not a PMTiles file" % tiles)
    os.makedirs(OUT, exist_ok=True)
    dst = os.path.join(OUT, name + ".pmtiles")
    shutil.copyfile(tiles, dst + ".part")
    os.replace(dst + ".part", dst)
    print("  -> %s, %.1f MB, zoom %d-%d" % (dst, os.path.getsize(dst) / 1e6, h[100], h[101]), flush=True)
    rel = "maps/layers/%s.pmtiles" % name
    have = open(NEW_LIST).read().split("\n") if os.path.exists(NEW_LIST) else []
    if rel not in have:
        os.makedirs(os.path.dirname(NEW_LIST), exist_ok=True)
        with open(NEW_LIST, "a") as f:
            f.write(rel + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("layers", nargs="*", metavar="LAYER", help="which to build: %s (default: all)" % ", ".join(LAYERS))
    a = ap.parse_args()
    bad = [x for x in a.layers if x not in LAYERS]
    if bad:
        sys.exit("STOP: no layer called %s" % ", ".join(bad))
    if not os.path.isfile(os.path.join(S.WORKBENCH, ".alexandria-workbench")):
        sys.exit("STOP: the workbench drive isn't mounted at %s" % S.WORKBENCH)
    try:
        from osgeo import gdal, gdal_array        # noqa: F401  the grids need GDAL's Python side
    except ImportError as e:
        sys.exit("STOP: %s (sudo apt-get install -y python3-gdal)" % e)
    for t in ("ogr2ogr", "ogrinfo", "tippecanoe"):
        if not shutil.which(t):
            sys.exit("STOP: %s is not installed" % t)
    os.makedirs(SCRATCH, exist_ok=True)
    try:
        for name in a.layers or LAYERS:
            build(name)
            for x in os.listdir(SCRATCH):
                p = os.path.join(SCRATCH, x)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)


if __name__ == "__main__":
    main()
