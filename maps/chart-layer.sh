#!/usr/bin/env bash
# Build the Alexandria nautical chart layer from the NOAA electronic charts (S-57 ENC) in maps/*_ENCs.zip
# (WA_ENCs.zip, and OR_ENCs.zip since 8 Nov: the Oregon coast and the Columbia River). A chart cell that comes in
# both states' zips is read once.
# Runs on the workbench in WSL. Output: /mnt/workbench/staging/maps/layers/chart.pmtiles (one vector layer, "chart").
#
# What goes in: depth areas and dredged areas (shaded by depth), depth contours, soundings, coastline, land,
# rocks, wrecks and obstructions, buoys, beacons and lights (with their light characteristics), anchorage,
# restricted and fairway areas, bridges with clearance.
# Each chart cell has a scale band (the third character of its name: US1 overview ... US6 berthing). A cell shows
# from its band's zoom upward, and where a more detailed cell covers the same water, the less detailed cell's points
# and lines stop at the zoom where the detailed one takes over - so soundings never pile up from two charts.
# NOT FOR NAVIGATION: a reference picture of the charts, not a certified chart display.
#
# Needs: gdal-bin, tippecanoe, python3-shapely
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"

shopt -s nullglob
ZIPS=($ALX_STAGING/maps/*_ENCs.zip)
shopt -u nullglob
W=$ALX_WORKBENCH/work/charts
B=$W/build
OUT=$ALX_STAGING/maps/layers
CLASSES="M_COVR DEPARE DRGARE LNDARE COALNE DEPCNT SOUNDG OBSTRN UWTROC WRECKS BOYLAT BOYCAR BOYSAW BOYSPP BOYISD BCNLAT BCNCAR BCNSAW BCNSPP BCNISD LIGHTS ACHARE RESARE FAIRWY BRIDGE"

workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
pgrep -f 'ocr-batch\.py' >/dev/null && { echo "STOP: ocr-batch.py is running - run this after the OCR (it updates the manifest)"; exit 1; }
for t in ogr2ogr ogrinfo tippecanoe python3; do command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }; done
python3 -c "import shapely" 2>/dev/null || { echo "STOP: sudo apt-get install -y python3-shapely"; exit 1; }
# (read the list into a variable first: with pipefail, "ogrinfo | grep -q" fails whenever grep stops reading early)
FORMATS=$(ogrinfo --formats 2>/dev/null || true)
grep -qE '^ *S57 ' <<<"$FORMATS" || { echo "STOP: this GDAL has no S-57 driver"; exit 1; }
[ ${#ZIPS[@]} -gt 0 ] || { echo "STOP: no maps/*_ENCs.zip in staging"; exit 1; }

echo "== 1. unpack the charts"
NEWEST=""
for Z in "${ZIPS[@]}"; do
    st=$(basename "$Z" .zip)
    # (the Washington charts were unpacked straight into enc/ before 8 Nov: those stay where they are)
    if [ "$st" = WA_ENCs ] && [ -d "$W/enc/ENC_ROOT" ]; then :
    elif [ ! -d "$W/enc/$st" ] || [ "$Z" -nt "$W/enc/$st" ]; then
        echo "  unpacking $(basename "$Z")"
        rm -rf "$W/enc/$st"; mkdir -p "$W/enc/$st"
        python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$Z" "$W/enc/$st"
    fi
    if [ -z "$NEWEST" ] || [ "$Z" -nt "$NEWEST" ]; then NEWEST=$Z; fi
done
# one copy of each cell (the Columbia River charts come in both the Washington and the Oregon zip)
mapfile -t CELLS < <(find "$W/enc" -iname '*.000' | awk -F/ '!seen[$NF]++' | sort)
echo "  ${#CELLS[@]} chart cells"
[ "${#CELLS[@]}" -gt 0 ] || { echo "STOP: no .000 chart cells in the zip"; exit 1; }
for b in 1 2 3 4 5 6; do n=$(printf '%s\n' "${CELLS[@]}" | xargs -n1 basename | grep -c "^..${b}" || true); [ "$n" = 0 ] || echo "    band $b: $n cells"; done

echo "== 2. read the chart objects"
export OGR_S57_OPTIONS="RETURN_PRIMITIVES=OFF,RETURN_LINKAGES=OFF,LNAM_REFS=OFF,SPLIT_MULTIPOINT=ON,ADD_SOUNDG_DEPTH=ON,UPDATES=APPLY,RECODE_BY_DSSI=ON"
if [ -d "$B/raw" ] && [ "$B/raw" -nt "$NEWEST" ] && [ -n "$(ls -A "$B/raw" 2>/dev/null)" ]; then
    echo "  reusing the $(ls "$B/raw" | wc -l) object files already read (delete $B to re-read the charts)"
else
rm -rf "$B"; mkdir -p "$B/raw"
i=0
for c in "${CELLS[@]}"; do
    cell=$(basename "$c" .000)
    have=$(ogrinfo -ro -q "$c" 2>/dev/null | sed -n 's/^[0-9]*: \([A-Z_]*\).*/\1/p' | tr '\n' ' ')
    [ -n "$have" ] || have="$CLASSES"     # listing not understood: just try every class
    for cls in $CLASSES; do
        case " $have " in *" $cls "*) ;; *) continue ;; esac
        ogr2ogr -f GeoJSONSeq -t_srs EPSG:4326 -skipfailures "$B/raw/$cell.$cls.geojsonl" "$c" "$cls" 2>>"$B/ogr-warnings.txt" || true
    done
    i=$((i + 1)); [ $((i % 20)) = 0 ] && echo "  $i of ${#CELLS[@]} cells read"
