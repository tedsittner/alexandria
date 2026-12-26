#!/usr/bin/env bash
# Statewide NAIP aerial photos for one more state, built the way Washington's were (22 Oct): every quarter-quad
# fetched at its 1.2 m overview level, warped to the web map's grid at zoom 16 (about 1.6 m on the ground), cut to
# the state line, tiled to WebP as tile-xyz.sh does and packed as maps/naip/<st>-z16.pmtiles. Outside the state is
# transparent, so the states sit side by side on the map.
#
#   bash naip-state.sh id plan            what's on AWS, how big, what's here already, free space - fetches nothing
#   bash naip-state.sh id fetch [zone..]  1. the quarter-quads (AWS requester-pays transfer: a few dollars a state)
#   bash naip-state.sh id warp  [zone..]  2. one statewide picture (several hours)
#   bash naip-state.sh id tiles           3. map tiles -> staging/maps/naip/id-z16.pmtiles, listed for additions-push.sh
#   (states: id, or, mt)
#
# A state with more photos than the workbench has room for (Montana, probably) goes one UTM zone at a time: fetch a
# zone, warp it into the statewide picture, delete that zone's photos, next zone. `plan` lists the zones and says
# whether that's needed. Without zone numbers, fetch and warp do every zone.
#
# Each step resumes where it stopped and skips finished work. Work goes in $ALX_WORKBENCH/imagery/<st>/. Apart from
# its own half-written files the script deletes nothing: when a folder can go, it prints the command and leaves the
# deleting to you, as a separate step.
#
# Needs: aws (configured, as for Washington), gdal-bin, pmtiles, and naip-env.sh and xyz2mbtiles.py beside this script
set -Eeuo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"
trap 'echo "STOP: naip-state.sh stopped unexpectedly at line $LINENO (exit code $?) - check this output"' ERR
st=${1:-}; step=${2:-}; shift 2 2>/dev/null || true; ZARGS=("$@")
usage() { echo "usage: bash naip-state.sh {id|or|mt} {plan|fetch|warp|tiles} [UTM zone ...]"; exit 1; }
case "$st" in
  id) NAME=Idaho;   FP=16 ;;
  or) NAME=Oregon;  FP=41 ;;
  mt) NAME=Montana; FP=30 ;;
  *) usage ;;
esac
IMG=$ALX_WORKBENCH/imagery
W=$IMG/$st
S=$ALX_STAGING
OUTF=$S/maps/naip/$st-z16.pmtiles
WARP=$W/warp/$st-z16.tif
WTMP=$W/warp/$st-z16.partial.tif
Z16=2.388657133579254
UA="Alexandria-offline-library/1.0 (household reference archive)"
workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
for t in aws gdal_translate gdalbuildvrt gdalwarp ogr2ogr pmtiles python3; do command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }; done
for f in "$ALX_REPO/maps/naip/naip-env.sh" "$ALX_REPO/maps/naip/xyz2mbtiles.py"; do [ -f "$f" ] || { echo "STOP: $f not found (it built Washington's photos)"; exit 1; }; done
source "$ALX_REPO/maps/naip/naip-env.sh"
mkdir -p "$W"/{z16src,vrt,warp} "$IMG/boundaries"
free_gb() { df -BG --output=avail $ALX_WORKBENCH | tail -1 | tr -dc 0-9; }
zone_of() { awk -F/ '{split($NF, a, "_"); print a[4]}'; }          # m_4211401_ne_11_060_20230712.tif -> 11

