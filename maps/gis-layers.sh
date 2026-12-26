#!/usr/bin/env bash
# Build the Alexandria map overlay layers (flood zones, soils) as vector PMTiles for the map page.
# Runs on the workbench in WSL. Reads the unpacked GIS data in /mnt/workbench/work/gis (see the 30 Oct notes),
# writes /mnt/workbench/staging/maps/layers/. Safe to re-run: it rebuilds the layers from scratch.
#
#   flood.pmtiles    FEMA flood zones (NFHL S_FLD_HAZ_AR): every county folder unpacked in work/gis
#   soils.pmtiles    NRCS soil survey map units, joined to their names and key properties
#
# Needs: gdal-bin, tippecanoe (sudo apt-get install -y gdal-bin tippecanoe)
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"

W=$ALX_WORKBENCH/work/gis
B=$W/build
OUT=$ALX_STAGING/maps/layers

workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
for t in ogr2ogr ogrinfo tippecanoe python3; do command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }; done
compgen -G "$W/[0-9]*C_[0-9]*" >/dev/null && compgen -G "$W/wss_SSA_*" >/dev/null || { echo "STOP: unpacked GIS data not found in $W"; exit 1; }
mkdir -p "$B" "$OUT"
rm -f "$B"/*.geojsonl "$B"/*.pmtiles
TIPPE="tippecanoe --force --quiet --read-parallel --detect-shared-borders"

echo "== 1. flood zones"
# one folder per county, as FEMA names its NFHL downloads: <county FIPS>C_<date>
for p in "$W"/[0-9]*C_[0-9]*/; do
    c=$(basename "$p")
    ogr2ogr -f GeoJSONSeq -t_srs EPSG:4326 -lco COORDINATE_PRECISION=6 \
        -select FLD_ZONE,ZONE_SUBTY,SFHA_TF,STATIC_BFE,DEPTH "$B/flood-$c.geojsonl" "$W/$c" S_FLD_HAZ_AR
    echo "  $c: $(wc -l < "$B/flood-$c.geojsonl") zone areas"
done
$TIPPE -o "$B/flood.pmtiles" -l flood -n "Flood zones" -Z8 -z14 --no-tile-size-limit "$B"/flood-*.geojsonl