done
echo "  ${#CELLS[@]} of ${#CELLS[@]} cells read ($(ls "$B/raw" | wc -l) object files)"
fi
rm -f "$B/chart.geojsonl" "$B/chart.pmtiles" "$B/chart.pmtiles-journal"

echo "== 3. simplify, label, and sort by chart detail"
python3 - "$B" <<'PY'
import glob, json, os, re, sys
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.prepared import prep
B = sys.argv[1]
BANDZ = {1: 0, 2: 6, 3: 9, 4: 11, 5: 12, 6: 13}      # zoom where each scale band starts showing (tiles stop at 14)
COL = {"1": "white", "2": "black", "3": "red", "4": "green", "5": "blue", "6": "yellow", "7": "grey", "8": "brown",
       "9": "amber", "10": "violet", "11": "orange", "12": "magenta", "13": "pink"}
LCOL = {"1": "W", "3": "R", "4": "G", "6": "Y", "5": "Bu", "9": "Am", "11": "Or", "10": "Vi"}
LITCHR = {"1": "F", "2": "Fl", "3": "LFl", "4": "Q", "5": "VQ", "6": "UQ", "7": "Iso", "8": "Oc", "9": "IQ",
          "10": "IVQ", "11": "IUQ", "12": "Mo", "13": "FFl", "14": "Fl+LFl", "15": "OcFl", "16": "FLFl",
          "17": "Al.Oc", "18": "Al.LFl", "19": "Al.Fl", "20": "Al.Gr", "25": "Q+LFl", "26": "VQ+LFl",
          "27": "UQ+LFl", "28": "Al", "29": "Al.FFl"}
CATLAM = {"1": "port-hand mark (leave to port returning from sea)", "2": "starboard-hand mark (leave to starboard returning from sea)",
          "3": "preferred channel to starboard", "4": "preferred channel to port"}
CATCAM = {"1": "north cardinal", "2": "east cardinal", "3": "south cardinal", "4": "west cardinal"}
BOYSHP = {"1": "conical (nun)", "2": "can", "3": "spherical", "4": "pillar", "5": "spar", "6": "barrel", "7": "super-buoy", "8": "ice buoy"}
WATLEV = {"1": "partly submerged at high water", "2": "always dry", "3": "always under water", "4": "covers and uncovers",
          "5": "awash", "6": "subject to flooding", "7": "floating"}
CATOBS = {"1": "snag or stump", "2": "wellhead", "3": "diffuser", "4": "crib", "5": "fish haven", "6": "foul area",
          "7": "foul ground", "8": "ice boom", "9": "ground tackle", "10": "boom"}
CATWRK = {"1": "non-dangerous wreck", "2": "dangerous wreck", "3": "wreck remains", "4": "wreck, mast showing", "5": "wreck, hull showing"}
KIND = {"BOYLAT": "Buoy", "BOYCAR": "Buoy", "BOYSAW": "Safe-water buoy", "BOYSPP": "Special-purpose buoy", "BOYISD": "Isolated-danger buoy",
        "BCNLAT": "Beacon", "BCNCAR": "Beacon", "BCNSAW": "Safe-water beacon", "BCNSPP": "Special-purpose beacon", "BCNISD": "Isolated-danger beacon"}

def lst(v):
    if v is None: return []
    if isinstance(v, list): return [str(x) for x in v if x not in (None, "")]
    return [x for x in re.split(r"[,\s]+", str(v)) if x]
def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None
def ft(m): return None if m is None else round(m * 3.28084, 1)
def band_of(cell):
    return int(cell[2]) if len(cell) > 2 and cell[2].isdigit() and 1 <= int(cell[2]) <= 6 else 3

# coverage of every band, from the M_COVR (CATCOV=1) records
cov = {}
for f in glob.glob(os.path.join(B, "raw", "*.M_COVR.geojsonl")):
    b = band_of(os.path.basename(f).split(".")[0])
    for line in open(f, encoding="utf-8"):
        line = line.strip().lstrip("\x1e")
        if not line: continue
        g = json.loads(line)
        if str(g["properties"].get("CATCOV")) == "1" and g.get("geometry"):
            try: cov.setdefault(b, []).append(shape(g["geometry"]).buffer(0))
            except Exception: pass
