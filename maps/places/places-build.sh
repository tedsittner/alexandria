#!/usr/bin/env bash
# Build the map's "Show on map" layers (Dec 2026):
#   places.pmtiles  points: emergency help, water, supplies and camping, fish-stocking lakes, boat launches, mines
#   crops.pmtiles   2025 orchards, vineyards, and berry and asparagus fields (USDA Cropland Data Layer)
# both into staging/maps/layers, listed for additions-push.sh. Then: bash apps/map/map-install.sh
#
#   bash maps/places/places-build.sh           both
#   bash maps/places/places-build.sh places    places only (about 10 minutes)
#   bash maps/places/places-build.sh crops     crops only (the first run downloads the four states' crop maps from CropScape; under an hour)
#
# Sources, downloaded once into <workbench>/work/places and reused:
#   OpenStreetMap: the four-state file the street map was built from (work/planetiler/northwest.osm.pbf)
#   National Inventory of Dams (USACE), USGS Mineral Resources Data System, WDFW fish plants (data.wa.gov),
#   Census cartographic boundaries (states, counties), USDA NASS 2025 Cropland Data Layer (per state, from CropScape at George Mason University).
# If a download is refused, save the file by hand into "C:\Alexandria\Downloads" under the name the
# message gives; the script picks it up from there. Deletes nothing outside work/places.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
d="$HERE"; while [ "$d" != "/" ] && [ ! -f "$d/catalog/sitecfg.py" ]; do d="$(dirname "$d")"; done
if [ -f "$d/catalog/sitecfg.py" ]; then _alx=$(python3 "$d/catalog/sitecfg.py" --sh) && eval "$_alx"; fi
WB=${ALX_WORKBENCH:-/mnt/workbench}
ST=${ALX_STAGING:-$WB/staging}
DL="${ALX_DELIVERY:-/mnt/c/Alexandria}/Downloads"
W=$WB/work/places
OUTDIR=$ST/maps/layers
LIST=$WB/work/additions/new-files.txt
WHAT=${1:-all}
case "$WHAT" in all|places|crops) ;; *) echo "usage: $0 [all|places|crops]"; exit 2 ;; esac

[ -f "$WB/.alexandria-workbench" ] || { echo "STOP: the workbench isn't mounted (workbench mount)"; exit 1; }
for t in osmium ogr2ogr gdalwarp tippecanoe tile-join curl python3; do
    command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }
done
python3 -c "from osgeo import gdal, ogr; import numpy" 2>/dev/null || { echo "STOP: Python's GDAL bindings or numpy are missing: sudo apt-get install -y python3-gdal python3-numpy"; exit 1; }
running=$(pgrep -f 'ocr-batch\.py' || true)
[ -z "$running" ] || { echo "STOP: ocr-batch.py is running (it rewrites the manifest); try again when it's done"; exit 1; }
mkdir -p "$W" "$OUTDIR"
nfont=0
if [ -d "$ST/maps/fonts/Noto Sans Regular" ]; then nfont=$(find "$ST/maps/fonts/Noto Sans Regular" -name '*.pbf' | wc -l); fi
if [ "$nfont" -lt 256 ]; then
    echo "WARNING: staging/maps/fonts/Noto Sans Regular has $nfont of 256 glyph files; place names with characters outside them"
    echo "         can hide marks from zoom 14 on. The fonts come from map-assets.tar.gz (see where-things-live)."
fi

# get URL NAME: download into work/places once; or take NAME from Downloads if it was saved by hand
get() {
    local url=$1 out=$W/$2
    [ -s "$out" ] && return 0
    if [ -s "$DL/$2" ]; then cp "$DL/$2" "$out.part" && mv "$out.part" "$out"; echo "   $2: taken from Downloads"; return 0; fi
    echo "   downloading $2"
    if curl -fL --retry 3 --connect-timeout 30 -A "Alexandria offline library (household use)" -o "$out.part" "$url"; then
        mv "$out.part" "$out"
    else
        rm -f "$out.part"
        echo "STOP: couldn't download $url"
        echo "      Save it by hand as \"$2\" in $DL and run this again."
        exit 1
    fi
}

