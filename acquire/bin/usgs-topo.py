#!/usr/bin/env python3
"""Alexandria -- USGS topographic map collector.

TopoView is a map you click quad by quad. The National Map's API answers the
same question in one request and hands back download URLs, so a county's
worth of 7.5-minute quads is one command rather than an afternoon.

  usgs-topo.py --area king --out DIR --dry-run          see what it would get
  usgs-topo.py --area king,skagit --out DIR          fetch them
  usgs-topo.py --bbox -122.5,47.7,-121.0,48.4 --out DIR  any box you like
  usgs-topo.py --area washington --out DIR              the whole state

Always --dry-run first: a 7.5-minute GeoPDF is 30-45 MB and a state is a
few hundred of them.

The server's own bbox filter is generous -- it returns quads well outside
the box asked for -- so results are filtered again here against the
boundingBox each item reports. That is the difference between a county and
a third of the state.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://tnmaccess.nationalmap.gov/api/v1/products"
UA = "alexandria-acquire/1.0 (offline library)"
TIMEOUT = 120
PAGE = 1000

# west, south, east, north
AREAS = {
    "king":       (-122.45, 47.07, -121.07, 47.78),
    "skagit":     (-122.55, 48.995, -120.65, 48.30),
    "puget":      (-123.20, 46.95, -121.50, 48.80),
    "washington": (-124.85, 45.54, -116.91, 49.01),
}

DATASETS = {
    "current": "US Topo",                     # modern 7.5-minute GeoPDF
    "historical": "Historical Topographic Maps",   # scanned older quads
}


def fetch_page(dataset, bbox, offset):
    params = {
        "datasets": dataset,
        "bbox": ",".join(str(x) for x in bbox),
        "max": str(PAGE),
        "offset": str(offset),
        "outputFormat": "JSON",
    }
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


QUAD_DATE = re.compile(r"_(\d{8})_")


def quad_key(item):
    """Identify the quadrangle, ignoring which edition it is.

    USGS keeps every edition of a map: Seattle WA exists as 2011, 2014,
    2017, 2020 and 2023 files, each a full-size GeoPDF. A whole-state pull
    is therefore about five times larger than the map count suggests.
    The file name carries the edition date, so strip it.
    """
    url = item.get("downloadURL") or ""
    name = os.path.basename(urllib.parse.urlparse(url).path)
    return QUAD_DATE.split(name)[0] or name


def edition_date(item):
    url = item.get("downloadURL") or ""
    m = QUAD_DATE.search(os.path.basename(urllib.parse.urlparse(url).path))
    if m:
        return m.group(1)
    return (item.get("publicationDate") or "").replace("-", "")


def latest_only(items):
    """One file per quadrangle: the most recent edition."""
    best = {}
    for item in items:
        k = quad_key(item)
        if k not in best or edition_date(item) > edition_date(best[k]):
            best[k] = item
    return list(best.values())


def in_state(item, code):
    """True if this product is filed under a state in the USGS archive.

    For a whole state this beats a bounding box: Washington's box also
    contains slices of Oregon, Idaho and British Columbia, and the archive
    already sorts products by state in the path
    (.../USTopo/PDF/WA/WA_Index_...pdf).
    """
    url = item.get("downloadURL") or ""
    return f"/{code.upper()}/" in url or f"/{code.upper()}_" in url


def intersects(box, want):
    """True if the item's bounding box overlaps the box asked for."""
    if not box:
        return True          # no box reported: keep it rather than guess
    w, s, e, n = want
    return not (box.get("maxX", 0) < w or box.get("minX", 0) > e
                or box.get("maxY", 0) < s or box.get("minY", 0) > n)


def collect(dataset, bbox):
    items, offset = [], 0
    while True:
        try:
            page = fetch_page(dataset, bbox, offset)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            print(f"API request failed: {exc}", file=sys.stderr)
            return None
        batch = page.get("items") or []
        if not batch:
            break
        items.extend(batch)
        total = page.get("total", 0)
        offset += len(batch)
        print(f"  ...{offset} of {total} considered", file=sys.stderr)
        if offset >= total:
            break
        time.sleep(0.3)

    kept = [i for i in items if intersects(i.get("boundingBox"), bbox)]
    return items, kept