echo "== 2. soils"
for d in "$W"/wss_SSA_*; do
    shp=$(ls "$d"/*/spatial/soilmu_a_*.shp)
    a=$(basename "$shp" .shp); a=${a#soilmu_a_}
    ogr2ogr -f GeoJSONSeq -t_srs EPSG:4326 -lco COORDINATE_PRECISION=6 -select MUKEY "$B/soilraw-$a.geojsonl" "$shp"
done
python3 - "$W" "$B" <<'PY'
# Join each soil polygon to its map unit's name and properties from the survey's tabular files.
# SSURGO tabular files have no header row, so the columns are found by position and then checked by content.
import csv, glob, json, os, re, sys
W, B = sys.argv[1], sys.argv[2]
csv.field_size_limit(10**7)
DRAIN = {"Excessively drained", "Somewhat excessively drained", "Well drained", "Moderately well drained",
         "Somewhat poorly drained", "Poorly drained", "Very poorly drained", "Subaqueous"}
FLOOD = {"None", "Very rare", "Rare", "Occasional", "Frequent", "Very frequent"}
def rows(path):
    with open(path, encoding="latin-1", newline="") as f:
        return list(csv.reader(f, delimiter="|", quotechar='"'))
def check(name, values, ok, required=False):
    # a property column may be blank for a whole survey area (some have no farmland classes);
    # only the key column must always be filled. Filled values must look right.
    vals = [v for v in values if v]
    bad = [v for v in vals if not ok(v)]
    if (required and not vals) or len(bad) > len(vals) * 0.02:
        sys.exit("STOP: column check failed for %s (sample: %s) - send this line" % (name, (bad or values)[:5]))
total = 0
for d in sorted(glob.glob(os.path.join(W, "wss_SSA_*"))):
    D = glob.escape(d)   # folder names contain [dates], which glob would read as patterns
    tab = glob.glob(os.path.join(D, "*", "tabular"))[0]
    mu = rows(os.path.join(tab, "mapunit.txt"))
    ag = rows(os.path.join(tab, "muaggatt.txt"))
    # mapunit: musym 0, muname 1, farmlndcl 11, mukey 23.  muaggatt: slopegraddcp 3, brockdepmin 5,
    # wtdepannmin 6, flodfreqdcd 8, drclassdcd 15, hydgrpdcd 17, niccdcd 20, hydclprs 37, mukey 39
    check("mapunit.mukey", [r[23] for r in mu], lambda v: v.isdigit(), required=True)
    check("mapunit.farmlndcl", [r[11] for r in mu], lambda v: "farmland" in v.lower() or "not prime" in v.lower())
    check("muaggatt.mukey", [r[39] for r in ag], lambda v: v.isdigit(), required=True)
    check("muaggatt.drclassdcd", [r[15] for r in ag], lambda v: v in DRAIN)
    check("muaggatt.flodfreqdcd", [r[8] for r in ag], lambda v: v in FLOOD)
    check("muaggatt.hydgrpdcd", [r[17] for r in ag], lambda v: re.fullmatch(r"[ABCD](/D)?", v) is not None)
    check("muaggatt.niccdcd", [r[20] for r in ag], lambda v: v in list("12345678"))
    num = lambda v: (float(v) if v not in ("", None) else None)
    props = {}
    for r in mu:
        props[r[23]] = {"sym": r[0], "name": r[1], "farm": r[11] or None}
    for r in ag:
        p = props.setdefault(r[39], {})
        p.update({"slope": num(r[3]), "rock": num(r[5]), "wt": num(r[6]), "flood": r[8] or None,
                  "drain": r[15] or None, "hyd": r[17] or None, "cap": r[20] or None, "hydric": num(r[37])})
    sym = os.path.basename(glob.glob(os.path.join(D, "*", "spatial", "soilmu_a_*.shp"))[0])[9:-4]
    src, dst = os.path.join(B, "soilraw-%s.geojsonl" % sym), os.path.join(B, "soils-%s.geojsonl" % sym)
    n = miss = 0
    with open(src, encoding="utf-8") as fi, open(dst, "w", encoding="utf-8") as fo:
        for line in fi:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            f = json.loads(line)
            k = str(f["properties"].get("MUKEY") or "")
            p = props.get(k)
            if p is None:
                miss += 1
                p = {}
            f["properties"] = {kk: vv for kk, vv in p.items() if vv is not None}
            fo.write(json.dumps(f, separators=(",", ":")) + "\n")
            n += 1
    os.remove(src)
    total += n
    print("  %s: %d polygons, %d map units%s" % (sym.upper(), n, len(props), (", %d unmatched" % miss) if miss else ""))
print("  %d soil polygons in all" % total)
PY
$TIPPE -o "$B/soils.pmtiles" -l soils -n "Soils" -Z10 -z14 --drop-densest-as-needed --extend-zooms-if-still-dropping "$B"/soils-*.geojsonl

echo "== 3. check and install"
python3 - "$B" <<'PY'
import os, struct, sys
B = sys.argv[1]
for n in ("flood", "soils"):
    p = os.path.join(B, n + ".pmtiles")
    h = open(p, "rb").read(127)
    if h[:7] != b"PMTiles" or h[7] != 3:
        sys.exit("STOP: %s is not a PMTiles v3 file" % p)
    minz, maxz = h[100], h[101]
    print("  %-8s %7.1f MB  zoom %d-%d  ok" % (n, os.path.getsize(p) / 1e6, minz, maxz))
PY
cp "$B/flood.pmtiles" "$B/soils.pmtiles" "$OUT/"
rm -f "$B"/*.geojsonl
ls -la "$OUT"
echo "== done: layers in $OUT"
