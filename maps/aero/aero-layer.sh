#!/usr/bin/env bash
# Build the aeronautical chart layer for the library map from the FAA GeoTIFF zips in maps/aviation
# (Seattle.zip: the Seattle sectional; Seattle_TAC.zip: the Seattle and Portland terminal area charts).
# Runs on the workbench in WSL:   bash aero-layer.sh
# Output, in /mnt/workbench/staging/maps/layers:
#   aero-sectional.pmtiles   the sectional, zoom 6 to 12
#   aero-tac.pmtiles         the terminal area charts, zoom 10 to 13 (the map shows them over the sectional from zoom 10)
# Each chart is cut to its map area (the white margin with the legend and notes is left off: aero-frame.py finds it),
# reprojected to the web map's projection and tiled. The map loads only the tiles on screen, so it stays quick on a
# tablet where the 183 MB chart PDF does not. Rerun after saving a new chart edition into maps/aviation (charts
# reissue every 56 days). Writes only in work/aero and the two output files; deletes nothing else.
#
# Needs: gdal-bin, pmtiles (already installed for the aerial photos), python3
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"
S=$ALX_STAGING
IN=$S/maps/aviation
W=$ALX_WORKBENCH/work/aero
OUT=$S/maps/layers
HERE="$(cd "$(dirname "$0")" && pwd)"
FRAME=$HERE/aero-frame.py

workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
pgrep -f 'ocr-batch\.py' >/dev/null && { echo "STOP: ocr-batch.py is running - run this after the OCR (it updates the manifest)"; exit 1; }
for t in gdal_translate gdalwarp gdaladdo gdalbuildvrt gdalinfo pmtiles python3 unzip; do
  command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }
