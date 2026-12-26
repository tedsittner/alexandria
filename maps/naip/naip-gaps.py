#!/usr/bin/env python3
"""Find holes in a state's NAIP map tiles, say why each one is there, and fill the ones an older year can fill.

  python3 naip-gaps.py id            report only: reads the tile folder and AWS folder listings; downloads no photos
  python3 naip-gaps.py id --fill     fill the fillable holes, rebuild only the tiles around them, repack the .pmtiles

Reads /mnt/workbench/imagery/<st>/vrt/keys.txt (the photos the build used) and the zoom-13 tiles in
/mnt/workbench/imagery/tiles/<st>-z16-xyz/13. A hole is a missing tile with tiles on both sides of it in the same
row. For each hole it works out which quarter-quad photo should cover it:
  - not in the build's list: NAIP has no photo there for that year
  - in the list but empty there: the photo covers only part of its square
Holes where no year on AWS has a photo are another state poking into the row (or the state's own edge): left alone.
A patch with photos missing that an older year has is fillable: the older photos fill only the empty pixels.

--fill (needs the statewide picture warp/<st>-z16.tif and the tile folder; about an hour, mostly the repack):
  1. fetches the older photos (a few dozen, at 1.2 m like the rest) into <st>/fill/src
  2. draws them on the web map's grid over each patch, cut to the state line
  3. combines them with the picture: the older photo shows only where the picture is empty
  4. makes the zoom-16 tiles for those spots and rebuilds the lower zooms above them; every tile it replaces is moved
     to <st>/fill/old-tiles (nothing is deleted)
  5. packs a new .mbtiles and .pmtiles, puts it in staging, updates its MANIFEST.sha256 line (backup first) and lists
     it for additions-push.sh
Safe to rerun: finished parts are kept.
"""
import collections, hashlib, json, math, os, re, shutil, subprocess, sys, time


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env), or None outside the repo."""
    d = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(d, "catalog", "sitecfg.py")):
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)
    sys.path.insert(0, os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()
WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", os.path.join(WORKBENCH, "staging"))

IMG = os.path.join(WORKBENCH, "imagery")
PUSHLIST = os.path.join(WORKBENCH, "work/additions/new-files.txt")
Z = 13
R = 20037508.342789244
Z16 = 2.388657133579254


def tile_center(x, y, z):
    n = 2 ** z
    lon = (x + 0.5) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / n))))
    return lon, lat


def qq_id(lon, lat, orient):
    """lon/lat -> 'AAOOOnn_q' (block named by its SE corner; 64 quads; quarters ne/nw/se/sw) for one numbering order."""
    aa, ooo = math.floor(lat), math.floor(-lon)
    fy = (aa + 1 - lat) * 8           # 0..8 from the north edge
    fx = (lon + ooo + 1) * 8          # 0..8 from the west edge
    r, c = int(fy), int(fx)
    if r > 7 or c > 7:
        return None
    from_s, from_e, colmajor = orient
    rr = 7 - r if from_s else r
    cc = 7 - c if from_e else c
    n = (cc * 8 + rr if colmajor else rr * 8 + cc) + 1
    q = ("n" if fy - r < 0.5 else "s") + ("w" if fx - c < 0.5 else "e")
    return "%02d%03d%02d_%s" % (aa, ooo, n, q)


def qq_bounds(q, orient):
    """'AAOOOnn_q' -> (west, south, east, north) in degrees, for the numbering order qq_id uses."""
    aa, ooo, n, quarter = int(q[0:2]), int(q[2:5]), int(q[5:7]) - 1, q[8:]
    from_s, from_e, colmajor = orient
    rr, cc = (n % 8, n // 8) if colmajor else (n // 8, n % 8)
    r = 7 - rr if from_s else rr
    c = 7 - cc if from_e else cc
    north = aa + 1 - r / 8.0 - (0 if quarter[0] == "n" else 1 / 16.0)
    west = -(ooo + 1) + c / 8.0 + (0 if quarter[1] == "w" else 1 / 16.0)
    return west, north - 1 / 16.0, west + 1 / 16.0, north


def merc(lon, lat):
    return lon * R / 180.0, math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137.0


def aws_ls(path):
    return subprocess.run(["aws", "s3", "ls", "--request-payer", "requester", "s3://naip-visualization/" + path],
                          capture_output=True, text=True).stdout


def run(cmd, **kw):
    r = subprocess.run(cmd, **kw)
    if r.returncode:
        sys.exit("STOP: %s failed (exit %d)" % (cmd[0], r.returncode))
    return r


# ---------------------------------------------------------------- finding the holes
def analyse(st, say):
    keys = [l.strip() for l in open(os.path.join(IMG, st, "vrt", "keys.txt")) if l.strip()]
    year, res = open(os.path.join(IMG, st, "vrt", "year.txt")).read().split()
    have = {}
    for k in keys:
        m = re.match(r"m_(\d{7})_(ne|nw|se|sw)_", os.path.basename(k))
        if m:
            have[m.group(1) + "_" + m.group(2)] = k
    tdir = os.path.join(IMG, "tiles", "%s-z16-xyz" % st, str(Z))
    occ = set()
    for xs in os.listdir(tdir):
        for f in os.listdir(os.path.join(tdir, xs)):
            if f.endswith(".webp"):
                occ.add((int(xs), int(f[:-5])))
    rows = collections.defaultdict(list)
    for x, y in occ:
        rows[y].append(x)
    holes = []
    for y, xs in rows.items():
        s = set(xs)
        holes += [(x, y) for x in range(min(xs) + 1, max(xs)) if x not in s]
    # which numbering order fits: every tile counts (inside the state nearly every photo exists, so only the edges
    # tell the orders apart); ties go to the order under which the holes fall on photos that aren't listed
    orients = [(a, b, c) for a in (False, True) for b in (False, True) for c in (False, True)]
    cent = {t: tile_center(t[0], t[1], Z) for t in occ}
    score = {o: sum(1 for t in occ if qq_id(*cent[t], o) in have) / len(occ) for o in orients}
    hscore = {o: sum(1 for h in holes if qq_id(*tile_center(h[0], h[1], Z), o) not in have) / max(1, len(holes)) for o in orients}
    ranked = sorted(orients, key=lambda o: (round(score[o], 4), hscore[o]), reverse=True)
    best, second = ranked[0], ranked[1]
    clear = score[best] > 0.97 and score[best] - score[second] > 0.002
    say("%s %s (%s): %d photos listed, %d tiles at zoom %d" % (st.upper(), year, res, len(have), len(occ), Z))
    say("quarter-quad numbering check: %.2f%% of existing tiles fall on a listed photo (next best order %.2f%%)%s" % (
        100 * score[best], 100 * score[second], "" if clear else "  <- not clear-cut: the list below can't be trusted"))
    # Holes at the pixel level (zoom 13, about 19 m): transparent pixels with picture on both sides in the same row,
    # inside the state line. Whole missing tiles and strips narrower than a tile both show up this way.
    counts, tiles_of, samples = scan_pixels(st, best)
    poly = load_polygon(os.path.join(IMG, "boundaries", "%s.geojson" % st))
    keep = []
    for code, n in counts.items():
        if n < 20:                                     # under about 0.005 km2: seams and specks
            continue
        pts = samples[code]
        inside = sum(1 for lon, lat in pts if in_polygon(lon, lat, poly)) if poly else len(pts)
        if inside >= max(3, len(pts) * 0.3):
            keep.append(code)
    ids = {decode(c): c for c in keep}
    # the newest older photo for every square with holes
    older = {}
    want = set(ids)
    if want:
        yl = aws_ls("%s/" % st)
        years = sorted({w.strip("/") for w in yl.split() if re.fullmatch(r"\d{4}/", w)} - {year}, reverse=True)
        blocks = sorted({q[:5] for q in want})
        for yr in years:
            for rf in sorted(w.strip("/") for w in aws_ls("%s/%s/" % (st, yr)).split() if re.fullmatch(r"\d+cm/", w)):
                for b in blocks:
                    for name in re.findall(r"(m_\d{7}_(?:ne|nw|se|sw)_\S+\.tif)", aws_ls("%s/%s/%s/rgb/%s/" % (st, yr, rf, b))):
                        q = name[2:9] + "_" + name[10:12]
                        if q in want and q not in older:
                            older[q] = "%s/%s/%s/rgb/%s/%s" % (st, yr, rf, b, name)
            if want <= set(older):
                break
    # squares that touch each other make one group
    qs = sorted(ids)
    parent = {q: q for q in qs}
    def root(q):
        while parent[q] != q:
            parent[q] = parent[parent[q]]; q = parent[q]
        return q
    bb = {q: qq_bounds(q, best) for q in qs}
    for i, a in enumerate(qs):
        for b in qs[i + 1:]:
            A_, B_ = bb[a], bb[b]
            if A_[0] <= B_[2] + 1e-6 and B_[0] <= A_[2] + 1e-6 and A_[1] <= B_[3] + 1e-6 and B_[1] <= A_[3] + 1e-6:
                parent[root(a)] = root(b)
    groups = collections.defaultdict(list)
    for q in qs:
        groups[root(q)].append(q)
    info = []
    for g in sorted(groups.values(), key=lambda g: -sum(counts[ids[q]] for q in g)):
        tl = sorted({t for q in g for t in tiles_of[ids[q]]})
        info.append({"tiles": tl, "missing": [q for q in g if q not in have], "empty": [q for q in g if q in have],
                     "fill": [q for q in g if q in older],
                     "km2": sum(counts[ids[q]] * area_px(samples[ids[q]][0][1]) for q in g) / 1e6})
    say("holes inside the state line: %d squares in %d groups, %.1f km2" % (len(qs), len(info), sum(i["km2"] for i in info)))
    for n, i in enumerate(info, 1):
        w = min(bb[q][0] for q in i["missing"] + i["empty"]); e = max(bb[q][2] for q in i["missing"] + i["empty"])
        s_ = min(bb[q][1] for q in i["missing"] + i["empty"]); nn = max(bb[q][3] for q in i["missing"] + i["empty"])
        nofill = len(i["missing"]) + len(i["empty"]) - len(i["fill"])
        say("  group %d: %.2f km2, %.3f to %.3f W, %.3f to %.3f N - %d squares with no %s photo, %d with a partial one - %s"
            % (n, i["km2"], -w, -e, s_, nn, len(i["missing"]), year, len(i["empty"]),
               ("FILLABLE from older years (%d photos)%s" % (len(i["fill"]), ", %d squares have none in any year" % nofill if nofill else ""))
               if i["fill"] else "no photo in any year: can't be filled"))
    return dict(year=year, have=have, orient=best, clear=clear, patches=info, older=older)


def scan_pixels(st, orient):
    """-> {square code: hole pixels}, {code: [zoom-13 tiles]}, {code: [up to 30 (lon, lat)]} from the zoom-13 tiles' alpha."""
    from osgeo import gdal
    import numpy as np
    gdal.UseExceptions()
    tdir = os.path.join(IMG, "tiles", "%s-z16-xyz" % st, str(Z))
    paths = {}
    for xs in os.listdir(tdir):
        for f in os.listdir(os.path.join(tdir, xs)):
            if f.endswith(".webp"):
                paths[(int(xs), int(f[:-5]))] = os.path.join(tdir, xs, f)
    x0, x1 = min(x for x, _ in paths), max(x for x, _ in paths)
    N = 256 * 2 ** Z
    counts, tiles_of, samples = collections.Counter(), collections.defaultdict(set), collections.defaultdict(list)
    for ty in sorted({y for _, y in paths}):
        strip = np.zeros((256, (x1 - x0 + 1) * 256), np.uint8)
        for tx in range(x0, x1 + 1):
            p = paths.get((tx, ty))
            if p:
                d = gdal.Open(p)
                strip[:, (tx - x0) * 256:(tx - x0 + 1) * 256] = d.GetRasterBand(4).ReadAsArray() if d.RasterCount >= 4 else 255
        op = strip >= 128
        hole = ~op & np.maximum.accumulate(op, axis=1) & np.maximum.accumulate(op[:, ::-1], axis=1)[:, ::-1]
        if not hole.any():
            continue
        rr, cc = np.nonzero(hole)
        gx = x0 * 256 + cc + 0.5; gy = ty * 256 + rr + 0.5
        lon = gx / N * 360 - 180
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * gy / N))))
        code = qq_codes(lon, lat, orient)
        u, k = np.unique(code, return_counts=True)
        for c, n in zip(u.tolist(), k.tolist()):
            counts[c] += n
            sel = np.nonzero(code == c)[0]
            tiles_of[c].update((int(x), ty) for x in np.unique((gx[sel] // 256).astype(int)))
            if len(samples[c]) < 30:
                pick = sel[np.linspace(0, len(sel) - 1, min(10, len(sel))).astype(int)]
                samples[c] += list(zip(lon[pick].tolist(), lat[pick].tolist()))
    return counts, tiles_of, samples


def qq_codes(lon, lat, orient):
    """qq_id for numpy arrays, as integers AAOOOnnq (q: 0 nw, 1 ne, 2 sw, 3 se)."""
    import numpy as np
    aa = np.floor(lat); ooo = np.floor(-lon)
    fy = (aa + 1 - lat) * 8; fx = (lon + ooo + 1) * 8
    r = np.clip(np.floor(fy), 0, 7); c = np.clip(np.floor(fx), 0, 7)
    from_s, from_e, colmajor = orient
    rr = 7 - r if from_s else r
    cc = 7 - c if from_e else c
    n = (cc * 8 + rr if colmajor else rr * 8 + cc) + 1
    q = (fy - r >= 0.5) * 2 + (fx - c >= 0.5)
    return (((aa * 1000 + ooo) * 100 + n) * 10 + q).astype(np.int64)


def decode(c):
    return "%02d%03d%02d_%s" % (c // 1000000, (c // 1000) % 1000, (c // 10) % 100, ("nw", "ne", "sw", "se")[c % 10])


def area_px(lat):
    """ground area of one zoom-13 pixel at this latitude, m2"""
    s = 2 * R / (256 * 2 ** Z) * math.cos(math.radians(lat))
    return s * s


def load_polygon(path):
    """the state outline as a list of rings [(lon, lat), ...] (all parts and holes; even-odd rule)."""
    try:
        g = json.load(open(path))
    except Exception:
        return None
    rings = []
    for f in g.get("features", []):
        geom = f.get("geometry") or {}
        polys = [geom["coordinates"]] if geom.get("type") == "Polygon" else geom.get("coordinates", []) if geom.get("type") == "MultiPolygon" else []
        for poly in polys:
            rings += [[tuple(p[:2]) for p in ring] for ring in poly]
    return rings or None


def in_polygon(lon, lat, rings):
    inside = False
    for ring in rings:
        j = len(ring) - 1
        for i in range(len(ring)):
            (xi, yi), (xj, yj) = ring[i], ring[j]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
    return inside


# ---------------------------------------------------------------- filling them
def fill(st, A, say):
    from osgeo import gdal
    import numpy as np
    gdal.UseExceptions()
    W = os.path.join(IMG, st)
    F = os.path.join(W, "fill")
    warp = os.path.join(W, "warp", "%s-z16.tif" % st)
    xyz = os.path.join(IMG, "tiles", "%s-z16-xyz" % st)
    outf = os.path.join(STAGING, "maps", "naip", "%s-z16.pmtiles" % st)
    cut = os.path.join(IMG, "boundaries", "%s.geojson" % st)
    for p in (warp, xyz, cut, os.path.join(os.path.dirname(os.path.abspath(__file__)), "xyz2mbtiles.py")):
        if not os.path.exists(p):
            sys.exit("STOP: %s is missing (the fill needs it)" % p)
    if not A["clear"]:
        sys.exit("STOP: the quarter-quad numbering check wasn't clear-cut - check this output")
    if os.path.exists(os.path.join(F, ".done")):
        say("== this fill is already finished: %s" % outf); return
    todo = [(n, i) for n, i in enumerate(A["patches"], 1) if i["fill"]]
    if not todo:
        say("Nothing fillable."); return
    os.makedirs(os.path.join(F, "src"), exist_ok=True)
    env = dict(os.environ, GDAL_CACHEMAX="256", VSI_CACHE="FALSE", AWS_REQUEST_PAYER="requester",
               GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
               GDAL_HTTP_MAX_RETRY="10", GDAL_HTTP_RETRY_DELAY="5")

    # 1. the older photos
    keys = sorted({A["older"][q] for _, i in todo for q in i["fill"]})
    say("== 1. fetching %d older photos" % len(keys))
    for k in keys:
        out = os.path.join(F, "src", os.path.basename(k))
        if os.path.getsize(out) if os.path.exists(out) else 0:
            continue
        cm = int(re.search(r"/(\d+)cm/", k).group(1))
        pct = "%g%%" % round(100.0 * cm / 120, 4)
        run(["gdal_translate", "-q", "-of", "GTiff", "-outsize", pct, pct, "-r", "average", "-co", "TILED=YES",
             "-co", "COMPRESS=JPEG", "-co", "PHOTOMETRIC=YCBCR", "-co", "JPEG_QUALITY=90",
             "/vsis3/naip-visualization/" + k, out + ".part"], env=env)
        os.replace(out + ".part", out)

    import glob
    earlier = sorted(glob.glob(os.path.join(W, "fill-*", "patch*", "combined.tif")))
    if earlier:
        # the picture as earlier fills left it: the warp, with their combined pieces on top
        pv = os.path.join(F, "picture.vrt")
        run(["gdalbuildvrt", "-overwrite", pv, warp] + earlier)
        if open(pv).read().count("<SourceFilename") // 3 != len(earlier) + 1:
            sys.exit("STOP: the earlier fills didn't all go into %s - check this output" % pv)
        say("   starting from the picture plus %d piece(s) from earlier fills" % len(earlier))
        pic = gdal.Open(pv)
    else:
        pic = gdal.Open(warp)
    gt, PW, PH = pic.GetGeoTransform(), pic.RasterXSize, pic.RasterYSize
    if abs(gt[1] - Z16) > 1e-9 or abs(abs(gt[5]) - Z16) > 1e-9:
        sys.exit("STOP: %s isn't on the zoom-16 grid" % warp)
    tile_m = 2 * R / 2 ** Z
    changed16 = set()
    for n, i in todo:
        P = os.path.join(F, "patch%d" % n)
        os.makedirs(P, exist_ok=True)
        # the window: the patch's tiles and the squares being filled, out to whole zoom-13 tiles, plus one more
        xs = [x for x, _ in i["tiles"]]; ys = [y for _, y in i["tiles"]]
        mx0, mx1 = min(xs) * tile_m - R, (max(xs) + 1) * tile_m - R
        my1, my0 = R - min(ys) * tile_m, R - (max(ys) + 1) * tile_m
        for q in i["fill"]:
            w, s, e, nn = qq_bounds(q, A["orient"])
            (a, b), (c, d) = merc(w, s), merc(e, nn)
            mx0, my0, mx1, my1 = min(mx0, a), min(my0, b), max(mx1, c), max(my1, d)
        mx0 = (math.floor((mx0 + R) / tile_m) - 1) * tile_m - R; mx1 = (math.ceil((mx1 + R) / tile_m) + 1) * tile_m - R
        my0 = R - (math.ceil((R - my0) / tile_m) + 1) * tile_m; my1 = R - (math.floor((R - my1) / tile_m) - 1) * tile_m
        px0 = max(0, int(round((mx0 - gt[0]) / Z16))); px1 = min(PW, int(round((mx1 - gt[0]) / Z16)))
        py0 = max(0, int(round((gt[3] - my1) / Z16))); py1 = min(PH, int(round((gt[3] - my0) / Z16)))
        ww, hh = px1 - px0, py1 - py0
        ex0, ey1 = gt[0] + px0 * Z16, gt[3] - py0 * Z16
        say("== group %d: %d x %d pixels around it, %d older photos" % (n, ww, hh, len(i["fill"])))

        # 2. the older photos on the picture's grid, cut to the state line
        fillt = os.path.join(P, "older.tif")
        if not os.path.exists(fillt):
            srcs = []
            byzone = collections.defaultdict(list)
            for q in i["fill"]:
                f = os.path.join(F, "src", os.path.basename(A["older"][q]))
                byzone[os.path.basename(f).split("_")[3]].append(f)
            for z, fs in sorted(byzone.items()):
                v = os.path.join(P, "zone%s.vrt" % z)
                run(["gdalbuildvrt", "-overwrite", v] + sorted(fs))
                got = open(v).read().count("<SourceFilename") // 3
                if got != len(fs):
                    sys.exit("STOP: only %d of %d older photos went into %s - check this output" % (got, len(fs), v))
                srcs.append(v)
            run(["gdalwarp", "-q", "-t_srs", "EPSG:3857", "-te", repr(ex0), repr(ey1 - hh * Z16), repr(ex0 + ww * Z16), repr(ey1),
                 "-ts", str(ww), str(hh), "-r", "average", "-srcnodata", "0 0 0", "-wo", "UNIFIED_SRC_NODATA=YES",
                 "-dstnodata", "None", "-wo", "INIT_DEST=0", "-cutline", cut, "-multi", "-wo", "NUM_THREADS=ALL_CPUS",
                 "-co", "TILED=YES", "-co", "COMPRESS=DEFLATE", "-co", "BIGTIFF=IF_SAFER"] + srcs + [fillt + ".part.tif"])
            os.replace(fillt + ".part.tif", fillt)

        # 3. picture first; the older photo only where the picture has nothing
        comp = os.path.join(P, "combined.tif")
        if not os.path.exists(comp):
            old = gdal.Open(fillt)
            drv = gdal.GetDriverByName("GTiff")
            out = drv.Create(comp + ".part.tif", ww, hh, 3, gdal.GDT_Byte, ["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"])
            out.SetGeoTransform((ex0, Z16, 0, ey1, 0, -Z16)); out.SetProjection(pic.GetProjection())
            added = 0
            for r0 in range(0, hh, 2048):
                rh = min(2048, hh - r0)
                a = pic.ReadAsArray(px0, py0 + r0, ww, rh)
                b = old.ReadAsArray(0, r0, ww, rh)
                hole = (a == 0).all(axis=0) & (b != 0).any(axis=0)
                added += int(hole.sum())
                a[:, hole] = b[:, hole]
                for k in range(3):
                    out.GetRasterBand(k + 1).WriteArray(a[k], 0, r0)
            out = None; old = None
            os.replace(comp + ".part.tif", comp)
            say("   %.1f km2 of empty picture filled with older photos" % (added * Z16 * Z16 / 1e6))

        # 4a. zoom-16 tiles for the window, the same way the first build made them
        t16 = os.path.join(P, "tiles")
        if not os.path.exists(os.path.join(t16, ".complete")):
            run(["gdal2tiles", "--xyz", "-z", "16", "-a", "0,0,0", "--exclude", "-r", "average", "-w", "none", "--resume",
                 "--tiledriver=WEBP", "--webp-quality=82", "--processes=14", comp, t16],
                env=dict(os.environ, PYTHONWARNINGS="ignore::FutureWarning", TMPDIR=os.path.join(IMG, "tmp")))
            open(os.path.join(t16, ".complete"), "w").close()
        for xs_ in os.listdir(os.path.join(t16, "16")):
            for f in os.listdir(os.path.join(t16, "16", xs_)):
                if f.endswith(".webp"):
                    changed16.add((int(xs_), int(f[:-5]), os.path.join(t16, "16", xs_, f)))

    # 4b. swap the new zoom-16 tiles in (old ones to fill/old-tiles), then rebuild the zooms above them
    def swap(z, x, y, newfile=None, ds=None):
        dst = os.path.join(xyz, str(z), str(x), "%d.webp" % y)
        keep = os.path.join(F, "old-tiles", str(z), str(x), "%d.webp" % y)
        if os.path.exists(dst) and not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.move(dst, keep)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if newfile:
            shutil.copyfile(newfile, dst)
        else:
            gdal.GetDriverByName("WEBP").CreateCopy(dst, ds, 0, ["QUALITY=82"])
    say("== 4. %d zoom-16 tiles to swap in, then the zooms above them" % len(changed16))
    for x, y, f in changed16:
        swap(16, x, y, newfile=f)
    level = {(x, y) for x, y, _ in changed16}
    mem = gdal.GetDriverByName("MEM")
    for z in range(15, 5, -1):
        parents = {(x // 2, y // 2) for x, y in level}
        for X, Y in parents:
            q = mem.Create("", 512, 512, 4)
            for dx in (0, 1):
                for dy in (0, 1):
                    cf = os.path.join(xyz, str(z + 1), str(2 * X + dx), "%d.webp" % (2 * Y + dy))
                    if not os.path.exists(cf):
                        continue
                    c = gdal.Open(cf)
                    arr = c.ReadAsArray()
                    if arr.shape[0] == 3:
                        arr = np.concatenate([arr, np.full((1,) + arr.shape[1:], 255, arr.dtype)])
                    for k in range(4):
                        q.GetRasterBand(k + 1).WriteArray(arr[k], dx * 256, dy * 256)
            t = mem.Create("", 256, 256, 4)
            for k in range(4):
                gdal.RegenerateOverview(q.GetRasterBand(k + 1), t.GetRasterBand(k + 1), "average")
            t.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
            if t.GetRasterBand(4).ReadAsArray().max() == 0:
                continue
            swap(z, X, Y, ds=t)
        level = parents
        say("   zoom %d: %d tiles rebuilt" % (z, len(parents)))

    # 5. repack
    mbt = os.path.join(IMG, "tiles", "%s-z16.filled.mbtiles" % st)
    pmt = os.path.join(IMG, "out", "%s-z16.filled.pmtiles" % st)
    if not os.path.exists(mbt + ".complete"):
        if os.path.exists(mbt):
            os.remove(mbt)                               # our own half-finished pack from an earlier try
        say("== 5. packing %s (about an hour)" % os.path.basename(mbt))
        run(["python3", os.path.join(os.path.dirname(os.path.abspath(__file__)), "xyz2mbtiles.py"), xyz, mbt, "%s-z16" % st, "webp"])
        open(mbt + ".complete", "w").close()
    else:
        say("== 5. already packed: %s" % mbt)
    os.makedirs(os.path.dirname(pmt), exist_ok=True)
    if os.path.exists(pmt):
        os.remove(pmt)                                   # our own half-finished conversion
    # pmtiles keeps a temporary copy of every tile: on the workbench drive, as tile-xyz.sh does, not in /tmp
    tmp = os.path.join(IMG, "tmp")
    os.makedirs(tmp, exist_ok=True)
    need = os.path.getsize(mbt) * 2 + 5e9
    free = shutil.disk_usage(IMG).free
    if free < need:
        sys.exit("STOP: converting needs about %.0f GB free on the workbench, it has %.0f GB. The old pack (made before "
                 "the fill) isn't needed any more and frees %.0f GB:\n      rm %s\n   then run this again"
                 % (need / 1e9, free / 1e9, os.path.getsize(os.path.join(IMG, "tiles", "%s-z16.mbtiles" % st)) / 1e9
                    if os.path.exists(os.path.join(IMG, "tiles", "%s-z16.mbtiles" % st)) else 0,
                    os.path.join(IMG, "tiles", "%s-z16.mbtiles" % st)))
    say("   converting (about an hour) - started %s" % time.strftime("%H:%M"))
    run(["pmtiles", "convert", mbt, pmt], env=dict(os.environ, TMPDIR=tmp))
    shutil.move(pmt, outf)
    rel = os.path.relpath(outf, STAGING)
    man = os.path.join(STAGING, "MANIFEST.sha256")
    h = hashlib.sha256()
    with open(outf, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    lines = open(man, encoding="utf-8", errors="surrogateescape").read().split("\n")
    hit = [n for n, ln in enumerate(lines) if (ln[66:][2:] if ln[66:].startswith("./") else ln[66:]) == rel]
    if hit:
        shutil.copy2(man, man + ".before-fill-" + time.strftime("%Y%m%d-%H%M%S"))
        for n in hit:
            lines[n] = h.hexdigest() + lines[n][64:]
        open(man + ".tmp", "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
        os.replace(man + ".tmp", man)
        say("   manifest line updated (backup kept)")
    os.makedirs(os.path.dirname(PUSHLIST), exist_ok=True)
    old = open(PUSHLIST).read().split("\n") if os.path.exists(PUSHLIST) else []
    open(PUSHLIST, "w").write("\n".join(sorted({l for l in old + [rel] if l.strip()})) + "\n")
    open(os.path.join(F, ".done"), "w").close()
    say("== done: %s (%.1f GB), listed for additions-push.sh" % (outf, os.path.getsize(outf) / 1e9))
    say("   Once it looks right on the map, these can go:")
    import glob
    for p in sorted(glob.glob(os.path.join(W, "fill-*"))) + [os.path.join(F, "old-tiles"), os.path.join(IMG, "tiles", "%s-z16.mbtiles" % st),
              os.path.join(IMG, "tiles", "%s-z16.mbtiles.complete" % st), mbt, mbt + ".complete"]:
        if os.path.exists(p):
            say("      rm -r %s" % p)


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("id", "or", "mt") or a[1:] not in ([], ["--fill"]):
        sys.exit(__doc__)
    st = a[0]
    if a[1:] and subprocess.run(["pgrep", "-f", r"ocr-batch\.py"], capture_output=True).returncode == 0:
        sys.exit("STOP: ocr-batch.py is running - run the fill after it (the fill updates the manifest)")
    out = []

    def say(s=""):
        print(s, flush=True); out.append(s)
    F = os.path.join(IMG, st, "fill")
    plan = os.path.join(F, "plan.json")
    if a[1:] and os.path.exists(os.path.join(F, ".done")):
        # an earlier fill finished: keep it (its pieces are part of the picture now) and start a new one
        k = 1
        while os.path.exists(F + "-%d" % k):
            k += 1
        os.rename(F, F + "-%d" % k)
        say("== the earlier fill is kept as %s-%d; looking again" % (F, k))
    mbt = os.path.join(IMG, "tiles", "%s-z16.filled.mbtiles" % st)
    if a[1:] and not os.path.exists(plan) and (os.path.exists(mbt) or os.path.exists(mbt + ".complete")):
        sys.exit("STOP: the pack from the earlier fill is still here; the new fill makes a new one. Delete it first:\n"
                 "      rm -f %s %s.complete" % (mbt, mbt))
    if a[1:] and os.path.exists(plan):
        # a fill already started: carry on with the same plan (its swapped-in tiles hide the holes from a new look)
        A = json.load(open(plan))
        A["orient"] = tuple(A["orient"])
        for i in A["patches"]:
            i["tiles"] = [tuple(t) for t in i["tiles"]]
        say("== carrying on with the fill planned %s (%s)" % (time.ctime(os.path.getmtime(plan)), plan))
    else:
        A = analyse(st, say)
    fillable = [n for n, i in enumerate(A["patches"], 1) if i["fill"]]
    if a[1:]:
        if fillable and not os.path.exists(plan):
            os.makedirs(os.path.dirname(plan), exist_ok=True)
            json.dump(A, open(plan + ".tmp", "w")); os.replace(plan + ".tmp", plan)
        fill(st, A, say)
    elif fillable:
        say()
        say("Fillable: group %s. To fill: python3 %s %s --fill" % (", ".join(map(str, fillable)), os.path.abspath(__file__), st))
    else:
        say("Nothing to fill.")
    open(os.path.join(IMG, st, "gaps.txt"), "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
