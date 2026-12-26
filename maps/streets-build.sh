#!/usr/bin/env bash
# Build the Alexandria street map (vector tiles) from the library's own OpenStreetMap files: Washington, and since
# 8 Nov Oregon, Idaho and Montana when they're in maps/ (the newest <state>-*.osm.pbf of each; merged with osmium).
# Runs on the workbench in WSL. Output: /mnt/workbench/staging/maps/layers/streets.pmtiles (OpenMapTiles schema,
# drawn by the map page with the OSM Bright style).
#
# Uses Planetiler (Apache-2.0, github.com/onthegomap/planetiler), which needs Java 21 or newer. The first run
# downloads its helper data (ocean and lake outlines, Natural Earth, about 1.3 GB) into the work folder; later runs
# reuse it, so a rebuild needs no internet as long as /mnt/workbench/work/planetiler is kept.
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"

WORK=$ALX_WORKBENCH/work/planetiler
OUT=$ALX_STAGING/maps/layers
JAR=$WORK/planetiler.jar
PLANETILER_URL=https://github.com/onthegomap/planetiler/releases/latest/download/planetiler.jar

workbench check >/dev/null || { echo "STOP: the workbench drive is not mounted"; exit 1; }
pgrep -f 'ocr-batch\.py' >/dev/null && { echo "STOP: ocr-batch.py is running - run this after the OCR (it updates the manifest)"; exit 1; }
command -v java >/dev/null || { echo "STOP: Java is not installed: sudo apt-get install -y default-jre-headless"; exit 1; }
jv=$(java -version 2>&1 | awk -F'"' '/version/{split($2,a,".");print a[1]}')
[ "${jv:-0}" -ge 21 ] || { echo "STOP: Java $jv found; Planetiler needs 21 or newer"; exit 1; }
PBFS=()
for st in washington oregon idaho montana; do
    # the -latest file if there is one (the four must be from the same day to merge), else the newest dated one
    f=$(ls $ALX_STAGING/maps/$st-latest.osm.pbf 2>/dev/null || ls $ALX_STAGING/maps/$st-*.osm.pbf 2>/dev/null | sort | tail -1 || true)
    if [ -n "$f" ]; then PBFS+=("$f"); else echo "  (no maps/$st-*.osm.pbf: $st left out)"; fi
done
[ ${#PBFS[@]} -gt 0 ] || { echo "STOP: no OpenStreetMap files in staging/maps"; exit 1; }
mkdir -p "$WORK/sources" "$WORK/tmp" "$OUT"
BOUNDS=()
if [ ${#PBFS[@]} = 1 ]; then
    PBF=${PBFS[0]}
else
    BOUNDS=(--bounds=-125.2,41.8,-103.9,49.2)      # the four states (a merged file's header may not say)
    command -v osmium >/dev/null || { echo "STOP: osmium is not installed: sudo apt-get install -y osmium-tool"; exit 1; }
    PBF=$WORK/northwest.osm.pbf
    echo "== merging ${#PBFS[@]} states: $(printf '%s ' "${PBFS[@]##*/}")"
    old=$(find "${PBFS[@]}" -mmin +2880 | head -1)
    [ -z "$old" ] || echo "  note: $(basename "$old") is more than two days older than the others; if Planetiler stops with
        'Nodes must be sorted', fetch fresh copies of all four (additions-fetch.py --only nw-osm) and run this again"
    osmium merge --overwrite -o "$PBF" "${PBFS[@]}"
fi

if [ ! -s "$JAR" ]; then
    echo "== downloading Planetiler"
    curl -fL --retry 3 -o "$JAR.part" "$PLANETILER_URL" && mv "$JAR.part" "$JAR"
fi

echo "== building streets from $(basename "$PBF") ($(du -h "$PBF" | cut -f1))"
rm -f "$WORK/streets.pmtiles"
# memory: WSL has about 13 GB; four states need more than Washington alone, so the node positions go to a
# memory-mapped file on the workbench instead of the Java heap
# progress: the phase lines are shown here; the full log is in $WORK/build.log
set +o pipefail
java -Xmx7g -jar "$JAR" \
    --osm-path="$PBF" "${BOUNDS[@]}" --nodemap-type=sparsearray --nodemap-storage=mmap \
    --output="$WORK/streets.pmtiles" \
    --download --download-dir="$WORK/sources" --tmpdir="$WORK/tmp" \
    --maxzoom=14 --force \
    2>&1 | tee "$WORK/build.log" | grep -E --line-buffered '(INF|WAR|ERR).*\[(download|osm_pass1|osm_pass2|ocean|lake|natural_earth|sort|archive)[^]]*\]|Exception|ERR|Finished in' 
rc=${PIPESTATUS[0]}
set -o pipefail
[ "$rc" = 0 ] || { echo "STOP: Planetiler failed (exit $rc); last lines of $WORK/build.log:"; tail -25 "$WORK/build.log"; exit 1; }

python3 - "$WORK/streets.pmtiles" <<'PY'
import os, sys
p = sys.argv[1]
h = open(p, "rb").read(127)
if h[:7] != b"PMTiles" or h[7] != 3:
    sys.exit("STOP: %s is not a PMTiles v3 file - see build.log" % p)
print("  streets.pmtiles: %.0f MB, zoom %d-%d, ok" % (os.path.getsize(p) / 1e6, h[100], h[101]))
PY
cp "$WORK/streets.pmtiles" "$OUT/streets.pmtiles"
rm -rf "$WORK/tmp"
echo "== done: $OUT/streets.pmtiles"

# manifest: on a rebuild, bring the layer's line up to date (backup first); then list it for additions-push.sh,
# which copies it to the Pi and checks it there
python3 - "$ALX_STAGING/MANIFEST.sha256" maps/layers/streets.pmtiles <<'PY'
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
{ cat "$LIST"; echo maps/layers/streets.pmtiles; } | sed '/^$/d' | sort -u > "$LIST.tmp"
mv "$LIST.tmp" "$LIST"
echo "== listed for additions-push.sh: bash $ALX_REPO/acquire/additions/additions-push.sh \$(piip)"