index() {   # the newest year on AWS and its keys -> $W/vrt/keys.txt (key per line), keys-sizes.txt (bytes key)
  if [ ! -s "$W/vrt/keys.txt" ]; then
    year=$(aws s3 ls --request-payer requester "s3://naip-visualization/$st/" | awk '/PRE/{gsub("/","",$2); print $2}' | grep -E '^[0-9]{4}$' | sort -n | tail -1 || true)
    [ -n "$year" ] || { echo "STOP: no NAIP years listed for $st"; exit 1; }
    res=$(aws s3 ls --request-payer requester "s3://naip-visualization/$st/$year/" | awk '/PRE/{gsub("/","",$2); print $2}' | sort -n | awk 'NR == 1')
    [ -n "$res" ] || { echo "STOP: no resolution folder under $st/$year"; exit 1; }
    echo "== $NAME: newest photos $year, $res"
    aws s3 ls --request-payer requester --recursive "s3://naip-visualization/$st/$year/$res/rgb/" \
      | awk '$4 ~ /\.tif$/ {print $3, $4}' > "$W/vrt/keys-sizes.tmp"
    [ -s "$W/vrt/keys-sizes.tmp" ] || { echo "STOP: no photos listed under $st/$year/$res/rgb/"; exit 1; }
    mv "$W/vrt/keys-sizes.tmp" "$W/vrt/keys-sizes.txt"
    awk '{print $2}' "$W/vrt/keys-sizes.txt" > "$W/vrt/keys.tmp" && mv "$W/vrt/keys.tmp" "$W/vrt/keys.txt"
    echo "$year $res" > "$W/vrt/year.txt"
  fi
  read -r YEAR RES < "$W/vrt/year.txt"
  CM=${RES%cm}
  PCT=$(python3 -c "print(round(100*$CM/120, 4))")        # sample down to about 1.2 m, as for Washington
  ALLZ=($(zone_of < "$W/vrt/keys.txt" | sort -u))
  if [ ${#ZARGS[@]} -gt 0 ]; then
    for z in "${ZARGS[@]}"; do inlist "$z" "${ALLZ[@]}" || { echo "STOP: $NAME has no UTM zone $z (zones: ${ALLZ[*]})"; exit 1; }; done
    ZONES=("${ZARGS[@]}")
  else
    ZONES=("${ALLZ[@]}")
  fi
}
want_n() { zone_of < "$W/vrt/keys.txt" | awk -v z="$1" '$0 == z {n++} END {print n + 0}'; }
# list checks in plain bash: under pipefail, `... | grep -q` can count a match as a failure (grep quits early)
inlist() { local x=$1 y; shift; for y in "$@"; do [ "$x" = "$y" ] && return 0; done; return 1; }
zone_done() { local d; d=$(done_zones); inlist "$1" $d; }
have_n() { if [ -d "$W/z16src/$1" ]; then find "$W/z16src/$1" -name '*.tif' | wc -l; else echo 0; fi; }
done_zones() { cat "$W/warp/zones-done.txt" 2>/dev/null || true; }
zone_gb() { zone_of < "$W/vrt/keys.txt" | paste -d' ' - "$W/vrt/keys-sizes.txt" | awk -v z="$1" -v d="$2" '$1 == z {s += $2} END {printf "%.0f", s/d}'; }

boundary() {   # the state line, from the Census Bureau's TIGER state outlines (one 10 MB download, kept for all three)
  if [ ! -s "$IMG/boundaries/$st.geojson" ]; then
    z=$IMG/boundaries/tl_2023_us_state.zip
    if [ ! -s "$z" ]; then
      python3 - "$UA" <<'RB' || { echo "STOP: robots.txt on www2.census.gov asks scripts not to fetch the state outlines"; exit 1; }
import sys, urllib.error, urllib.request, urllib.robotparser
UA = sys.argv[1]
rp = urllib.robotparser.RobotFileParser()
try:
    rp.parse(urllib.request.urlopen(urllib.request.Request("https://www2.census.gov/robots.txt", headers={"User-Agent": UA}), timeout=60).read().decode("utf-8", "replace").splitlines())
except urllib.error.HTTPError as e:
    rp.parse(["User-agent: *", "Disallow: /"] if e.code >= 500 else [])     # RFC 9309: 4xx = no rules
except Exception:
    rp.parse(["User-agent: *", "Disallow: /"])
sys.exit(0 if rp.can_fetch(UA, "https://www2.census.gov/geo/tiger/TIGER2023/STATE/tl_2023_us_state.zip") else 1)
RB
      curl -sSfL -A "$UA" -o "$z.part" https://www2.census.gov/geo/tiger/TIGER2023/STATE/tl_2023_us_state.zip
      mv "$z.part" "$z"
    fi
    # simplified to about 10 m (4 pixels at zoom 16): the full outline would slow the warp for no visible gain
    ogr2ogr -f GeoJSON "$IMG/boundaries/$st.geojson.tmp" "/vsizip/$z/tl_2023_us_state.shp" -where "STATEFP='$FP'" -simplify 0.0001
    mv "$IMG/boundaries/$st.geojson.tmp" "$IMG/boundaries/$st.geojson"
  fi
}

case "$step" in
plan)
  index
  echo "== $NAME $YEAR ($RES), fetched at ${PCT}% (about 1.2 m)"
  tot=0; big=0
  for z in "${ALLZ[@]}"; do
    gb=$(zone_gb "$z" 1e9); tot=$((tot + gb))
    g=$(( $(zone_gb "$z" "$(python3 -c "print(1e9 / ($CM / 120.0) ** 2)")") + 1 )); if [ "$g" -gt "$big" ]; then big=$g; fi
    printf '   UTM zone %s: %5s quarter-quads, %4s GB full size on AWS; %s fetched%s\n' "$z" "$(want_n "$z")" "$gb" "$(have_n "$z")" \
      "$(if zone_done "$z"; then echo ', warped'; fi)"
  done
  # rough: the 1.2 m copies hold (resolution / 1.2 m)^2 of the full-size pixels (a quarter at 60 cm, a sixteenth at
  # 30 cm); the zoom-16 picture is about a third of the copies (Idaho: 60 GB of copies, a 19 GB picture)
  src=$(python3 -c "print(int($tot * ($CM / 120.0) ** 2) + 1)"); warp=$((src / 3 + 1)); free=$(free_gb)
  echo "   estimate: about $src GB of photos to fetch, a $warp GB statewide picture, then about $((warp * 3)) GB while tiling"
  echo "   workbench free now: $free GB"
  if [ $((src + warp + 10)) -le "$free" ]; then
    echo "   room for all of it at once:  bash $ALX_REPO/maps/naip/naip-state.sh $st fetch   then   bash $ALX_REPO/maps/naip/naip-state.sh $st warp"
  elif [ $((big + warp + 10)) -le "$free" ]; then
    echo "   not room for all the photos at once: go one zone at a time, deleting each zone's photos after its warp:"
    for z in "${ALLZ[@]}"; do echo "      bash $ALX_REPO/maps/naip/naip-state.sh $st fetch $z;  bash $ALX_REPO/maps/naip/naip-state.sh $st warp $z;  (then delete $W/z16src/$z)"; done
  else
    echo "   STOP: even one zone at a time needs about $((big + warp + 10)) GB free - make room first"
  fi
  ;;
fetch)
  index
  todo=$W/vrt/todo.txt
  for z in "${ZONES[@]}"; do mkdir -p "$W/z16src/$z"; done
  while read -r k; do
    n=$(basename "$k"); z=$(echo "$n" | zone_of)
    inlist "$z" "${ZONES[@]}" || continue
    [ -s "$W/z16src/$z/$n" ] || echo "/vsis3/naip-visualization/$k"
  done < "$W/vrt/keys.txt" > "$todo"
  echo "== $NAME, zone(s) ${ZONES[*]}: $(wc -l < "$todo") quarter-quads to fetch at ${PCT}% (eight at a time)"
  rm -f "$W/fetch-fail.log"
  export W PCT
  one() {
    local src=$1 name z out
    name=$(basename "$src"); z=$(echo "$name" | awk -F_ '{print $4}'); out="$W/z16src/$z/$name"
    [ -s "$out" ] && return 0
    if GDAL_CACHEMAX=256 VSI_CACHE=FALSE gdal_translate -q -of GTiff -outsize "$PCT%" "$PCT%" -r average \
         -co TILED=YES -co COMPRESS=JPEG -co PHOTOMETRIC=YCBCR -co JPEG_QUALITY=90 "$src" "$out.part" 2>/dev/null; then
      mv "$out.part" "$out"
    else
      rm -f "$out.part"; echo "$src" >> "$W/fetch-fail.log"
    fi
  }
  export -f one
  xargs -P 8 -I{} bash -c 'one "$@"' _ {} < "$todo" &
  pid=$!
  while kill -0 $pid 2>/dev/null; do
    sleep 60
    kill -0 $pid 2>/dev/null || break
    printf '   %s fetched, %s, workbench free %s GB\n' "$(find "$W/z16src" -name '*.tif' | wc -l)" "$(du -sh "$W/z16src" | cut -f1)" "$(free_gb)"
  done
  wait $pid || true
  for z in "${ZONES[@]}"; do echo "   zone $z: $(have_n "$z") of $(want_n "$z") here, $(du -sh "$W/z16src/$z" | cut -f1)"; done
  if [ -s "$W/fetch-fail.log" ]; then
    echo "== $(wc -l < "$W/fetch-fail.log") didn't come through (list in $W/fetch-fail.log): run the same fetch again"
  else
    echo "== done. Next: bash $ALX_REPO/maps/naip/naip-state.sh $st warp ${ZARGS[*]}"
  fi
  ;;
