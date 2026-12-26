#!/usr/bin/env bash
# usage: tile-xyz.sh <input.tif> <zooms, e.g. 6-16> <name>
set -euo pipefail
# Site settings: site.local.env, read by catalog/sitecfg.py in this repo (see site.example.env).
ALX_REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
while [ "$ALX_REPO" != / ] && [ ! -f "$ALX_REPO/catalog/sitecfg.py" ]; do ALX_REPO=$(dirname "$ALX_REPO"); done
if [ -f "$ALX_REPO/catalog/sitecfg.py" ]; then
  _alx=$(python3 "$ALX_REPO/catalog/sitecfg.py" --sh) || { echo "STOP: the site settings could not be read"; exit 1; }; eval "$_alx"
fi
: "${ALX_WORKBENCH:=/mnt/workbench}"; : "${ALX_STAGING:=$ALX_WORKBENCH/staging}"
export TMPDIR=$ALX_WORKBENCH/imagery/tmp
cd $ALX_WORKBENCH/imagery
in="$1"; zr="$2"; name="$3"; dir="tiles/$name-xyz"
echo "=== $name tiling started $(date +%H:%M)"
PYTHONWARNINGS=ignore::FutureWarning gdal2tiles --xyz -z "$zr" -a 0,0,0 --exclude -r average -w none \
  --tiledriver=WEBP --webp-quality=82 --processes=14 "$in" "$dir"
echo "=== $name packing started $(date +%H:%M)"
python3 "$ALX_REPO/maps/naip/xyz2mbtiles.py" "$dir" "tiles/$name.mbtiles" "$name" webp
pmtiles convert "tiles/$name.mbtiles" "out/$name.pmtiles"
pmtiles show "out/$name.pmtiles"
echo "=== $name done $(date +%H:%M)"