# put FILE: into staging/maps/layers, listed for additions-push.sh; a rebuilt file's manifest line is updated (backup first)
put() {
    local src=$1 name; name=$(basename "$1")
    local rel=maps/layers/$name
    mv "$src" "$OUTDIR/$name"
    mkdir -p "$(dirname "$LIST")"; touch "$LIST"
    { cat "$LIST"; echo "$rel"; } | grep -v '^$' | sort -u > "$LIST.new" && mv "$LIST.new" "$LIST"
    python3 - "$ST" "$rel" "$W" <<'PY'
import hashlib, os, shutil, sys, time
st, rel, w = sys.argv[1:4]
man = os.path.join(st, "MANIFEST.sha256")
if not os.path.exists(man):
    sys.exit(0)
lines = open(man, encoding="utf-8").read().split("\n")
hit = [i for i, l in enumerate(lines) if l[66:] in (rel, "./" + rel)]
if not hit:
    sys.exit(0)                                    # a new file: additions-push.sh adds its line
h = hashlib.sha256()
with open(os.path.join(st, rel), "rb") as f:
    for b in iter(lambda: f.read(1 << 22), b""):
        h.update(b)
shutil.copy2(man, os.path.join(w, "MANIFEST.sha256.before-%s" % time.strftime("%Y%m%d-%H%M%S")))
for i in hit:
    lines[i] = h.hexdigest() + "  " + lines[i][66:]
open(man + ".new", "w", encoding="utf-8").write("\n".join(lines))
os.replace(man + ".new", man)
print("   manifest line updated for", rel)
PY
    echo "== $rel: $(du -h "$OUTDIR/$name" | cut -f1), listed for additions-push.sh"
}

