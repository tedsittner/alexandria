#!/usr/bin/env bash
# Washington place and peak names -> county and coordinates, from the library's own OpenStreetMap file.
# Used by the radio finder to put RepeaterBook repeaters (which give only a town or mountain name) in a county,
# and to sort them by distance from a chosen town. Runs on the workbench in WSL; reads only.
# Output: /mnt/c/Alexandria/radioref/wa-places.json   (needs gdal-bin and python3-shapely)
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"; : "${ALX_DELIVERY:=$HOME}"
: "${ALX_PI_USER:=$(id -un)}"
W=$ALX_WORKBENCH/work/radioref
OUT="$ALX_DELIVERY/radioref/wa-places.json"
workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
command -v ogr2ogr >/dev/null || { echo "STOP: gdal-bin is not installed"; exit 1; }
python3 -c "import shapely" 2>/dev/null || { echo "STOP: python3-shapely is not installed: sudo apt-get install -y python3-shapely"; exit 1; }
PBF=$(ls $ALX_STAGING/maps/washington-*.osm.pbf 2>/dev/null | sort | tail -1)
[ -n "$PBF" ] || { echo "STOP: no maps/washington-*.osm.pbf in staging"; exit 1; }
mkdir -p "$W"
rm -f "$W"/counties.geojsonl "$W"/places.geojsonl
echo "== county outlines from $(basename "$PBF") (several minutes)"
OGR_INTERLEAVED_READING=YES ogr2ogr -f GeoJSONSeq "$W/counties.geojsonl" "$PBF" multipolygons \
    -where "boundary='administrative' AND admin_level='6'" -select name
echo "== towns, places and peaks"
OGR_INTERLEAVED_READING=YES ogr2ogr -f GeoJSONSeq "$W/places.geojsonl" "$PBF" points \
    -where "name IS NOT NULL AND (place IS NOT NULL OR other_tags LIKE '%\"natural\"=>\"peak\"%' OR other_tags LIKE '%\"natural\"=>\"ridge\"%' OR other_tags LIKE '%\"natural\"=>\"hill\"%')" \
    -select name,place,other_tags
python3 - "$W" "$OUT" <<'PY'
import json, re, sys
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
W, OUT = sys.argv[1], sys.argv[2]
WA = {"Adams", "Asotin", "Benton", "Chelan", "Clallam", "Clark", "Columbia", "Cowlitz", "Douglas", "Ferry", "Franklin",
      "Garfield", "Grant", "Grays Harbor", "Island", "Jefferson", "King", "Kitsap", "Kittitas", "Klickitat", "Lewis",
      "Lincoln", "Mason", "Okanogan", "Pacific", "Pend Oreille", "Pierce", "San Juan", "Skagit", "Skamania",
      "Snohomish", "Spokane", "Stevens", "Thurston", "Wahkiakum", "Walla Walla", "Whatcom", "Whitman", "Yakima"}
geoms, names = [], []
for line in open(W + "/counties.geojsonl", encoding="utf-8"):
    line = line.strip().lstrip("\x1e")
    f = json.loads(line) if line else None
    if not f or not f.get("geometry"):
        continue
    n = re.sub(r"\s+County$", "", (f["properties"].get("name") or "").strip())
    if n in WA:
        geoms.append(shape(f["geometry"]).buffer(0)); names.append(n)
missing = WA - set(names)
if len(missing) > 3:
    sys.exit("STOP: only %d of 39 county outlines found (missing %s)" % (len(set(names)), ", ".join(sorted(missing))))
tree = STRtree(geoms)
gidx = {id(g): i for i, g in enumerate(geoms)}
def near(p):   # shapely 2 returns indices, shapely 1.8 returns the geometries themselves
    return [gidx[id(x)] if hasattr(x, "geom_type") else int(x) for x in tree.query(p)]
out, n_out = [], 0
for line in open(W + "/places.geojsonl", encoding="utf-8"):
    line = line.strip().lstrip("\x1e")
    if not line:
        continue
    f = json.loads(line)
    lon, lat = f["geometry"]["coordinates"][:2]
    p = Point(lon, lat)
    hit = [names[i] for i in near(p) if geoms[i].contains(p)]
    if not hit:
        n_out += 1
        continue
    pr = f["properties"]; ot = pr.get("other_tags") or ""
    m = re.search(r'"natural"=>"(\w+)"', ot); e = re.search(r'"ele"=>"([\d.]+)"', ot)
    kind = pr.get("place") or (m.group(1) if m else "")
    out.append([pr["name"], kind, round(lat, 5), round(lon, 5), hit[0], round(float(e.group(1))) if e else None])
out.sort()
json.dump({"source": "OpenStreetMap (library copy)", "places": out}, open(OUT, "w", encoding="utf-8"), separators=(",", ":"))
print("  %d counties, %d named places and peaks in Washington (%d outside skipped) -> %s"
      % (len(set(names)), len(out), n_out, OUT))
PY
