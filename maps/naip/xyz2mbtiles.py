#!/usr/bin/env python3
"""Pack an XYZ tile folder (z/x/y.webp) into MBTiles, ready for `pmtiles convert`.
Reads each zoom's files in inode order. On a spinning disk that roughly follows the
on-disk layout, so the head sweeps across the platter instead of seeking for every tile."""
import math, os, sqlite3, sys, time
src, out, name = sys.argv[1], sys.argv[2], sys.argv[3]
ext = sys.argv[4] if len(sys.argv) > 4 else "webp"
if os.path.exists(out): os.remove(out)
db = sqlite3.connect(out)
db.executescript("""PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-200000;
CREATE TABLE metadata (name TEXT, value TEXT);
CREATE TABLE tiles (zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB);""")
zooms = sorted(int(z) for z in os.listdir(src) if z.isdigit())
n, top, t0 = 0, zooms[-1], time.time()
xs, ys = [], []
for z in zooms:
    entries = []
    for xd in os.scandir(f"{src}/{z}"):
        if not xd.name.isdigit(): continue
        x = int(xd.name)
        for f in os.scandir(xd.path):
            if f.name.endswith("." + ext):
                entries.append((f.inode(), x, int(f.name.split(".")[0]), f.path))
    entries.sort()                                   # inode order = roughly disk order
    batch = []
    for _, x, y, path in entries:
        if z == top: xs.append(x); ys.append(y)
        with open(path, "rb") as fh:
            batch.append((z, x, (1 << z) - 1 - y, fh.read()))   # MBTiles rows count from the south
        if len(batch) >= 5000:
            db.executemany("INSERT INTO tiles VALUES (?,?,?,?)", batch); n += len(batch); batch = []
            print(f"  zoom {z}: {n} tiles, {n/(time.time()-t0):.0f}/s", flush=True)
    db.executemany("INSERT INTO tiles VALUES (?,?,?,?)", batch); n += len(batch)
    print(f"zoom {z} packed, {n} tiles so far", flush=True)
db.execute("CREATE UNIQUE INDEX tile_index ON tiles (zoom_level, tile_column, tile_row)")
lon = lambda x: x / 2**top * 360 - 180
lat = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / 2**top))))
w, e, nth, s = lon(min(xs)), lon(max(xs) + 1), lat(min(ys)), lat(max(ys) + 1)
meta = {"name": name, "format": ext, "type": "baselayer", "version": "1",
        "minzoom": str(zooms[0]), "maxzoom": str(top),
        "bounds": f"{w:.5f},{s:.5f},{e:.5f},{nth:.5f}",
        "center": f"{(w+e)/2:.5f},{(s+nth)/2:.5f},{zooms[0]}",
        "attribution": "Imagery: USDA National Agriculture Imagery Program (NAIP)"}
db.executemany("INSERT INTO metadata VALUES (?,?)", meta.items())
db.commit(); db.close()
print(f"wrote {n} tiles to {out}, bounds {meta['bounds']}")
