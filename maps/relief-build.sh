#!/usr/bin/env bash
# Build two map layers for Washington, Oregon, Idaho and Montana from the USGS 1 arc-second elevation tiles that
# relief-fetch.py downloads (work/relief/src):
#   maps/layers/relief.pmtiles     shaded relief: shadows and light on the slopes, see-through on flat ground, so it
#                                  lies over the aerial photos or the street map. Zoom 5 to 12 (about 30 m).
#   maps/layers/contours.pmtiles   contour lines every 200 ft, with 1,000 ft lines heavier and labeled. Lines from
#                                  zoom 11 (the 1,000 ft ones from zoom 9); the map draws them deeper than that.
# Runs on the workbench in WSL:  bash relief-build.sh      (about 1 to 3 hours; work space about 25 GB in work/relief)
# Rerunnable: finished stages are kept (delete work/relief/build to start over). Writes only in work/relief and the
# two output files, whose manifest lines it updates on a rebuild (backup first). Deletes nothing else.
#
# Needs: gdal-bin, tippecanoe, pmtiles, python3
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"
S=$ALX_STAGING
W=$ALX_WORKBENCH/work/relief
B=$W/build
OUT=$S/maps/layers
L=$ALX_WORKBENCH/work/additions/new-files.txt

workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
pgrep -f 'ocr-batch\.py' >/dev/null && { echo "STOP: ocr-batch.py is running - run this after the OCR (it updates the manifest)"; exit 1; }
for t in gdalbuildvrt gdalwarp gdaldem gdal_translate gdaladdo gdal_contour gdalinfo tippecanoe pmtiles python3; do
  command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }
done
shopt -s nullglob; TIFS=("$W"/src/USGS_1_*.tif); shopt -u nullglob
[ ${#TIFS[@]} -gt 50 ] || { echo "STOP: only ${#TIFS[@]} elevation tiles in $W/src - run relief-fetch.py first"; exit 1; }
mkdir -p "$B/contour" "$OUT"
NPROC=$(nproc)

FORMATS=$(gdalinfo --formats)
if grep -qi '^ *WEBP' <<<"$FORMATS"; then FMT=(-co TILE_FORMAT=WEBP -co QUALITY=80); else FMT=(-co TILE_FORMAT=PNG8 -co DITHER=NO); fi

echo "== 1. one elevation map from ${#TIFS[@]} tiles"
gdalbuildvrt -q -overwrite "$B/dem.vrt" "${TIFS[@]}"

echo "== 2. shaded relief"
if [ ! -s "$B/relief.pmtiles" ]; then
  if [ ! -s "$B/dem3857.tif" ]; then
    echo "   reprojecting to the web map's grid at zoom 12 (about 38 m; the slowest step)"
    gdalwarp -q -overwrite -t_srs EPSG:3857 -tr 38.21851414 38.21851414 -tap -r bilinear -multi -wo NUM_THREADS=ALL_CPUS -wm 2048 \
      -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=3 -co BIGTIFF=YES "$B/dem.vrt" "$B/dem3857.tmp.tif"
    mv "$B/dem3857.tmp.tif" "$B/dem3857.tif"
  fi
  # the web map's grid stretches distances by about 1.45 at these latitudes; -z 2 makes up for it and lifts the relief a little
  gdaldem hillshade -q -multidirectional -z 2 -compute_edges -co TILED=YES -co COMPRESS=DEFLATE -co BIGTIFF=YES \
    "$B/dem3857.tif" "$B/hillshade.tif"
  # grey shading -> dark shadows and faint highlights over transparency (flat ground, about 180, is see-through)
  cat > "$B/ramp.txt" <<'EOF'
nv 0 0 0 0
1 18 22 32 185
90 18 22 32 120
150 18 22 32 40
178 18 22 32 0
205 255 248 230 0
255 255 248 230 70
EOF
  gdaldem color-relief -q -alpha -co TILED=YES -co COMPRESS=DEFLATE -co BIGTIFF=YES "$B/hillshade.tif" "$B/ramp.txt" "$B/relief-rgba.tif"
  rm -f "$B/relief.mbtiles"
  gdal_translate -q -of MBTILES "${FMT[@]}" -co ZOOM_LEVEL_STRATEGY=UPPER -co RESAMPLING=BILINEAR -co NAME="Shaded relief" \
    "$B/relief-rgba.tif" "$B/relief.mbtiles"
  gdaladdo -q -r average "$B/relief.mbtiles" 2 4 8 16 32 64 128
  pmtiles convert "$B/relief.mbtiles" "$B/relief.pmtiles.tmp" >/dev/null
  mv "$B/relief.pmtiles.tmp" "$B/relief.pmtiles"
fi
echo "   relief.pmtiles: $(du -h "$B/relief.pmtiles" | cut -f1)"

echo "== 3. contour lines, one degree square at a time ($NPROC at once)"
one() {   # one <tile name>: contours for that one-degree square, in feet, as tippecanoe-ready lines
  local t=$1 n w out=$B/contour/$1.geojsonl
  [ -s "$out" ] && return 0
  n=${t:1:2}; w=${t:4:3}
  # exactly the square (the tiles overlap a little), sampled at about 60 m: smooth enough for a map, half the size
  gdal_translate -q -of VRT -projwin "-$w" "$n" "$((10#$w * -1 + 1))" "$((10#$n - 1))" -outsize 1800 1800 -r average \
    "$B/dem.vrt" "$B/contour/$t.vrt"
  rm -f "$B/contour/$t.raw.geojsonl"
  gdal_contour -q -a m -i 60.96 -f GeoJSONSeq "$B/contour/$t.vrt" "$B/contour/$t.raw.geojsonl"
  python3 - "$B/contour/$t.raw.geojsonl" "$out.tmp" <<'PY'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
def r(c): return [round(c[0], 5), round(c[1], 5)]
with open(dst, "w") as o:
    for line in open(src):
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        ft = int(round(f["properties"]["m"] * 3.28084 / 10.0)) * 10
        if ft <= 0 or not f.get("geometry"):
            continue
        g = f["geometry"]
        g["coordinates"] = [r(c) for c in g["coordinates"]] if g["type"] == "LineString" else [[r(c) for c in l] for l in g["coordinates"]]
        idx = ft % 1000 == 0
        o.write(json.dumps({"type": "Feature", "tippecanoe": {"minzoom": 9 if idx else 11},
                            "properties": {"ft": ft, "i": 1 if idx else 0}, "geometry": g}, separators=(",", ":")) + "\n")
PY
  mv "$out.tmp" "$out"
  rm -f "$B/contour/$t.raw.geojsonl" "$B/contour/$t.vrt"
}
export -f one; export B
printf '%s\n' "${TIFS[@]}" | sed 's#.*/USGS_1_\(n[0-9]*w[0-9]*\)\.tif#\1#' | xargs -P "$NPROC" -I{} bash -c 'one {}'
echo "   $(ls "$B"/contour/*.geojsonl | wc -l) squares, $(du -ch "$B"/contour/*.geojsonl | tail -1 | cut -f1) of lines"

echo "== 4. contour tiles"
if [ ! -s "$B/contours.pmtiles" ]; then
  tippecanoe --force --quiet --read-parallel -o "$B/contours.pmtiles.tmp.pmtiles" -l contour -n "Contours" \
    -Z9 -z13 --simplification=4 --maximum-tile-bytes=2000000 --drop-densest-as-needed "$B"/contour/*.geojsonl
  mv "$B/contours.pmtiles.tmp.pmtiles" "$B/contours.pmtiles"
fi
echo "   contours.pmtiles: $(du -h "$B/contours.pmtiles" | cut -f1)"

cp "$B/relief.pmtiles" "$OUT/relief.pmtiles"
cp "$B/contours.pmtiles" "$OUT/contours.pmtiles"

# manifest lines for layers built before (a rebuild), backed up first; new files get theirs from additions-push.sh
python3 - "$S/MANIFEST.sha256" maps/layers/relief.pmtiles maps/layers/contours.pmtiles <<'PY'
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
                shutil.copy2(man, man + ".before-relief-" + time.strftime("%Y%m%d-%H%M%S"))
            lines[i] = h.hexdigest() + ln[64:]; changed += 1
if changed:
    open(man + ".tmp", "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
    os.replace(man + ".tmp", man)
    print("== manifest: %d line(s) updated for the rebuilt layers (backup kept)" % changed)
PY
mkdir -p "$(dirname "$L")"; touch "$L"
{ cat "$L"; echo maps/layers/relief.pmtiles; echo maps/layers/contours.pmtiles; } | sed '/^$/d' | sort -u > "$L.tmp"
mv "$L.tmp" "$L"
echo "== done. Listed for additions-push.sh. The work files in $W/build (about 20 GB) can go once the map looks right."
