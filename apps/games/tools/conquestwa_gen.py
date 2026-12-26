#!/usr/bin/env python3
"""Draw the Washington map for Conquest: Washington's 39 counties from the us-atlas county outlines (TopoJSON,
from the Census Bureau's cartographic boundary files, public domain), grouped into eight regions.
Writes games/web/conquestmapwa.js and prints the adjacency for rules/conquestwa.py to check against.
Needs shapely (workbench only; the Pi just serves the result).
    python3 tools/conquestwa_gen.py path/to/us-10m.json"""
import json, math, os, sys
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.ops import unary_union, polylabel

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from rules import conquestwa as R

W, PAD = 1000, 14
topo = json.load(open(sys.argv[1]))
sx, sy = topo["transform"]["scale"]
tx, ty = topo["transform"]["translate"]
ARCS = []
for arc in topo["arcs"]:
    x = y = 0
    pts = []
    for dx, dy in arc:
        x += dx
        y += dy
        pts.append((x * sx + tx, y * sy + ty))
    ARCS.append(pts)


def ring(idx):
    pts = []
    for i in idx:
        a = ARCS[i] if i >= 0 else ARCS[~i][::-1]
        pts.extend(a if not pts else a[1:])
    return pts


FIPS = {t[0]: t[4] for t in R.T}            # id -> FIPS
geoms, arcsets = {}, {}
for g in topo["objects"]["counties"]["geometries"]:
    f = int(g["id"])
    if f not in FIPS.values():
        continue
    polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
    shapes = [Polygon(ring(p[0]), [ring(h) for h in p[1:]]) for p in polys]
    geoms[f] = unary_union([s.buffer(0) for s in shapes])
    arcsets[f] = {i if i >= 0 else ~i for p in polys for r in p for i in r}
assert len(geoms) == 39, len(geoms)

LAT0 = math.radians(47.3)
allg = unary_union(list(geoms.values()))
minx, miny, maxx, maxy = allg.bounds
k = (W - 2 * PAD) / ((maxx - minx) * math.cos(LAT0))
H = int(round((maxy - miny) * k + 2 * PAD))


def proj(geom):
    def tr(coords):
        return [((x - minx) * math.cos(LAT0) * k + PAD, (maxy - y) * k + PAD) for x, y in coords]
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    out = [Polygon(tr(p.exterior.coords), [tr(h.coords) for h in p.interiors]) for p in polys]
    return unary_union(out) if len(out) > 1 else out[0]


def keep(geom, f):
    """Drop specks: islands too small to tap, except the San Juans' main islands."""
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    big = max(p.area for p in polys)
    lim = 25 if f == 53055 else max(60, big * 0.02)
    polys = [p for p in polys if p.area >= lim]
    return polys[0] if len(polys) == 1 else MultiPolygon(polys)


def path(geom):
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    out = []
    for p in polys:
        for r in [p.exterior] + list(p.interiors):
            c = list(r.coords)
            out.append("M" + " L".join("%.1f,%.1f" % xy for xy in c[:-1]) + "Z")
    return " ".join(out)


cells = {}
for tid, f in FIPS.items():
    cells[tid] = keep(proj(geoms[f]).simplify(0.9, preserve_topology=True), f)

# land borders from shared arcs
land = {t: set() for t in FIPS}
for a in FIPS:
    for b in FIPS:
        if a < b and arcsets[FIPS[a]] & arcsets[FIPS[b]]:
            land[a].add(b)
            land[b].add(a)

terr = []
for i, t in enumerate(R.IDS):
    g = cells[t]
    if t in R.LABEL:                         # hand-placed badge (with a leader line to the county)
        x, y = R.LABEL[t]
        main = max(([g] if g.geom_type == "Polygon" else list(g.geoms)), key=lambda p: p.area)
        ax, ay = main.representative_point().x, main.representative_point().y
        lead = [round(ax, 1), round(ay, 1)]
    else:
        main = max(([g] if g.geom_type == "Polygon" else list(g.geoms)), key=lambda p: p.area)
        c = polylabel(main, tolerance=0.5)          # the point farthest inside the county
        x, y = c.x, c.y
        lead = None
    d = {"id": t, "name": R.NAME[i], "short": R.NAME[i], "cont": R.CONT[i], "path": path(g), "x": round(x, 1), "y": round(y, 1)}
    if lead:
        d["lead"] = lead
    terr.append(d)

links = []
for i, t in enumerate(R.IDS):
    for j in R.ADJ[i]:
        if j <= i or R.IDS[j] in land[t]:
            continue
        p, q = terr[i], terr[j]
        a = p.get("lead") or [p["x"], p["y"]]
        b = q.get("lead") or [q["x"], q["y"]]
        links.append([i, j, "M%.1f,%.1f L%.1f,%.1f" % (a[0], a[1], b[0], b[1])])

state = unary_union(list(cells.values()))
conts = [{"id": "wa", "name": "Washington", "bonus": 0, "path": path(state.buffer(5, join_style=2))}]
regions = []
for c, name, bonus in R.CONTINENTS:
    u = unary_union([cells[t] for t in R.IDS if R.CONT[R.IDX[t]] == c]).buffer(0.8, join_style=2)
    regions.append({"id": c, "name": name, "bonus": bonus, "path": path(u)})

# report: do the rules' neighbor lists match the map?
for i, t in enumerate(R.IDS):
    rules = {R.IDS[j] for j in R.ADJ[i]}
    water = rules - land[t]
    missing = land[t] - rules
    if missing or water:
        print("%-12s land not in rules: %s   water links: %s" % (t, sorted(missing) or "-", sorted(water) or "-"))

out = {"w": W, "h": H, "terr": terr, "conts": conts, "regions": regions, "links": links}
dest = os.path.join(HERE, "..", "web", "conquestmapwa.js")
with open(dest, "w") as f:
    f.write("/* Generated by tools/conquestwa_gen.py from the Census Bureau's county outlines (public domain). */\nwindow.CONQUEST_MAP = " +
            json.dumps(out, separators=(",", ":")) + ";\nwindow.RISK_ADJ = " + json.dumps(R.ADJ) + ";\n")
print("wrote", dest, W, "x", H, len(terr), "counties,", len(links), "water links,", os.path.getsize(dest), "bytes")
