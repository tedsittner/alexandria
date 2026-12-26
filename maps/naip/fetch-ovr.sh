#!/usr/bin/env bash
# ALX_WORKBENCH comes from the caller (export it, or eval "$(python3 catalog/sitecfg.py --sh)" first).
# Fetch one NAIP quarter-quad at its 2x overview (1.2 m) to the workbench.
# Skips files already fetched; writes to .part and renames, so a crash never leaves a half-file.
export GDAL_CACHEMAX=256 VSI_CACHE=FALSE   # small per process: eight of these run at once
src="$1"; name=$(basename "$src")
out="${ALX_WORKBENCH:-/mnt/workbench}/imagery/local/z16src/$name"
[ -s "$out" ] && exit 0
if gdal_translate -q -of GTiff -outsize 50% 50% -r average \
     -co TILED=YES -co COMPRESS=JPEG -co PHOTOMETRIC=YCBCR -co JPEG_QUALITY=90 \
     "$src" "$out.part" 2>/dev/null; then
  mv "$out.part" "$out"
else
  rm -f "$out.part"; echo "$src" >> ${ALX_WORKBENCH:-/mnt/workbench}/imagery/local/fetch-fail.log
fi
