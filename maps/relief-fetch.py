#!/usr/bin/env python3
"""Download the USGS 3DEP 1 arc-second elevation tiles (about 30 m) that cover Washington, Oregon, Idaho and Montana,
for relief-build.sh. One tile is one degree square, about 50 MB; about 150 tiles, about 7 GB, once.

  python3 relief-fetch.py --plan    # list the tiles and what's already here
  python3 relief-fetch.py           # download what's missing; resumes; safe to rerun

Files go to /mnt/workbench/work/relief/src (workbench only: the map layers built from them go to the Pi, the tiles
don't). Tiles already downloaded for the well-log page (work/wells) are copied, not fetched again. robots.txt is
checked first (RFC 9309), requests are spaced 3 seconds apart, and each file is checked against its Content-Length
and for a TIFF header. Tiles that USGS doesn't publish (open ocean) are noted and skipped.
"""
import argparse, math, os, shutil, sys, time, urllib.error, urllib.request, urllib.robotparser


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env), or None outside the repo."""
    d = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(d, "catalog", "sitecfg.py")):
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)
    sys.path.insert(0, os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()
WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", os.path.join(WORKBENCH, "staging"))

SRC = os.path.join(WORKBENCH, "work/relief/src")
WELLS = os.path.join(WORKBENCH, "work/wells")
URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/{0}/USGS_1_{0}.tif"
UA = "Alexandria-offline-library/1.0 (household reference archive)"
STATES = {                       # lat min, lat max, lon min, lon max (a little wider than each state)
    "Washington": (45.5, 49.0, -124.9, -116.9),
    "Oregon": (42.0, 46.3, -124.7, -116.4),
    "Idaho": (42.0, 49.0, -117.3, -111.0),
    "Montana": (44.3, 49.0, -116.1, -104.04),
}
last = [0.0]


def tiles():
    out = set()
    for s, (la0, la1, lo0, lo1) in STATES.items():
        for n in range(math.floor(la0) + 1, math.ceil(la1) + 1):          # nYY covers YY-1 .. YY
            for w in range(math.ceil(-lo1), math.floor(-lo0) + 2):         # wXXX covers -XXX .. -XXX+1
                out.add("n%02dw%03d" % (n, w))
    return sorted(out)


def get(url, method="GET", headers=None):
    d = 3.0 - (time.time() - last[0])
    if d > 0:
        time.sleep(d)
    last[0] = time.time()
    req = urllib.request.Request(url, method=method, headers=dict({"User-Agent": UA}, **(headers or {})))
    return urllib.request.urlopen(req, timeout=120)


def robots_ok():
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(get("https://prd-tnm.s3.amazonaws.com/robots.txt").read().decode("utf-8", "replace").splitlines())
    except urllib.error.HTTPError as e:
        rp.parse(["User-agent: *", "Disallow: /"] if e.code >= 500 else [])   # RFC 9309: 4xx = no rules
    except Exception:
        rp.parse(["User-agent: *", "Disallow: /"])
    return rp.can_fetch(UA, URL.format("n48w121"))


def fetch(t):
    dst = os.path.join(SRC, "USGS_1_%s.tif" % t)
    part = dst + ".part"
    for attempt in range(5):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        try:
            r = get(URL.format(t), headers={"Range": "bytes=%d-" % have} if have else {})
            total = int(r.headers.get("Content-Range", "/0").rsplit("/", 1)[-1]) if r.status == 206 else int(r.headers.get("Content-Length") or 0)
            with open(part, "ab" if r.status == 206 else "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            got = os.path.getsize(part)
            if total and got != total:
                raise IOError("got %d of %d bytes" % (got, total))
            with open(part, "rb") as f:
                if f.read(4) not in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
                    os.replace(part, dst + ".not-a-tiff")
                    return "not a TIFF (kept as .not-a-tiff)"
            os.replace(part, dst)
            return None
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return "none published"
            if e.code == 416 and os.path.exists(part):
                os.replace(part, dst)
                return None
            err = "HTTP %d" % e.code
        except Exception as e:
            err = str(e)
        print("   %s: %s (try %d of 5)" % (t, err, attempt + 1), flush=True)
        time.sleep(20)
    return "didn't finish - run again to resume"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(WORKBENCH, ".alexandria-workbench")):
        sys.exit("STOP: the workbench drive isn't mounted")
    os.makedirs(SRC, exist_ok=True)
    want = tiles()
    have = [t for t in want if os.path.exists(os.path.join(SRC, "USGS_1_%s.tif" % t))]
    none = set(open(os.path.join(SRC, "none-published.txt")).read().split()) if os.path.exists(os.path.join(SRC, "none-published.txt")) else set()
    todo = [t for t in want if t not in have and t not in none]
    print("%d tiles cover the four states: %d here, %d published nowhere (ocean), %d to get" % (len(want), len(have), len(none), len(todo)))
    if a.plan:
        print("about %.1f GB to download" % (len(todo) * 0.05))
        return
    if todo and not robots_ok():
        sys.exit("STOP: robots.txt on prd-tnm.s3.amazonaws.com asks scripts not to fetch these tiles")
    problems = []
    for i, t in enumerate(todo, 1):
        w = os.path.join(WELLS, "USGS_1_%s.tif" % t)
        if os.path.exists(w):
            shutil.copy2(w, os.path.join(SRC, "USGS_1_%s.tif" % t))
            print("  %3d/%d %s copied from work/wells" % (i, len(todo), t), flush=True)
            continue
        err = fetch(t)
        if err == "none published":
            none.add(t)
            open(os.path.join(SRC, "none-published.txt"), "w").write("\n".join(sorted(none)) + "\n")
        elif err:
            problems.append((t, err))
        print("  %3d/%d %s %s" % (i, len(todo), t, err or "ok"), flush=True)
    n = len([t for t in want if os.path.exists(os.path.join(SRC, "USGS_1_%s.tif" % t))])
    print("Done: %d tiles here, %d not published (ocean)%s" % (n, len(none), "" if not problems else
          "; %d didn't finish: %s - run again" % (len(problems), ", ".join(t for t, _ in problems))))
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