def download(url, dest, expect):
    if os.path.exists(dest):
        have = os.path.getsize(dest)
        if not expect or abs(have - expect) < 1024:
            return "skip"
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r, \
             open(tmp, "wb") as fh:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    except (urllib.error.URLError, OSError) as exc:
        if os.path.exists(tmp):
            os.unlink(tmp)
        return f"fail: {exc}"
    os.replace(tmp, dest)
    return "ok"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--area", help="comma-separated: " + ", ".join(sorted(AREAS)))
    ap.add_argument("--bbox", help="W,S,E,N in decimal degrees")
    ap.add_argument("--out", help="directory to write into")
    ap.add_argument("--dataset", default="current", choices=sorted(DATASETS))
    ap.add_argument("--state", metavar="XX",
                    help="keep only products filed under this state, e.g. WA. "
                         "More exact than a bounding box for a whole state.")
    ap.add_argument("--urls-only", metavar="FILE",
                    help="write an aria2 input file instead of downloading. "
                         "Worth it past a few GB: aria2 fetches in parallel "
                         "and resumes properly.")
    ap.add_argument("--all-editions", action="store_true",
                    help="keep every historical edition of each quad. Off by "
                         "default: USGS holds about five editions of every "
                         "map, so this multiplies the download fivefold.")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.bbox:
        try:
            bbox = tuple(float(x) for x in args.bbox.split(","))
            assert len(bbox) == 4
        except (ValueError, AssertionError):
            ap.error("--bbox must be W,S,E,N in decimal degrees")
        label = "custom"
        boxes = [("custom", bbox)]
    elif args.area:
        names = [a.strip().lower() for a in args.area.split(",")]
        unknown = [a for a in names if a not in AREAS]
        if unknown:
            ap.error(f"unknown area(s): {unknown}. Known: {sorted(AREAS)}")
        # One box per area, queried separately. Merging them into a single
        # bounding box would also take in everything between.
        boxes = [(a, AREAS[a]) for a in names]
        bbox = None
        label = ",".join(names)
    else:
        ap.error("pass --area or --bbox")

    if not args.out and not args.dry_run:
        ap.error("--out is required unless --dry-run")

    dataset = DATASETS[args.dataset]
    seen, kept, raw_total, out_of_state = {}, [], 0, 0
    for area_name, box in boxes:
        print(f"{dataset} over {area_name}  bbox={box}", file=sys.stderr)
        result = collect(dataset, box)
        if result is None:
            return 4
        raw, in_box = result
        raw_total += len(raw)
        for item in in_box:
            if args.state and not in_state(item, args.state):
                out_of_state += 1
                continue
            url = item.get("downloadURL")
            if url and url not in seen:      # areas may overlap
                seen[url] = item
                kept.append(item)

    # Count what the box and the state filter rejected BEFORE deduping, or
    # dropped editions get blamed on the bounding box.
    in_scope = len(kept)
    superseded = 0
    if not args.all_editions:
        kept = latest_only(kept)
        superseded = in_scope - len(kept)

    if not kept:
        print("nothing found in that box.", file=sys.stderr)
        if args.state:
            print(f"(--state {args.state} filtered everything out; check the "
                  f"code)", file=sys.stderr)
        return 3

    size = sum(i.get("sizeInBytes") or 0 for i in kept)
    outside = raw_total - in_scope - out_of_state
    print(f"\n{len(kept)} quadrangles, {size/1e9:.2f} GB")
    if outside:
        print(f"  {outside} returned by the API fell outside the box")
    if out_of_state:
        print(f"  {out_of_state} belong to a neighbouring state")
    if superseded:
        print(f"  {superseded} older editions dropped "
              f"(--all-editions keeps them)")

    if args.urls_only:
        # aria2 input format: the URL, then indented options for it.
        out_dir = os.path.abspath(args.out) if args.out else "."
        with open(args.urls_only, "w", encoding="utf-8") as fh:
            for i in sorted(kept, key=lambda x: x.get("title", "")):
                url = i.get("downloadURL")
                if not url:
                    continue
                name = urllib.parse.unquote(
                    os.path.basename(urllib.parse.urlparse(url).path))
                fh.write(f"{url}\n  out={name}\n  dir={out_dir}\n")
        print(f"\nwrote {len(kept)} URLs -> {args.urls_only}")
        print(f"\nFetch them in parallel with:")
        print(f"  aria2c -i {args.urls_only} -j 4 -x 4 --continue=true \\")
        print(f"         --auto-file-renaming=false --console-log-level=warn")
        return 0

    if args.dry_run:
        print()
        for i in sorted(kept, key=lambda x: x.get("title", ""))[:12]:
            mb = (i.get("sizeInBytes") or 0) / 1e6
            print(f"  {mb:>6.0f} MB  {i.get('title','?')}")
        if len(kept) > 12:
            print(f"  ... and {len(kept)-12} more")
        print(f"\nFetch with:  --area {label} --out DIR")
        return 0

    os.makedirs(args.out, exist_ok=True)
    ok = skip = fail = 0
    for n, item in enumerate(sorted(kept, key=lambda x: x.get("title", "")), 1):
        url = item.get("downloadURL")
        if not url:
            continue
        name = urllib.parse.unquote(os.path.basename(
            urllib.parse.urlparse(url).path))
        dest = os.path.join(args.out, name)
        res = download(url, dest, item.get("sizeInBytes"))
        if res == "ok":
            ok += 1
            print(f"  [{n}/{len(kept)}] {name}")
        elif res == "skip":
            skip += 1
        else:
            fail += 1
            print(f"  [{n}/{len(kept)}] {name}  {res}")

    print(f"\n{ok} fetched, {skip} already present, {fail} failed")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