covp = {b: prep(unary_union(gs)) for b, gs in cov.items()}
cova = {b: unary_union(gs) for b, gs in cov.items()}
print("  coverage by band: " + ", ".join("%d: %d cells" % (b, len(gs)) for b, gs in sorted(cov.items())))

def pieces(b, geom):
    """Split a feature where a more detailed chart takes over: yields (geometry, maxzoom or None).
    Inside the detailed chart's coverage the feature stops one zoom before that chart starts showing;
    outside it the feature carries on to the deepest zoom."""
    for c in sorted(k for k in covp if k > b):
        if not covp[c].intersects(geom):
            continue
        try:
            if covp[c].contains(geom):
                yield geom, BANDZ[c] - 1
                return
            inside, outside = geom.intersection(cova[c]), geom.difference(cova[c])
        except Exception:
            yield geom, BANDZ[c] - 1          # geometry too odd to split: hand it over whole
            return
        for part, z in ((same_kind(inside, geom), BANDZ[c] - 1), (same_kind(outside, geom), None)):
            if part is not None:
                yield part, z
        return
    yield geom, None

def same_kind(g, like):
    """Keep only the parts of a split that match the original (cutting a polygon can leave stray lines)."""
    if g is None or g.is_empty:
        return None
    want = {"Polygon": "Polygon", "MultiPolygon": "Polygon", "LineString": "LineString",
            "MultiLineString": "LineString", "Point": "Point", "MultiPoint": "Point"}.get(like.geom_type)
    if g.geom_type.replace("Multi", "") == want:
        return g
    if g.geom_type == "GeometryCollection":
        keep = [p for p in g.geoms if p.geom_type.replace("Multi", "") == want and not p.is_empty]
        if keep:
            return unary_union(keep)
    return None

def props(cls, p):
    o = {"cls": cls}
    name = p.get("OBJNAM") or p.get("NOBJNM")
    if name: o["name"] = name
    if cls in ("DEPARE", "DRGARE"):
        o["d1"], o["d2"] = num(p.get("DRVAL1")), num(p.get("DRVAL2"))
    elif cls == "DEPCNT":
        o["v"] = num(p.get("VALDCO"))
    elif cls == "SOUNDG":
        o["v"] = num(p.get("DEPTH"))
    elif cls in ("OBSTRN", "UWTROC", "WRECKS"):
        o["v"] = num(p.get("VALSOU"))
        w = WATLEV.get(str(p.get("WATLEV") or ""))
        what = {"OBSTRN": CATOBS.get(str((lst(p.get("CATOBS")) or [""])[0]), "obstruction"),
                "UWTROC": "rock", "WRECKS": CATWRK.get(str(p.get("CATWRK") or ""), "wreck")}[cls]
        o["desc"] = what[0].upper() + what[1:] + (", " + w if w else "")
    elif cls.startswith(("BOY", "BCN")):
        cols = [COL.get(c, c) for c in lst(p.get("COLOUR"))]
        o["col"] = cols[0] if cols else "grey"
        bits = [KIND.get(cls, "Buoy")]
        if p.get("CATLAM"): bits.append(CATLAM.get(str(p["CATLAM"]), ""))
        if p.get("CATCAM"): bits.append(CATCAM.get(str(p["CATCAM"]), ""))
        if cls.startswith("BOY") and p.get("BOYSHP"): bits.append(BOYSHP.get(str(p["BOYSHP"]), ""))
        if cols: bits.append(" and ".join(cols))
        o["desc"] = ", ".join(x for x in bits if x)
    elif cls == "LIGHTS":
        cols = lst(p.get("COLOUR"))
        o["col"] = COL.get(cols[0], "yellow") if cols else "yellow"
        ch = LITCHR.get(str((lst(p.get("LITCHR")) or [""])[0]), "")
        grp = (p.get("SIGGRP") or "").strip()
        grp = grp if grp and grp != "()" else ""
        per, hgt, rng = num(p.get("SIGPER")), num(p.get("HEIGHT")), num(p.get("VALNMR"))
        s = ch + grp + " " + "".join(LCOL.get(c, "") for c in cols)
        if per: s += " %gs" % per
        if hgt: s += " %gft" % round(hgt * 3.28084)
        if rng: s += " %gM" % rng
        o["desc"] = "Light " + s.strip()
        if p.get("SECTR1") not in (None, "") and p.get("SECTR2") not in (None, ""):
            o["desc"] += " (sector %s° to %s°)" % (p["SECTR1"], p["SECTR2"])
    elif cls == "BRIDGE":
        v = num(p.get("VERCLR"))
        if v: o["desc"] = "Bridge, vertical clearance %g ft" % round(v * 3.28084)
    elif cls == "RESARE":
        o["desc"] = "Restricted area"
    elif cls == "ACHARE":
        o["desc"] = "Anchorage area"
    elif cls == "FAIRWY":
        o["desc"] = "Fairway"
    return {k: v for k, v in o.items() if v is not None and v != ""}

