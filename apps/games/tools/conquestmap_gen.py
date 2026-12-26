#!/usr/bin/env python3
"""Draw the World Conquest world map: hand-sketched continent outlines (Europe enlarged so it can be tapped), cut into
territories with Voronoi cells around a seed point per territory. Writes games/web/conquestmap.js.
Needs shapely (workbench only; the Pi just serves the result)."""
import json, os, sys
from shapely.geometry import Polygon, MultiPoint, Point, LineString
from shapely.ops import voronoi_diagram, unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from rules import conquest as R

W, H = 1000, 600
LAND = {   # continent: [(polygon, [territories in it])]
    "na": [([(20, 70), (90, 45), (200, 38), (258, 52), (252, 92), (302, 108), (332, 150), (302, 200), (266, 226), (242, 262),
             (218, 300), (228, 345), (206, 362), (180, 322), (148, 290), (108, 258), (78, 208), (58, 150), (28, 120)],
            ["alaska", "nwt", "alberta", "ontario", "quebec", "wus", "eus", "cam"]),
           ([(285, 18), (372, 12), (392, 48), (352, 96), (300, 82)], ["greenland"])],
    "sa": [([(218, 372), (262, 360), (322, 388), (364, 420), (348, 472), (302, 522), (272, 578), (246, 584), (250, 522),
             (226, 462), (206, 410)], ["venezuela", "peru", "brazil", "argentina"])],
    "eu": [([(460, 150), (482, 100), (516, 58), (562, 62), (606, 78), (616, 140), (606, 206), (592, 256), (556, 276),
             (516, 286), (470, 276), (450, 240), (464, 196)], ["scandinavia", "neurope", "weurope", "seurope", "ukraine"]),
           ([(400, 58), (440, 50), (450, 78), (412, 92)], ["iceland"]),
           ([(414, 122), (442, 112), (450, 150), (442, 196), (412, 190)], ["gb"])],
    "af": [([(440, 302), (500, 296), (560, 300), (602, 330), (632, 382), (616, 432), (592, 492), (562, 542), (522, 558),
             (496, 512), (476, 452), (450, 402), (430, 352)], ["nafrica", "egypt", "eafrica", "congo", "safrica"]),
           ([(622, 470), (642, 455), (652, 502), (632, 528)], ["madagascar"])],
    "as": [([(624, 60), (700, 40), (820, 34), (930, 44), (982, 80), (972, 140), (932, 170), (900, 232), (862, 282),
             (822, 322), (770, 334), (720, 312), (680, 322), (640, 302), (620, 262), (628, 200), (632, 130)],
            ["ural", "siberia", "yakutsk", "kamchatka", "irkutsk", "mongolia", "afghanistan", "china", "mideast", "india", "siam"]),
           ([(946, 182), (966, 172), (978, 216), (952, 238)], ["japan"])],
    "au": [([(800, 372), (860, 362), (882, 386), (822, 402)], ["indonesia"]),
           ([(900, 362), (962, 366), (968, 392), (906, 398)], ["newguinea"]),
           ([(830, 432), (900, 422), (962, 442), (976, 502), (932, 542), (862, 542), (820, 502)], ["waus", "eaus"])],
}
SEED = {"alaska": (58, 95), "nwt": (150, 72), "alberta": (125, 135), "ontario": (200, 135), "quebec": (275, 145),
        "wus": (128, 205), "eus": (215, 205), "cam": (195, 300), "venezuela": (255, 385), "peru": (240, 452),
        "brazil": (310, 430), "argentina": (268, 525), "scandinavia": (530, 90), "neurope": (510, 175),
        "weurope": (478, 238), "seurope": (548, 248), "ukraine": (585, 150), "nafrica": (478, 360), "egypt": (555, 322),
        "eafrica": (595, 395), "congo": (525, 425), "safrica": (538, 505), "ural": (658, 110), "siberia": (728, 78),
        "yakutsk": (822, 62), "kamchatka": (918, 88), "irkutsk": (802, 122), "mongolia": (838, 182),
        "afghanistan": (678, 188), "china": (772, 222), "mideast": (656, 272), "india": (735, 282), "siam": (818, 288),
        "waus": (862, 488), "eaus": (935, 482)}
SHORT = {"nwt": "NW Territory", "wus": "Western US", "eus": "Eastern US", "cam": "Central America", "gb": "Gt Britain",
         "neurope": "N Europe", "weurope": "W Europe", "seurope": "S Europe", "nafrica": "N Africa", "eafrica": "E Africa",
         "safrica": "S Africa", "mideast": "Middle East", "afghanistan": "Afghanistan", "newguinea": "New Guinea",
         "waus": "W Australia", "eaus": "E Australia", "scandinavia": "Scandinavia"}


def path(poly):
    polys = [poly] if poly.geom_type == "Polygon" else list(poly.geoms)
    out = []
    for p in polys:
        c = list(p.exterior.coords)
        out.append("M" + " L".join("%.1f,%.1f" % xy for xy in c[:-1]) + "Z")
    return " ".join(out)


cells, conts = {}, []
for c, pieces in LAND.items():
    shapes = []
    for coords, terrs in pieces:
        poly = Polygon(coords)
        shapes.append(poly)
        if len(terrs) == 1:
            cells[terrs[0]] = poly
            continue
        vor = voronoi_diagram(MultiPoint([SEED[t] for t in terrs]), envelope=poly.buffer(50))
        for t in terrs:
            cell = next(g for g in vor.geoms if g.contains(Point(SEED[t])))
            cells[t] = cell.intersection(poly)
    conts.append({"id": c, "name": dict((x[0], x[1]) for x in R.CONTINENTS)[c], "bonus": R.BONUS[c], "path": path(unary_union(shapes).buffer(6, join_style=2))})

terr, links = [], []
for i, t in enumerate(R.IDS):
    g = cells[t]
    x, y = SEED.get(t) or (g.representative_point().x, g.representative_point().y)
    if not g.contains(Point(x, y)):
        x, y = g.representative_point().x, g.representative_point().y
    terr.append({"id": t, "name": R.NAME[i], "short": SHORT.get(t, R.NAME[i]), "cont": R.CONT[i], "path": path(g), "x": round(x, 1), "y": round(y, 1)})
for i, t in enumerate(R.IDS):
    for j in R.ADJ[i]:
        if j <= i:
            continue
        a, b = cells[t], cells[R.IDS[j]]
        if a.buffer(1.5).intersects(b):
            continue                               # they share a border on the map
        p, q = terr[i], terr[j]
        if {t, R.IDS[j]} == {"alaska", "kamchatka"}:
            links.append([i, j, "M%.1f,%.1f L0,%.1f M%.1f,%.1f L%d,%.1f" % (p["x"], p["y"], p["y"] - 10, q["x"], q["y"], W, q["y"] - 10)])
        else:
            links.append([i, j, "M%.1f,%.1f L%.1f,%.1f" % (p["x"], p["y"], q["x"], q["y"])])
out = {"w": W, "h": H, "terr": terr, "conts": conts, "links": links}
adj = R.ADJ
dest = os.path.join(HERE, "..", "web", "conquestmap.js")
with open(dest, "w") as f:
    f.write("/* Generated by tools/conquestmap_gen.py: the World Conquest world map (own drawing). */\nwindow.CONQUEST_MAP = " + json.dumps(out, separators=(",", ":")) + ";\nwindow.RISK_ADJ = " + json.dumps(adj) + ";\n")
print("wrote", dest, len(terr), "territories,", len(links), "sea links,", os.path.getsize(dest), "bytes")
