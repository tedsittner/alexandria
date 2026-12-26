#!/usr/bin/env python3
"""Download the official United States Reports from the Supreme Court's website: every volume it posts as a PDF
(2 to 501 as scanned volumes, 502 to 587 as bound volumes) and the preliminary prints of the volumes not yet bound
(588 onward, in parts).

  python3 scotus_pdfs.py --plan     # list what's posted and how big it is (one quick request per file), download nothing
  python3 scotus_pdfs.py            # download; resumes, skips files already complete; safe to rerun

Files go to /mnt/workbench/staging/reference/caselaw/us-reports/ as US-Reports-v347.pdf,
US-Reports-v600-part1-preliminary.pdf and so on. robots.txt is checked before anything is fetched, and requests
are spaced 3 seconds apart (the site asks for 1).
"""
import argparse, html, os, re, sys, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser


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
_ALX_WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
_ALX_STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", _ALX_WORKBENCH + "/staging")
_ALX_DELIVERY = _S.DELIVERY if _S else os.environ.get("ALX_DELIVERY", os.path.expanduser("~"))
_ALX_WIN_HOME = _S.WIN_HOME if _S else os.environ.get("ALX_WIN_HOME", os.path.expanduser("~"))

SITE = "https://www.supremecourt.gov"
INDEX = SITE + "/opinions/USReports.aspx"
OUT = _ALX_STAGING + "/reference/caselaw/us-reports"
UA = "Alexandria-offline-library/1.0 (household reference archive)"
DELAY = 3.0
last = [0.0]


def wait():
    d = DELAY - (time.time() - last[0])
    if d > 0:
        time.sleep(d)
    last[0] = time.time()


def get(url, method="GET", headers=None):
    wait()
    req = urllib.request.Request(url, method=method, headers=dict({"User-Agent": UA}, **(headers or {})))
    return urllib.request.urlopen(req, timeout=120)


def name_for(url):
    f = urllib.parse.unquote(url.rsplit("/", 1)[-1])
    m = re.match(r"(\d+)\s*bv\.pdf$", f, re.I)
    if m:
        return "US-Reports-v%s.pdf" % m.group(1)
    m = re.match(r"USREPORTS-(\d+)_PDFA\.pdf$", f, re.I)
    if m:
        return "US-Reports-v%s.pdf" % m.group(1)
    m = re.match(r"(\d+)US(\d+)PP", f, re.I)
    if m:
        return "US-Reports-v%s-part%s-preliminary.pdf" % (m.group(1), m.group(2))
    return None


def links(robots):
    page = get(INDEX).read().decode("utf-8", "replace")
    found, seen = [], set()
    for href in re.findall(r"""href\s*=\s*["']([^"']+?\.pdf)["']""", page, re.I):     # the page uses both quote styles
        url = urllib.parse.urljoin(INDEX, html.unescape(href))
        if not url.startswith(SITE) or url in seen:
            continue
        seen.add(url)
        name = name_for(url)
        if not name:
            continue
        if not robots.can_fetch(UA, url):
            print("  robots.txt asks us not to fetch %s - skipped" % url)
            continue
        found.append((name, url))
    vol = lambda n: int(re.search(r"v(\d+)", n).group(1))
    part = lambda n: int((re.search(r"part(\d+)", n) or re.search(r"(0)", "0")).group(1))
    found.sort(key=lambda x: (vol(x[0]), part(x[0])))
    names = [n for n, _ in found]
    dup = {n for n in names if names.count(n) > 1}
    if dup:                                           # two links for one volume: keep the first, say so
        print("  more than one link for: %s (keeping the first)" % ", ".join(sorted(dup)))
        kept, seen_n = [], set()
        for n, u in found:
            if n not in seen_n:
                kept.append((n, u))
                seen_n.add(n)
        found = kept
    return found


def size_of(url):
    try:
        r = get(url, method="HEAD")
        return int(r.headers.get("Content-Length") or 0)
    except urllib.error.URLError:
        return 0


def fetch(name, url):
    dst = os.path.join(OUT, name)
    part = dst + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"Range": "bytes=%d-" % have} if have else {}
    for attempt in range(5):
        try:
            r = get(url, headers=headers)
            total = r.headers.get("Content-Range", "").rsplit("/", 1)[-1] if r.status == 206 else r.headers.get("Content-Length")
            mode = "ab" if r.status == 206 else "wb"
            with open(part, mode) as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            got = os.path.getsize(part)
            if total and total.isdigit() and got != int(total):
                raise IOError("got %d of %s bytes" % (got, total))
            with open(part, "rb") as f:
                if f.read(5) != b"%PDF-":
                    os.replace(part, dst + ".not-a-pdf")
                    print("  !! %s is not a PDF (kept as %s.not-a-pdf to look at)" % (name, name))
                    return 0
            os.replace(part, dst)
            return got
        except urllib.error.HTTPError as e:
            if e.code == 416:                         # the .part was already complete
                os.replace(part, dst)
                return os.path.getsize(dst)
            print("  %s: HTTP %d (try %d of 5)" % (name, e.code, attempt + 1))
            if e.code == 404:
                return 0
        except (urllib.error.URLError, IOError, TimeoutError) as e:
            print("  %s: %s (try %d of 5)" % (name, e, attempt + 1))
        have = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {"Range": "bytes=%d-" % have} if have else {}
        time.sleep(30)
    print("  !! %s didn't finish - run again to resume" % name)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args()
    robots = urllib.robotparser.RobotFileParser(SITE + "/robots.txt")
    wait()
    robots.read()
    if not robots.can_fetch(UA, INDEX):
        sys.exit("STOP: robots.txt asks us not to read %s" % INDEX)
    found = links(robots)
    if not found:
        sys.exit("STOP: no U.S. Reports PDFs found on %s - the page may have changed" % INDEX)
    vols = sorted({int(re.search(r"v(\d+)", n).group(1)) for n, _ in found})
    print("Posted: %d files, volumes %d to %d" % (len(found), vols[0], vols[-1]))
    gaps = [v for v in range(vols[0], vols[-1] + 1) if v not in vols]
    if gaps:
        print("  no PDF posted for volume%s %s" % ("s" if len(gaps) > 1 else "", ", ".join(map(str, gaps[:40]))))
    os.makedirs(OUT, exist_ok=True)
    if a.plan:
        total = 0
        for i, (name, url) in enumerate(found, 1):
            s = size_of(url)
            total += s
            if i % 50 == 0 or i == len(found):
                print("  %d of %d checked, %.1f GB so far" % (i, len(found), total / 1e9), flush=True)
        print("In all about %.1f GB (%.0f MB a file on average)" % (total / 1e9, total / 1e6 / len(found)))
        return
    t0, got, n_new, n_have = time.time(), 0, 0, 0
    for i, (name, url) in enumerate(found, 1):
        if os.path.exists(os.path.join(OUT, name)):
            n_have += 1
            continue
        b = fetch(name, url)
        if b:
            got += b
            n_new += 1
        if i % 10 == 0:
            print("  %d of %d   %.1f GB this run   %.0f min" % (i, len(found), got / 1e9, (time.time() - t0) / 60), flush=True)
    left = [n for n, _ in found if not os.path.exists(os.path.join(OUT, n))]
    print("Done: %d downloaded this run (%.1f GB), %d already here, %d still missing%s" % (
        n_new, got / 1e9, n_have, len(left), (": " + ", ".join(left[:10])) if left else ""))


if __name__ == "__main__":
    main()
