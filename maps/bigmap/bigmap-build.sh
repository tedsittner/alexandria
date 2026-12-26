#!/usr/bin/env bash
# Big maps for the map page (Dec 2026): North America at full street detail, the rest of the world at town and
# main-road level, and the search index for the map's search box.
#
#   bash maps/bigmap/bigmap-build.sh na       North America street map -> maps/layers/streets.pmtiles (replaces the
#                                             four-state one; same OpenMapTiles schema and style). Several hours.
#   bash maps/bigmap/bigmap-build.sh world    every other continent, cut down to places, main roads, rail, borders,
#                                             water, parks, airports and peaks -> maps/layers/world.pmtiles (zoom 0-11)
#   bash maps/bigmap/bigmap-build.sh search   the map search index -> maps/search/places.sqlite (needs na and world
#                                             done first; about 60 GB of scratch on WSL's disk; a few hours)
#
# Downloads (Geofabrik, checked against their .md5 files; world parts use Geofabrik's monthly dated files) and work files live in <workbench>/work/bigmap and are
# reused; an interrupted download picks up where it stopped. Planetiler and its helper data come from
# work/planetiler (streets-build.sh). Outputs are listed for additions-push.sh; then bash apps/map/map-install.sh.
# Planetiler's scratch files (tens of GB of heavy random writes) go on WSL's own disk, ~/alx-scratch on the internal
# SSD, not on the USB workbench drive: on 10 Dec that load made the drive drop off USB. The finished map is copied
# to staging at a gentle rate. Set ALX_SCRATCH to use another Linux folder.
# Run inside tmux. Deletes nothing outside work/bigmap and the scratch folder; prints the rm commands for the big
# downloads at the end.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
d="$HERE"; while [ "$d" != "/" ] && [ ! -f "$d/catalog/sitecfg.py" ]; do d="$(dirname "$d")"; done
if [ -f "$d/catalog/sitecfg.py" ]; then _alx=$(python3 "$d/catalog/sitecfg.py" --sh) && eval "$_alx"; fi
REPO=$d
WB=${ALX_WORKBENCH:-/mnt/workbench}
ST=${ALX_STAGING:-$WB/staging}
DL="${ALX_DELIVERY:-/mnt/c/Alexandria}/Downloads"
W=$WB/work/bigmap
PT=$WB/work/planetiler
JAR=$PT/planetiler.jar
OUTDIR=$ST/maps/layers
LIST=$WB/work/additions/new-files.txt
GEOFABRIK=https://download.geofabrik.de
WORLD_PARTS="africa antarctica asia australia-oceania central-america europe south-america"
WHAT=${1:-}
case "$WHAT" in na|world|search) ;; *) sed -n '2,16p' "$0"; exit 2 ;; esac

[ -f "$WB/.alexandria-workbench" ] || { echo "STOP: the workbench isn't mounted (workbench mount)"; exit 1; }
for t in osmium curl python3 java md5sum rsync; do
    command -v $t >/dev/null || { echo "STOP: $t is not installed"; exit 1; }
done
[ -s "$JAR" ] || { echo "STOP: $JAR is missing; run maps/streets-build.sh once first (it fetches Planetiler and its helper data)"; exit 1; }
[ -d "$PT/sources" ] || { echo "STOP: $PT/sources is missing; run maps/streets-build.sh once first"; exit 1; }
running=$(pgrep -f 'ocr-batch\.py' || true)
[ -z "$running" ] || { echo "STOP: ocr-batch.py is running (it rewrites the manifest); try again when it's done"; exit 1; }
mkdir -p "$W" "$OUTDIR"