warp)
  index; boundary
  if [ -s "$WARP" ]; then echo "== already warped: $WARP ($(du -h "$WARP" | cut -f1)). Next: bash $ALX_REPO/maps/naip/naip-state.sh $st tiles"; exit 0; fi
  if [ -e "$WTMP" ] && [ -z "$(done_zones)" ]; then
    echo "STOP: $WTMP is left from a warp that didn't finish. Delete it, then run this again:"
    echo "      rm $WTMP"; exit 1
  fi
  todo=(); for z in "${ZONES[@]}"; do zone_done "$z" || todo+=("$z"); done
  [ ${#todo[@]} -gt 0 ] || echo "   zone(s) ${ZONES[*]} already warped"
  srcs=()
  for z in "${todo[@]}"; do
    n=$(have_n "$z"); want=$(want_n "$z")
    [ "$n" -ge "$want" ] || [ "${PARTIAL:-}" = 1 ] || { echo "STOP: zone $z has $n of $want quarter-quads - run: bash $ALX_REPO/maps/naip/naip-state.sh $st fetch $z"
      echo "      (if a few keep failing, PARTIAL=1 bash $ALX_REPO/maps/naip/naip-state.sh $st warp $z goes ahead with those squares left blank)"; exit 1; }
    find "$W/z16src/$z" -name '*.tif' | sort > "$W/vrt/zone$z.txt"
    gdalbuildvrt -q -overwrite -input_file_list "$W/vrt/zone$z.txt" "$W/vrt/zone$z.vrt"
    srcs+=("$W/vrt/zone$z.vrt")
    echo "   UTM zone $z: $n quarter-quads"
  done
  if [ ${#srcs[@]} -gt 0 ]; then
    COMMON=(-r average -srcnodata "0 0 0" -wo UNIFIED_SRC_NODATA=YES -cutline "$IMG/boundaries/$st.geojson"
            -multi -wo NUM_THREADS=ALL_CPUS -wm 1024)
    echo "== warping zone(s) ${todo[*]} of $NAME to zoom 16 (hours) - started $(date +%H:%M)"
    if [ ! -s "$WTMP" ]; then
      # a new statewide picture, sized to the state line; blocks no zone has reached yet stay empty (sparse)
      gdalwarp -t_srs EPSG:3857 -tr $Z16 $Z16 -tap -crop_to_cutline -dstnodata None -wo INIT_DEST=0 "${COMMON[@]}" \
        -co TILED=YES -co COMPRESS=JPEG -co PHOTOMETRIC=YCBCR -co JPEG_QUALITY=85 -co BIGTIFF=YES -co SPARSE_OK=TRUE \
        -co NUM_THREADS=ALL_CPUS "${srcs[@]}" "$WTMP"
    else
      # later zones are drawn into the same picture, keeping what earlier zones put there
      gdalwarp "${COMMON[@]}" "${srcs[@]}" "$WTMP"
    fi
    printf '%s\n' "${todo[@]}" >> "$W/warp/zones-done.txt"
    echo "== warped $(date +%H:%M): $(du -h "$WTMP" | cut -f1) so far"
  fi
  left=(); for z in "${ALLZ[@]}"; do zone_done "$z" || left+=("$z"); done
  echo "   These photos are in the picture now and aren't needed any more (the key list in $W/vrt can fetch them again)."
  echo "   When you're ready, free the space with:"
  for z in "${ZONES[@]}"; do if [ -d "$W/z16src/$z" ]; then echo "      rm -r $W/z16src/$z      # $(du -sh "$W/z16src/$z" | cut -f1)"; fi; done
  if [ ${#left[@]} -gt 0 ]; then
    echo "   Zone(s) still to do: ${left[*]}. Next: bash $ALX_REPO/maps/naip/naip-state.sh $st fetch ${left[0]}"
  else
    mv "$WTMP" "$WARP"
    echo "== $NAME is one picture: $WARP ($(du -h "$WARP" | cut -f1))"
    echo "   Next, after the rm above: bash $ALX_REPO/maps/naip/naip-state.sh $st tiles   (needs about 3x the picture's size free while it runs)"
  fi
  ;;
tiles)
  # gdal2tiles -> folder of tiles -> .mbtiles -> .pmtiles, the same commands as tile-xyz.sh, in three resumable parts.
  # Between parts it stops if the next one won't fit, and says what can be deleted first.
  if [ -s "$OUTF" ]; then echo "== already done: $OUTF ($(du -h "$OUTF" | cut -f1))"; exit 0; fi
  XYZ=$IMG/tiles/$st-z16-xyz; MBT=$IMG/tiles/$st-z16.mbtiles; PMT=$IMG/out/$st-z16.pmtiles
  mkdir -p "$IMG/tmp" "$IMG/tiles" "$IMG/out"
  export TMPDIR=$IMG/tmp
  gb() { du -s -BG "$1" 2>/dev/null | cut -f1 | tr -dc 0-9; }
  roomfor() {   # roomfor <GB needed> <what> <rm suggestion...>
    local need=$1 what=$2; shift 2
    [ "$(free_gb)" -ge "$need" ] && return 0
    echo "STOP: $what needs about $need GB free, the workbench has $(free_gb) GB. These are done with and can go:"
    for r in "$@"; do echo "      rm -r $r      # $(du -sh "$r" | cut -f1)"; done
    echo "   then run: bash $ALX_REPO/maps/naip/naip-state.sh $st tiles   (it carries on from here)"; exit 1
  }
  if [ ! -e "$XYZ/.complete" ]; then
    [ -s "$WARP" ] || { echo "STOP: the statewide picture isn't finished - run: bash $ALX_REPO/maps/naip/naip-state.sh $st plan"; exit 1; }
    left=$(find "$W/z16src" -name '*.tif' -print -quit 2>/dev/null || true)
    roomfor $(( $(gb "$WARP") * 6 / 5 + 10 - $(gb "$XYZ" || echo 0) )) "Tiling" ${left:+"$W/z16src"}
    echo "== 1/3 tiling $NAME, zoom 6 to 16 - started $(date +%H:%M)"
    PYTHONWARNINGS=ignore::FutureWarning gdal2tiles --xyz -z 6-16 -a 0,0,0 --exclude -r average -w none --resume \
      --tiledriver=WEBP --webp-quality=82 --processes=14 "$WARP" "$XYZ"
    touch "$XYZ/.complete"
  fi
  if [ ! -s "$PMT" ] && [ ! -e "$MBT.complete" ]; then
    rm -f "$MBT"      # a packing that didn't finish: start it again
    roomfor $(( $(gb "$XYZ") + 10 )) "Packing the tiles" "$WARP"
    echo "== 2/3 packing $(date +%H:%M)"
    python3 "$ALX_REPO/maps/naip/xyz2mbtiles.py" "$XYZ" "$MBT" "$st-z16" webp
    touch "$MBT.complete"
  fi
  if [ ! -s "$PMT" ]; then
    roomfor $(( $(gb "$MBT") * 2 + 10 )) "Converting to .pmtiles" "$XYZ" "$WARP"
    echo "== 3/3 converting $(date +%H:%M)"
    rm -f "$IMG/out/$st-z16.part.pmtiles"
    pmtiles convert "$MBT" "$IMG/out/$st-z16.part.pmtiles"
    mv "$IMG/out/$st-z16.part.pmtiles" "$PMT"
  fi
  mkdir -p "$(dirname "$OUTF")"
  mv "$PMT" "$OUTF"
  L=$ALX_WORKBENCH/work/additions/new-files.txt
  mkdir -p "$(dirname "$L")"; touch "$L"
  { cat "$L"; echo "maps/naip/$st-z16.pmtiles"; } | sed '/^$/d' | sort -u > "$L.tmp"; mv "$L.tmp" "$L"
  pmtiles show "$OUTF" | head -20 || true
  echo "== $OUTF: $(du -h "$OUTF" | cut -f1), listed for additions-push.sh ($(date +%H:%M))"
  echo "   Check it for holes where NAIP has no photos that year (fills them from an older year if it can):"
  echo "      python3 $ALX_REPO/maps/naip/naip-gaps.py $st"
  echo "   Once it's on the Pi and looks right on the map, what's left of the work can go:"
  for r in "$XYZ" "$MBT" "$MBT.complete" "$WARP"; do if [ -e "$r" ]; then echo "      rm -r $r"; fi; done
  ;;
*) usage ;;
esac