# tile_points LAYER FILE MAXZOOM: one tile set per "appear from zoom" group, built without per-feature minzoom (tippecanoe
# then drops a nearby point that should still show; seen with 2.49) and joined by the caller with tile-join
tile_points() {
    local layer=$1 src=$2 maxz=$3 dir=$W/tiles/$1 f z
    mkdir -p "$dir"
    rm -f "$dir"/z*.geojsonl "$dir"/z*.pmtiles
    python3 - "$src" "$dir" <<'PY'
import json, sys
src, d = sys.argv[1:3]
outs = {}
for line in open(src, encoding="utf-8"):
    f = json.loads(line)
    z = (f.pop("tippecanoe", None) or {}).get("minzoom", 0)
    if z not in outs:
        outs[z] = open("%s/z%02d.geojsonl" % (d, z), "w", encoding="utf-8")
    outs[z].write(json.dumps(f, ensure_ascii=False) + "\n")
PY
    for f in "$dir"/z*.geojsonl; do
        [ -e "$f" ] || continue
        z=$(basename "$f" .geojsonl); z=$((10#${z#z}))
        tippecanoe --force --quiet -o "${f%.geojsonl}.pmtiles" -l "$layer" -Z"$z" -z"$maxz" -r1 --no-feature-limit --no-tile-size-limit "$f"
    done
}

if [ "$WHAT" != crops ]; then
    PBF=$WB/work/planetiler/northwest.osm.pbf
    [ -s "$PBF" ] || { echo "STOP: $PBF is missing (bash maps/streets/streets-build.sh makes it)"; exit 1; }
    echo "== places, from $(basename "$PBF") ($(du -h "$PBF" | cut -f1)) and four public data sets"
    get "https://nid.sec.usace.army.mil/api/nation/csv" nid-nation.csv
    get "https://mrdata.usgs.gov/mrds/mrds-csv.zip" mrds-csv.zip
    get "https://data.wa.gov/api/views/6fex-3r7d/rows.csv?accessType=DOWNLOAD" wdfw-fish-plants.csv
    get "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip" cb_2023_us_county_500k.zip
    echo "   picking places out of OpenStreetMap"
    osmium tags-filter --overwrite -o "$W/places.osm.pbf" "$PBF" \
        nwr/amenity=hospital,clinic,doctors,dentist,pharmacy,fire_station,police,shelter,community_centre,townhall,library,drinking_water,fuel \
        nwr/healthcare=hospital,clinic,doctor,dentist,pharmacy nwr/man_made=water_tap nwr/natural=spring,water nwr/landuse=reservoir \
        nwr/shop=supermarket,convenience,greengrocer,butcher,general,farm,deli,bakery,health_food,frozen_food,seafood,wholesale,hardware,doityourself,agrarian,trade \
        nwr/tourism=camp_site nwr/leisure=slipway,marina nwr/social_facility=shelter
    osmium export --overwrite -f geojsonseq --geometry-types=point,polygon -o "$W/osm-places.geojsonl" "$W/places.osm.pbf"
    python3 "$HERE/places_build.py" places --osm "$W/osm-places.geojsonl" --nid "$W/nid-nation.csv" --mrds "$W/mrds-csv.zip" \
        --fish "$W/wdfw-fish-plants.csv" --counties "$W/cb_2023_us_county_500k.zip" --out "$W/places.geojsonl" --fish-log "$W/fish-unmatched.tsv"
    echo "   tiling"
    tile_points places "$W/places.geojsonl" 14
    tile-join --force --quiet --no-tile-size-limit -o "$W/places.pmtiles" \
        -n "Places" -A "&copy; OpenStreetMap contributors; USACE NID; USGS MRDS; WDFW" "$W"/tiles/places/z*.pmtiles
    put "$W/places.pmtiles"
    echo "   fish releases that couldn't be placed at a lake: $W/fish-unmatched.tsv"
fi

if [ "$WHAT" != places ]; then
    echo "== crops, from the USDA 2025 Cropland Data Layer"
    get "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_state_500k.zip" cb_2023_us_state_500k.zip
    # The national zip on nass.usda.gov failed for every address in Dec 2026, so each state's file comes from
    # CropScape (George Mason University's CDL service for USDA NASS): ask for the state's file, then download it.
    # A file saved by hand as CDL_2025_<fips>.tif in Downloads is used instead.
    cdl_state() {
        local fips=$1 st=$2 name="CDL_2025_$1.tif" ref=""
        if [ ! -s "$W/$name" ] && [ ! -s "$DL/$name" ]; then
            ref=$(curl -fsS --retry 3 --connect-timeout 30 -A "Alexandria offline library (household use)" \
                "https://nassgeodata.gmu.edu/axis2/services/CDLService/GetCDLFile?year=2025&fips=$fips" \
                | grep -o 'https\?://[^<]*\.tif' | head -1) || true
            if [ -z "$ref" ]; then
                echo "STOP: CropScape didn't hand over the 2025 file for $st."
                echo "      Save it by hand as \"$name\" in $DL (CropScape: nassgeodata.gmu.edu/CropScape, pick $st and 2025) and run this again."
                exit 1
            fi
        fi
        get "${ref:-none}" "$name"
    }
    CDLS=()
    for f in 53:WA 41:OR 16:ID 30:MT; do
        cdl_state "${f%%:*}" "${f##*:}"
        CDLS+=("$W/CDL_2025_${f%%:*}.tif")
    done
    if [ ! -s "$W/cdl-nw.tif" ]; then
        echo "   joining the four states into one 30 m map, cut to the state lines (about 10 minutes)"
        gdalwarp -overwrite -q -of GTiff -co COMPRESS=DEFLATE -co TILED=YES -co BIGTIFF=YES -wm 1024 -multi \
            -t_srs EPSG:5070 -tr 30 30 -r mode -srcnodata 0 -dstnodata 0 \
            -cutline "/vsizip/$W/cb_2023_us_state_500k.zip" -cl cb_2023_us_state_500k \
            -cwhere "STUSPS IN ('WA','OR','ID','MT')" -crop_to_cutline "${CDLS[@]}" "$W/cdl-nw.tif.part.tif"
        mv "$W/cdl-nw.tif.part.tif" "$W/cdl-nw.tif"
    fi
    echo "   tracing orchards, vineyards and berry fields"
    python3 "$HERE/places_build.py" crops --cdl "$W/cdl-nw.tif" --work "$W" --out-poly "$W/crops.geojsonl" --out-pts "$W/croppts.geojsonl"
    echo "   tiling"
    mkdir -p "$W/tiles"
    tippecanoe --force --quiet -o "$W/tiles/crop-areas.pmtiles" -l crop -Z7 -z13 --no-feature-limit --coalesce-smallest-as-needed \
        --simplification=2 "$W/crops.geojsonl"
    tile_points croppt "$W/croppts.geojsonl" 13
    tile-join --force --quiet --no-tile-size-limit -o "$W/crops.pmtiles" -n "Crops 2025" -A "USDA NASS Cropland Data Layer 2025" \
        "$W/tiles/crop-areas.pmtiles" "$W"/tiles/croppt/z*.pmtiles
    put "$W/crops.pmtiles"
fi
echo "Done. Next: additions-push.sh, then bash apps/map/map-install.sh (the page with the new panel)."