done
[ -f "$FRAME" ] || { echo "STOP: aero-frame.py must sit next to this script"; exit 1; }
ls "$IN"/*.zip >/dev/null 2>&1 || { echo "STOP: no chart zips in $IN"; exit 1; }
mkdir -p "$W"/{src,prev,vrt,warp} "$OUT"

# WEBP tiles carry transparency and are about a quarter the size of PNG; fall back to 8-bit PNG if this GDAL lacks WEBP
if gdalinfo --formats | grep -qi '^ *WEBP'; then FMT=(-co TILE_FORMAT=WEBP -co QUALITY=88); fmt=WEBP
else FMT=(-co TILE_FORMAT=PNG8 -co DITHER=NO); fmt=PNG8; fi
echo "== tile format: $fmt"

echo "== unpacking"
for z in "$IN"/*.zip; do unzip -q -o "$z" -d "$W/src"; done

sec=(); tac=()
for tif in "$W"/src/*.tif; do
  name=$(basename "$tif" .tif); key=${name// /_}
  case "$name" in
    *" SEC") kind=sec ;;
    *" TAC") kind=tac ;;
    *) echo "   $name: not a sectional or terminal area chart - left out"; continue ;;
  esac
  echo "== $name"
  gdal_translate -q -of PNM -expand rgb -outsize 12.5% 12.5% -r nearest "$tif" "$W/prev/$key.ppm"
  read -r pw ph x0 y0 x1 y1 < <(python3 "$FRAME" "$W/prev/$key.ppm")
  read -r fw fh < <(gdalinfo "$tif" | sed -n 's/^Size is \([0-9]*\), \([0-9]*\)/\1 \2/p')
  sx=$(python3 -c "print($fw/$pw)"); sy=$(python3 -c "print($fh/$ph)")
  read -r X Y WD HT < <(python3 -c "
sx,sy=$sx,$sy; x0,y0,x1,y1=$x0,$y0,$x1,$y1; fw,fh=$fw,$fh
X=max(0,int(x0*sx)+2); Y=max(0,int(y0*sy)+2); X1=min(fw,int((x1+1)*sx)-2); Y1=min(fh,int((y1+1)*sy)-2)
print(X,Y,X1-X,Y1-Y)")
  share=$(python3 -c "print(round(100*$WD*$HT/($fw*$fh)))")
  echo "   map area: $WD x $HT px from ($X, $Y) - ${share}% of the sheet"
  [ "$share" -ge 20 ] || { echo "STOP: the map area found for $name looks too small - check $W/prev/$key.ppm"; exit 1; }
  gdal_translate -q -of VRT -expand rgb -srcwin "$X" "$Y" "$WD" "$HT" "$tif" "$W/vrt/$key.vrt"
  gdalwarp -q -overwrite -t_srs EPSG:3857 -r bilinear -dstalpha -multi -wo NUM_THREADS=ALL_CPUS \
    -co TILED=YES -co COMPRESS=DEFLATE -co BIGTIFF=IF_SAFER "$W/vrt/$key.vrt" "$W/warp/$key.tif"
  if [ $kind = sec ]; then sec+=("$W/warp/$key.tif"); else tac+=("$W/warp/$key.tif"); fi
done
[ ${#sec[@]} -gt 0 ] || { echo "STOP: no sectional chart found in the zips"; exit 1; }

build() {   # build <name> <overview factors> <title> <files...>
  local n=$1 ov=$2 title=$3; shift 3
  echo "== tiling $n"
  gdalbuildvrt -q -overwrite "$W/$n.vrt" "$@"
  rm -f "$W/$n.mbtiles" "$W/$n.pmtiles"
  gdal_translate -q -of MBTILES "${FMT[@]}" -co ZOOM_LEVEL_STRATEGY=UPPER -co RESAMPLING=BILINEAR \
    -co NAME="$title" "$W/$n.vrt" "$W/$n.mbtiles"
  # gdal_translate writes only the deepest zoom; gdaladdo adds the zoomed-out levels
  gdaladdo -q -r average "$W/$n.mbtiles" $ov
  pmtiles convert "$W/$n.mbtiles" "$W/$n.pmtiles" >/dev/null
  pmtiles show "$W/$n.pmtiles" | grep -iE 'zoom|tile type' | sed 's/^/   /' || true
  cp "$W/$n.pmtiles" "$OUT/$n.pmtiles"
  echo "   $OUT/$n.pmtiles: $(du -h "$OUT/$n.pmtiles" | cut -f1)"
}
build aero-sectional "2 4 8 16 32 64" "FAA sectional charts" "${sec[@]}"
if [ ${#tac[@]} -gt 0 ]; then build aero-tac "2 4 8" "FAA terminal area charts" "${tac[@]}"; fi

# manifest: update the lines of layers built before (a new chart edition), back up first; new files are added by
# additions-push.sh, which reads the list below
python3 - "$S/MANIFEST.sha256" maps/layers/aero-sectional.pmtiles maps/layers/aero-tac.pmtiles <<'PY'
import hashlib, os, shutil, sys, time
man = sys.argv[1]; S = os.path.dirname(man)
lines = open(man, encoding="utf-8", errors="surrogateescape").read().split("\n")
changed = 0
for rel in sys.argv[2:]:
    if not os.path.isfile(os.path.join(S, rel)):
        continue
    h = hashlib.sha256()
    with open(os.path.join(S, rel), "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    for i, ln in enumerate(lines):
        p = ln[66:]
        if (p[2:] if p.startswith("./") else p) == rel and ln[:64] != h.hexdigest():
            if not changed:
                shutil.copy2(man, man + ".before-aero-" + time.strftime("%Y%m%d-%H%M%S"))
            lines[i] = h.hexdigest() + ln[64:]; changed += 1
if changed:
    open(man + ".tmp", "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
    os.replace(man + ".tmp", man)
    print("== manifest: %d line(s) updated for the rebuilt layers (backup kept)" % changed)
PY
L=$ALX_WORKBENCH/work/additions/new-files.txt
mkdir -p "$(dirname "$L")"; touch "$L"
{ cat "$L"; for f in maps/layers/aero-sectional.pmtiles maps/layers/aero-tac.pmtiles; do if [ -f "$S/$f" ]; then echo "$f"; fi; done; } | sed '/^$/d' | sort -u > "$L.tmp"
mv "$L.tmp" "$L"
echo "== done. Listed for additions-push.sh: bash $ALX_REPO/acquire/additions/additions-push.sh \$(piip)"