out = open(os.path.join(B, "chart.geojsonl"), "w", encoding="utf-8")
counts, capped = {}, 0
for f in sorted(glob.glob(os.path.join(B, "raw", "*.geojsonl"))):
    cell, cls = os.path.basename(f).split(".")[:2]
    if cls == "M_COVR": continue
    b = band_of(cell)
    for line in open(f, encoding="utf-8"):
        line = line.strip().lstrip("\x1e")
        if not line: continue
        g = json.loads(line)
        if not g.get("geometry"): continue
        o = props(cls, g.get("properties") or {})
        o["band"] = b
        if g["geometry"]["type"] == "Point":             # soundings carry depth as a 3rd coordinate; it's in "v"
            g["geometry"]["coordinates"] = g["geometry"]["coordinates"][:2]
        try:
            geom = shape(g["geometry"])
            parts = list(pieces(b, geom))
        except Exception:
            parts = [(None, None)]
        for part, maxz in parts:
            if maxz is not None and maxz < BANDZ[b]:
                continue                                 # a more detailed chart covers this from the start
            tip = {"minzoom": BANDZ[b]}
            if maxz is not None:
                tip["maxzoom"] = maxz
                capped += 1
            gj = g["geometry"] if part is None or len(parts) == 1 and maxz is None else mapping(part)
            out.write(json.dumps({"type": "Feature", "tippecanoe": tip, "properties": o, "geometry": gj},
                                 separators=(",", ":")) + "\n")
        counts[cls] = counts.get(cls, 0) + 1
out.close()
print("  " + ", ".join("%s %d" % kv for kv in sorted(counts.items())))
print("  %d features (or parts) hand over to a more detailed chart as you zoom in" % capped)
if not counts.get("DEPARE") or not counts.get("SOUNDG"):
    sys.exit("STOP: no depth areas or soundings were read - send the lines above and $B/ogr-warnings.txt")
PY

echo "== 4. tiles"
tippecanoe --force --quiet --read-parallel -o "$B/chart.pmtiles" -l chart -n "Nautical charts (NOAA ENC)" \
    -Z0 -z14 --drop-densest-as-needed "$B/chart.geojsonl"
python3 - "$B/chart.pmtiles" <<'PY'
import os, sys
p = sys.argv[1]; h = open(p, "rb").read(127)
if h[:7] != b"PMTiles" or h[7] != 3: sys.exit("STOP: %s is not a PMTiles v3 file" % p)
print("  chart.pmtiles: %.1f MB, zoom %d-%d, ok" % (os.path.getsize(p) / 1e6, h[100], h[101]))
PY
cp "$B/chart.pmtiles" "$OUT/chart.pmtiles"
rm -rf "$B/raw" "$B/chart.geojsonl"
echo "== done: $OUT/chart.pmtiles"

# manifest: on a rebuild, bring the layer's line up to date (backup first); then list it for additions-push.sh,
# which copies it to the Pi and checks it there
python3 - "$ALX_STAGING/MANIFEST.sha256" maps/layers/chart.pmtiles <<'PY'
import hashlib, os, shutil, sys, time
man = sys.argv[1]; S = os.path.dirname(man)
lines = open(man, encoding="utf-8", errors="surrogateescape").read().split("\n")
changed = 0
for rel in sys.argv[2:]:
    h = hashlib.sha256()
    with open(os.path.join(S, rel), "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    for i, ln in enumerate(lines):
        p = ln[66:]
        if (p[2:] if p.startswith("./") else p) == rel and ln[:64] != h.hexdigest():
            if not changed:
                shutil.copy2(man, man + ".before-layers-" + time.strftime("%Y%m%d-%H%M%S"))
            lines[i] = h.hexdigest() + ln[64:]; changed += 1
if changed:
    open(man + ".tmp", "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
    os.replace(man + ".tmp", man)
    print("== manifest: %d line(s) updated for the rebuilt layer (backup kept)" % changed)
PY
LIST=$ALX_WORKBENCH/work/additions/new-files.txt
mkdir -p "$(dirname "$LIST")"; touch "$LIST"
{ cat "$LIST"; echo maps/layers/chart.pmtiles; } | sed '/^$/d' | sort -u > "$LIST.tmp"
mv "$LIST.tmp" "$LIST"
echo "== listed for additions-push.sh: bash $ALX_REPO/acquire/additions/additions-push.sh \$(piip)"