SCR=${ALX_SCRATCH:-$HOME/alx-scratch}
case "$SCR" in /mnt/workbench*|"$WB"*|/mnt/[a-z]|/mnt/[a-z]/*) echo "STOP: ALX_SCRATCH must be on WSL's own disk, not $SCR"; exit 1 ;; esac
mkdir -p "$SCR"
free_gb() { df --output=avail -B1G "$1" | tail -1 | tr -d ' '; }
need_gb() { local f; f=$(free_gb "$1"); [ "$f" -ge "$2" ] || { echo "STOP: $1 has $f GB free; this step needs about $2 GB"; exit 1; }; }

# Java heap: half of what WSL has, at most WSL minus 5 GB; Planetiler keeps node positions and features in
# memory-mapped files on the workbench, so the rest of WSL's memory works as their cache
MEM_GB=$(awk '/MemTotal/{printf "%d", $2/1048576}' /proc/meminfo)
HEAP=$(( MEM_GB / 2 )); [ $HEAP -le $(( MEM_GB - 5 )) ] || HEAP=$(( MEM_GB - 5 )); [ $HEAP -ge 4 ] || HEAP=4

# fetch NAME [dated]: Geofabrik's NAME extract into work/bigmap as <NAME>-latest.osm.pbf, resumable, checked against
# its .md5; or taken from Downloads if it was saved there by hand.
# With "dated", it fetches Geofabrik's first-of-the-month file (e.g. europe-261201.osm.pbf, kept for months) instead
# of -latest. -latest is replaced every day, so a download that takes more than a day (Europe, 33 GB at a few hundred
# kB/s) can never resume or match its checksum; the monthly file stays the same until it's done.
fetch() {
    local name=$1 f=$W/$1-latest.osm.pbf src=$1-latest
    if [ -s "$f" ] && [ -s "$f.md5" ]; then return 0; fi
    if [ "${2:-}" = dated ]; then
        local m
        local have=""                              # a dated partial from an earlier run goes on with that month
        have=$(ls "$W/$1"-[0-9][0-9][0-9][0-9]01.osm.pbf.part 2>/dev/null | head -1 | sed 's/.*-\([0-9]*\)\.osm\.pbf\.part$/\1/' || true)
        for m in $have "$(date -u +%y%m01)" "$(date -u -d "$(date -u +%Y-%m-01) -1 day" +%y%m01)"; do
            if curl -fsSL --retry 3 -A "Alexandria offline library (household use)" -o "$W/$1-$m.osm.pbf.md5.new" \
                    "$GEOFABRIK/$1-$m.osm.pbf.md5"; then src=$1-$m; break; fi
        done
        [ "$src" != "$1-latest" ] || { echo "STOP: no monthly $1 file found on Geofabrik"; exit 1; }
    fi
    local part=$W/$src.osm.pbf.part md5=$W/$src.osm.pbf.md5.new url=$GEOFABRIK/$src.osm.pbf
    if [ -s "$DL/$1-latest.osm.pbf" ] && [ ! -s "$part" ]; then
        echo "   $1: copying from Downloads"; cp "$DL/$1-latest.osm.pbf" "$part"; src=$1-latest; url=$GEOFABRIK/$src.osm.pbf
    else
        echo "   $1: downloading $url"
        curl -fL -C - --retry 10 --retry-delay 20 --retry-all-errors --connect-timeout 30 \
            -A "Alexandria offline library (household use)" -o "$part" "$url" \
            || { echo "STOP: the download of $1 stopped; run this again to pick up where it left off"; exit 1; }
    fi
    curl -fsSL --retry 3 -A "Alexandria offline library (household use)" -o "$md5" "$url.md5" \
        || { echo "STOP: couldn't get $url.md5 to check the file"; exit 1; }
    local want got
    want=$(awk '{print $1}' "$md5"); got=$(md5sum < "$part" | awk '{print $1}')
    if [ "$want" != "$got" ]; then
        echo "STOP: $src.osm.pbf doesn't match Geofabrik's checksum."
        [ "$src" = "$1-latest" ] && echo "      (a newer -latest may have come out mid-download)"
        echo "      Remove $part and run this again."
        exit 1
    fi
    mv "$part" "$f"; mv "$md5" "$f.md5"
    [ "$src" = "$1-latest" ] || echo "$src.osm.pbf" > "$f.source"
    echo "   $1: $(du -h "$f" | cut -f1) ($src), checksum ok"
}

# planetiler PBF OUT MAXZOOM [extra args]: the same OpenMapTiles build streets-build.sh does
planetiler() {
    local pbf=$1 out=$2 mz=$3; shift 3
    local tmp=$SCR/tmp-planetiler part=$SCR/$(basename "$out" .pmtiles).part.pmtiles
    rm -rf "$tmp"; mkdir -p "$tmp"
    cp "$JAR" "$SCR/planetiler.jar"                # run from the SSD: Java reads its own classes while it works
    echo "== Planetiler: $(basename "$pbf") ($(du -h "$pbf" | cut -f1)) -> $(basename "$out"), zoom 0-$mz, Java heap ${HEAP} GB of WSL's ${MEM_GB} GB"
    echo "   (phase lines only; the full log is $W/$(basename "$out" .pmtiles).log)"
    set +o pipefail
    java -Xmx${HEAP}g -jar "$SCR/planetiler.jar" \
        --osm-path="$pbf" --nodemap-type=sparsearray --nodemap-storage=mmap --storage=mmap \
        --output="$part" --download-dir="$PT/sources" --tmpdir="$tmp" \
        --maxzoom=$mz --force "$@" \
        2>&1 | tee "$W/$(basename "$out" .pmtiles).log" \
        | grep -E --line-buffered '(INF|WAR|ERR).*\[(osm_pass1|osm_pass2|ocean|lake|natural_earth|sort|archive)[^]]*\]|Exception|ERR|Finished in'
    local rc=${PIPESTATUS[0]}
    set -o pipefail
    rm -rf "$tmp"
    [ "$rc" = 0 ] || { echo "STOP: Planetiler failed (exit $rc); last lines of the log:"; tail -25 "$W/$(basename "$out" .pmtiles).log"; exit 1; }
    python3 - "$part" <<'PY'
import os, sys
p = sys.argv[1]
h = open(p, "rb").read(127)
if h[:7] != b"PMTiles" or h[7] != 3:
    sys.exit("STOP: %s is not a PMTiles v3 file - see the log" % p)
print("   %.1f GB, zoom %d-%d, ok" % (os.path.getsize(p) / 1e9, h[100], h[101]))
PY
    mv "$part" "$out"
}

# put FILE REL: into staging at REL, listed for additions-push.sh; an existing manifest line is brought up to date
put() {
    local src=$1 rel=$2
    mkdir -p "$(dirname "$ST/$rel")"
    echo "   copying into staging at up to 40 MB/s (easy on the USB drive)"
    rsync --bwlimit=40000 "$src" "$ST/$rel.part"
    mv "$ST/$rel.part" "$ST/$rel"
    rm -f "$src"
    mkdir -p "$(dirname "$LIST")"; touch "$LIST"
    { cat "$LIST"; echo "$rel"; } | grep -v '^$' | sort -u > "$LIST.new" && mv "$LIST.new" "$LIST"
    python3 - "$ST" "$rel" "$W" <<'PY'
import hashlib, os, shutil, sys, time
st, rel, w = sys.argv[1:4]
man = os.path.join(st, "MANIFEST.sha256")
if not os.path.exists(man):
    sys.exit(0)
lines = open(man, encoding="utf-8", errors="surrogateescape").read().split("\n")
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
open(man + ".new", "w", encoding="utf-8", errors="surrogateescape").write("\n".join(lines))
os.replace(man + ".new", man)
print("   manifest line updated for", rel)
PY
    echo "== $rel: $(du -h "$ST/$rel" | cut -f1), listed for additions-push.sh"
}

case "$WHAT" in
na)
    [ $MEM_GB -ge 20 ] || echo "note: WSL has ${MEM_GB} GB; North America builds with that but slowly. See the note about .wslconfig."
    need_gb "$WB" 60
    need_gb "$SCR" 250
    echo "== North America street map"
    fetch north-america
    planetiler "$W/north-america-latest.osm.pbf" "$SCR/streets-na.pmtiles" 14
    put "$SCR/streets-na.pmtiles" maps/layers/streets.pmtiles
    echo "Done. When world is built too: additions-push.sh, then bash apps/map/map-install.sh."
    echo "The download stays in work/bigmap for the search index; after that, it can go:"
    echo "   rm -v $W/north-america-latest.osm.pbf $W/north-america-latest.osm.pbf.md5"
    ;;
world)
    need_gb "$WB" 100
    need_gb "$SCR" 100
    echo "== World overview: every continent but North America, places and main roads only"
    for p in $WORLD_PARTS; do fetch $p dated; done
    # what the map draws at zoom 11 and below, plus what the search box looks for
    FILTER=(
        n/place=continent,country,state,province,region,city,town,village,island,ocean,sea
        wr/place=island
        w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link,tertiary,tertiary_link
        w/railway=rail w/route=ferry
        r/admin_level=2,3,4 r/boundary=disputed
        nwr/natural=water,glacier nwr/landuse=reservoir w/waterway=river,canal,riverbank
        nwr/aeroway=aerodrome nwr/boundary=national_park,protected_area n/natural=peak,volcano
    )
    PARTS=()
    for p in $WORLD_PARTS; do
        f=$W/$p-overview.osm.pbf
        if [ ! -s "$f" ] || [ "$f" -ot "$W/$p-latest.osm.pbf" ]; then
            echo "   $p: keeping places and main roads"
            osmium tags-filter --overwrite -o "$f.part.osm.pbf" "$W/$p-latest.osm.pbf" "${FILTER[@]}"
            mv "$f.part.osm.pbf" "$f"
        fi
        echo "   $p: $(du -h "$W/$p-latest.osm.pbf" | cut -f1) -> $(du -h "$f" | cut -f1)"
        PARTS+=("$f")
    done
    echo "   joining the continents"
    # the continents overlap at their borders, and their downloads are from different days, so a border point or road
    # can come in two versions; merge keeps both and Planetiler stops ("Nodes must be sorted ascending by ID").
    # time-filter keeps only the newest version of each.
    osmium merge --with-history --overwrite -o "$W/world-merged.osm.pbf" "${PARTS[@]}"
    osmium time-filter --overwrite -o "$W/world-overview.osm.pbf.part.osm.pbf" "$W/world-merged.osm.pbf"
    rm -f "$W/world-merged.osm.pbf"
    osmium fileinfo -e "$W/world-overview.osm.pbf.part.osm.pbf" | grep -q 'Multiple versions of same object: no' \
        || { echo "STOP: the joined world file still has repeated objects; see osmium fileinfo -e"; exit 1; }
    mv "$W/world-overview.osm.pbf.part.osm.pbf" "$W/world-overview.osm.pbf"
    planetiler "$W/world-overview.osm.pbf" "$SCR/world.pmtiles" 11 --bounds=world
    put "$SCR/world.pmtiles" maps/layers/world.pmtiles
    echo "Done. The continent downloads stay in work/bigmap for the search index; after that, they can go:"
    echo "   cd $W && rm -v $(for p in $WORLD_PARTS; do printf '%s-latest.osm.pbf %s-latest.osm.pbf.md5 ' $p $p; done)"
    ;;
search)
    [ -s "$W/north-america-latest.osm.pbf" ] || { echo "STOP: run 'na' first (search reads work/bigmap/north-america-latest.osm.pbf)"; exit 1; }
    [ -s "$W/world-overview.osm.pbf" ] || { echo "STOP: run 'world' first (search reads work/bigmap/world-overview.osm.pbf)"; exit 1; }
    python3 -c 'import sqlite3; sqlite3.connect(":memory:").execute("create virtual table t using fts5(x)")' 2>/dev/null \
        || { echo "STOP: this Python's SQLite has no FTS5"; exit 1; }
    need_gb "$WB" 10
    need_gb "$SCR" 60
    SW=$SCR/search                                    # all of it on the internal SSD: heavy random reads and writes
    rm -rf "$SW"; mkdir -p "$SW"
    PY="python3 $HERE/search_build.py"
    # the tags the index reads; everything else is left out of the export to keep it small
    cat > "$SW/export.json" <<'JSON'
{ "attributes": { "type": false, "id": false }, "area_tags": true,
  "linear_tags": ["highway", "waterway", "railway", "natural=ridge,valley,cliff,arch,coastline"],
  "include_tags": ["name", "name:en", "alt_name", "official_name", "short_name", "old_name", "ref", "place", "population",
    "boundary", "admin_level", "ISO3166-1", "ISO3166-1:alpha2", "ISO3166-2", "highway", "footway", "cycleway",
    "mountain_pass", "waterway", "natural", "water", "ele", "amenity", "tourism", "shop", "leisure", "aeroway", "iata",
    "railway", "historic", "man_made", "landuse"] }
JSON
    # what can be searched for (search_build.py sorts out the details)
    WANT=(
        nwr/place r/admin_level=2,4
        w/highway n/mountain_pass=yes
        nwr/waterway=river,canal,stream,drain,ditch,dam,waterfall,rapids
        nwr/natural=peak,volcano,saddle,ridge,water,bay,strait,cape,glacier,spring,hot_spring,beach,arch,valley,cave_entrance,wetland,cliff,hill,plateau,peninsula,isthmus,rock,wood
        nwr/amenity=hospital,clinic,doctors,pharmacy,school,college,university,fire_station,police,townhall,library,community_centre,post_office,fuel,place_of_worship,grave_yard,ranger_station,shelter,marketplace,ferry_terminal,bus_station,veterinary,courthouse,prison,drinking_water
        nwr/tourism=camp_site,museum,viewpoint,alpine_hut,wilderness_hut,attraction,hotel,motel,picnic_site,zoo,caravan_site
        nwr/shop=supermarket,hardware,doityourself,convenience,farm,outdoor,general
        nwr/leisure=park,nature_reserve,golf_course,marina,stadium,slipway
        nwr/boundary=national_park,protected_area nwr/aeroway=aerodrome,heliport nwr/railway=station,halt
        nwr/historic=fort,ruins,monument,battlefield,castle nwr/man_made=lighthouse,pier nwr/landuse=reservoir,cemetery
    )
    # export IN.pbf: GeoJSON lines on stdout; node positions in a file on the SSD, not in memory
    export() { osmium export -c "$SW/export.json" -f geojsonseq -x print_record_separator=false \
                   -i sparse_file_array,"$SW/nodes.idx" -o - "$1"; rm -f "$SW/nodes.idx"; }
    for part in na world; do
        if [ $part = na ]; then src=$W/north-america-latest.osm.pbf; else src=$W/world-overview.osm.pbf; fi
        echo "== Search index: $part ($(du -h "$src" | cut -f1)), keeping named things"
        osmium tags-filter --overwrite -o "$SW/$part-named.osm.pbf" "$src" nwr/name nwr/name:en
        osmium tags-filter --overwrite -o "$SW/$part.osm.pbf" "$SW/$part-named.osm.pbf" "${WANT[@]}"
        rm -f "$SW/$part-named.osm.pbf"
        osmium tags-filter --overwrite -o "$SW/$part-regions.osm.pbf" "$SW/$part.osm.pbf" r/admin_level=2,4
        osmium tags-filter --overwrite -o "$SW/$part-places.osm.pbf" "$SW/$part.osm.pbf" nwr/place
        echo "   $part: $(du -h "$SW/$part.osm.pbf" | cut -f1) of named things"
    done
    echo "== countries, states and provinces"
    export "$SW/na-regions.osm.pbf" | $PY regions --work "$SW"
    export "$SW/world-regions.osm.pbf" | $PY regions --work "$SW" --append
    echo "== places"
    for part in na world; do export "$SW/$part-places.osm.pbf" | $PY places --work "$SW"; done
    echo "== streets, trails, water, peaks, parks, airports and buildings: North America (the long part)"
    export "$SW/na.osm.pbf" | $PY features --work "$SW"
    echo "== the rest of the world: main roads, peaks, water, parks, airports"
    export "$SW/world.osm.pbf" | $PY features --work "$SW" --world
    rm -f "$SW"/*.osm.pbf
    srcs=$(cat "$W"/*-latest.osm.pbf.source 2>/dev/null | tr '\n' ' ' || true)
    echo "== putting the index together"
    SQLITE_TMPDIR=$SW $PY finish --work "$SW" --out "$SCR/places.sqlite" --sources "north-america-latest ($(date -r "$W/north-america-latest.osm.pbf" +%Y-%m-%d)) $srcs"
    rm -rf "$SW"
    put "$SCR/places.sqlite" maps/search/places.sqlite
    echo "Done. Next:"
    echo "   1. bash acquire/additions/additions-push.sh \$(piip)     (streets, world and the search index to the Pi)"
    echo "   2. scp pi/mapsearch/mapsearch.py pi/mapsearch/mapsearch-setup.sh to the Pi, then: pissh \"bash ~/mapsearch-setup.sh\""
    echo "   3. bash apps/map/map-install.sh"
    echo "The downloads in work/bigmap can go now if you want the room back (about 80 GB):"
    echo "   cd $W && rm -v *-latest.osm.pbf *-latest.osm.pbf.md5 *-overview.osm.pbf"
    ;;
esac
