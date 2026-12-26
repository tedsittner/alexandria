#!/usr/bin/env python3
"""Turn the DailyMed full-release zips into one searchable ZIM for Kiwix.

Every label (SPL XML) is rendered with the FDA's own stylesheet into the same page DailyMed shows online,
with its images, and indexed for full-text search. An A-Z index by product name is the ZIM's main page.

  python3 dailymed_zim.py fetch-stylesheet           # once: download the FDA stylesheet set (needs internet)
  python3 dailymed_zim.py build --test               # ~300 labels from the veterinary zip -> dailymed-test.zim
  python3 dailymed_zim.py build                      # everything (hours) -> dailymed_en_all_<yyyy-mm>.zim

Options for build: --src DIR (default /mnt/workbench/staging/medical), --out FILE, --no-images,
--only SUBSTRING (only zips whose name contains it), --limit N (labels per zip), --workers N.
Needs: python3-lxml (apt) and libzim (pip).
"""
import argparse, datetime, io, os, re, struct, sys, time, urllib.parse, urllib.request, zipfile, zlib
from multiprocessing import Pool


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

HERE = os.path.dirname(os.path.abspath(__file__))
XSL_DIR = os.path.join(HERE, "stylesheet")
XSL_BASE = "https://www.accessdata.fda.gov/spl/stylesheet/"
NS = {"v3": "urn:hl7-org:v3"}
CATEGORY = [("human_rx", "Prescription"), ("human_otc", "Over the counter"), ("animal", "Veterinary"),
            ("homeopathic", "Homeopathic"), ("remainder", "Other")]


# ------------------------------------------------------------ stylesheet
def fetch_stylesheet():
    os.makedirs(XSL_DIR, exist_ok=True)
    todo, seen = ["spl.xsl", "spl.css", "spl.js"], set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        url = urllib.parse.urljoin(XSL_BASE, name)
        try:
            data = urllib.request.urlopen(url, timeout=60).read()
        except Exception as e:
            print("  could not fetch %s: %s" % (url, e))
            continue
        path = os.path.join(XSL_DIR, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "wb").write(data)
        print("  %-28s %7d bytes" % (name, len(data)))
        text = data.decode("utf-8", "replace")
        if name.endswith((".xsl", ".xml")):
            deps = re.findall(r'<xsl:(?:import|include)\s+href="([^"]+)"', text)
            deps += re.findall(r"document\(\s*'([^']+\.x(?:sl|ml))'\s*\)", text)
        elif name.endswith(".css"):
            deps = [u for u in re.findall(r"url\(\s*['\"]?([^'\")]+)", text) if not u.startswith(("data:", "http"))]
        else:
            deps = []
        for d in deps:
            if "://" not in d:
                todo.append(os.path.normpath(os.path.join(os.path.dirname(name), d)).replace(os.sep, "/"))
    print("stylesheet set saved in %s (%d files)" % (XSL_DIR, len(seen)))


# ------------------------------------------------------------ worker
_xslt = None
_zips = {}


BATCH = 2000          # labels handed to the workers at a time


def rss():
    """Resident memory of this (main) process, for the progress line."""
    try:
        for line in open("/proc/self/status"):
            if line.startswith("VmRSS:"):
                return "%.1f GB" % (int(line.split()[1]) / 1048576)
    except OSError:
        pass
    return "?"


def _init(no_images):
    global _xslt, _no_images
    from lxml import etree
    _xslt = etree.XSLT(etree.parse(os.path.join(XSL_DIR, "spl.xsl")))
    _no_images = no_images


def _text(node, path):
    r = node.xpath(path, namespaces=NS)
    return " ".join(" ".join(r[0].itertext()).split()) if r else ""


def render(task):
    """(outer zip, inner zip name) -> (setid, title, labeler, html bytes, [(image name, bytes)]) or error string."""
    from lxml import etree
    outer, inner = task
    try:
        z = _zips.get(outer)
        if z is None:
            z = _zips[outer] = zipfile.ZipFile(outer)
        iz = zipfile.ZipFile(io.BytesIO(z.read(inner)))
        xmls = [n for n in iz.namelist() if n.lower().endswith(".xml")]
        if not xmls:
            return "no xml in " + inner
        doc = etree.fromstring(iz.read(xmls[0]), etree.XMLParser(huge_tree=True, resolve_entities=False))
        setid = (doc.xpath("string(v3:setId/@root)", namespaces=NS) or os.path.basename(inner)[:-4]).lower()
        title = _text(doc, "(//v3:manufacturedProduct/v3:manufacturedProduct/v3:name"
                           "|//v3:manufacturedProduct/v3:manufacturedMedicine/v3:name)[1]") or _text(doc, "v3:title") or setid
        generic = _text(doc, "(//v3:asEntityWithGeneric/v3:genericMedicine/v3:name)[1]")
        labeler = _text(doc, "v3:author/v3:assignedEntity/v3:representedOrganization/v3:name")
        out = _xslt(doc, css="'../spl.css'", resourcesdir="'../'")
        html = str(out)
        # images are stored beside the page under <setid>/; the label refers to them by bare file name
        html = re.sub(r'(<img\b[^>]*\bsrc=")(?![a-z]+:|/|\.\./)([^"/]+)"', r'\g<1>%s/\g<2>"' % setid, html, flags=re.I)
        imgs = [] if _no_images else [(os.path.basename(n), iz.read(n)) for n in iz.namelist()
                                      if n.lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]
        name = title.strip().title() if title.isupper() else title.strip()
        if generic and generic.lower() not in name.lower():
            name += " (" + (generic.lower() if generic.isupper() else generic) + ")"
        return setid, name, labeler, html.encode("utf-8"), imgs, outer
    except Exception as e:
        return "%s in %s: %s" % (type(e).__name__, inner, e)


# ------------------------------------------------------------ zim
def png_icon():
    """48x48 amber square with a dark cross, as the ZIM illustration (no image library needed)."""
    w = h = 48
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            cross = (20 <= x < 28 and 10 <= y < 38) or (10 <= x < 38 and 20 <= y < 28)
            row += bytes((16, 17, 16) if cross else (240, 169, 59))
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", raw) + chunk(b"IEND", b"")


INDEX_CSS = """body{font:16px/1.45 system-ui,sans-serif;margin:0 auto;max-width:900px;padding:16px;color:#1a1a1a}
h1{font-size:24px}h2{font-size:15px;margin:22px 0 8px;color:#555;text-transform:uppercase;letter-spacing:.06em}
.az{display:flex;flex-wrap:wrap;gap:6px}.az a{min-width:44px;min-height:44px;display:inline-flex;align-items:center;
justify-content:center;border:1px solid #ccc;border-radius:6px;text-decoration:none;font-weight:600}
ul{list-style:none;padding:0}li{padding:9px 0;border-bottom:1px solid #eee}li small{color:#666;display:block}
.note{color:#555;font-size:14px}"""


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def letter(name):
    c = name[:1].upper()
    return c if "A" <= c <= "Z" else "#"


def build(a):
    from libzim.writer import Creator, Item, StringProvider, Hint

    class It(Item):
        def __init__(self, path, title, mime, content, front=False, compress=True):
            super().__init__()
            self.p, self.t, self.m, self.c, self.f, self.z = path, title, mime, content, front, compress

        def get_path(self): return self.p
        def get_title(self): return self.t
        def get_mimetype(self): return self.m
        def get_contentprovider(self): return StringProvider(self.c)
        def get_hints(self): return {Hint.FRONT_ARTICLE: self.f, Hint.COMPRESS: self.z}

    if not os.path.exists(os.path.join(XSL_DIR, "spl.xsl")):
        sys.exit("Run 'fetch-stylesheet' first.")
    zips = sorted(f for f in os.listdir(a.src) if f.startswith("dm_spl_release_") and f.endswith(".zip"))
    if a.test:
        a.only, a.limit = a.only or "animal", a.limit or 300
    if a.only:
        zips = [z for z in zips if a.only in z]
    if not zips:
        sys.exit("No dm_spl_release_*.zip files in %s" % a.src)
    tasks = []
    for zname in zips:
        cat = next((label for key, label in CATEGORY if key in zname), "Other")
        inner = [n for n in zipfile.ZipFile(os.path.join(a.src, zname)).namelist() if n.lower().endswith(".zip")]
        if a.limit:
            inner = inner[:a.limit]
        tasks += [((os.path.join(a.src, zname), n), cat) for n in inner]
        print("  %-42s %7d labels  %s" % (zname, len(inner), cat))
    out = a.out or ("dailymed-test.zim" if a.test else
                    os.path.join(a.src, "dailymed_en_all_%s.zim" % datetime.date.today().strftime("%Y-%m")))
    print("%d labels -> %s" % (len(tasks), out))

    entries, seen, errors, n_img, t0 = [], set(), 0, 0, time.time()
    cat_of = {}
    creator = Creator(out).config_indexing(True, "eng").config_nbworkers(max(2, (os.cpu_count() or 4) // 4))
    with creator as c:
        c.set_mainpath("index")
        try:
            c.add_illustration(size=48, content=png_icon())
        except TypeError:                     # older python-libzim: illustration as metadata
            c.add_metadata("Illustration_48x48@1", png_icon(), mimetype="image/png")
        today = datetime.date.today().isoformat()
        for k, v in [("Name", "dailymed_en_all"), ("Title", "DailyMed drug labels"), ("Language", "eng"),
                     ("Creator", "U.S. National Library of Medicine"), ("Publisher", "Alexandria library"),
                     ("Date", today), ("Tags", "medicine;drugs;_category:other"),
                     ("Description", "Every US prescription, OTC and veterinary drug label, as published by the FDA"),
                     ("LongDescription", "The DailyMed full release rendered with the FDA SPL stylesheet: indications, "
                      "dosage, warnings, interactions and package labels for every listed product.")]:
            c.add_metadata(k, v)
        for name in os.listdir(XSL_DIR):
            if name.endswith((".css", ".js")):
                c.add_item(It(name, name, "text/css" if name.endswith(".css") else "application/javascript",
                              open(os.path.join(XSL_DIR, name), "rb").read()))
        c.add_item(It("index.css", "index.css", "text/css", INDEX_CSS))
        # Work through the labels in slices: the pool only runs ahead of the writer by one slice,
        # so finished pages can't pile up in memory faster than libzim writes and indexes them.
        def results(pool):
            for b0 in range(0, len(tasks), BATCH):
                for res in pool.imap_unordered(render, [t[0] for t in tasks[b0:b0 + BATCH]], chunksize=4):
                    yield res
        with Pool(a.workers or max(1, (os.cpu_count() or 2) - 2), initializer=_init, initargs=(a.no_images,),
                  maxtasksperchild=2000) as pool:
            for i, res in enumerate(results(pool), 1):
                if isinstance(res, str):
                    errors += 1
                    if errors <= 20:
                        print("  skipped: " + res[:200])
                    continue
                setid, title, labeler, html, imgs, outer = res
                if setid in seen:
                    continue
                seen.add(setid)
                c.add_item(It("l/%s.html" % setid, title, "text/html", html, front=True))
                for iname, data in imgs:
                    mime = "image/png" if iname.lower().endswith(".png") else "image/gif" if iname.lower().endswith(".gif") else "image/jpeg"
                    c.add_item(It("l/%s/%s" % (setid, iname), "", mime, data, compress=False))
                    n_img += 1
                entries.append((title, labeler, setid))
                cat_of[setid] = next((lab for key, lab in CATEGORY if key in os.path.basename(outer)), "Other")
                if i % 1000 == 0 or i == len(tasks):
                    rate = i / (time.time() - t0)
                    print("  %7d / %d labels  %5.1f per s  ~%.0f min left  (%d skipped)  memory %s" % (
                        i, len(tasks), rate, (len(tasks) - i) / rate / 60, errors, rss()), flush=True)
        # A-Z index across all categories, one page per letter
        entries.sort(key=lambda e: e[0].lower())
        groups = {}
        for e in entries:
            groups.setdefault(letter(e[0]), []).append(e)
        az = '<div class="az">%s</div>' % "".join('<a href="az/%s">%s</a>' % (urllib.parse.quote(k), esc(k))
                                                   for k in sorted(groups))
        c.add_item(It("index", "DailyMed drug labels", "text/html",
                      '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                      '<title>DailyMed drug labels</title><link rel="stylesheet" href="index.css"></head><body>'
                      '<h1>DailyMed drug labels</h1><p class="note">%s labels from the FDA&rsquo;s DailyMed release of %s. '
                      'Use the search box above to search every label word for word, or pick a letter.</p>%s</body></html>'
                      % ("{:,}".format(len(entries)), today, az)))
        for k, rows in groups.items():
            items = "".join('<li><a href="../l/%s.html">%s</a><small>%s &middot; %s</small></li>' % (
                setid, esc(t), esc(lab), esc(cat_of.get(setid, ""))) for t, lab, setid in rows)
            c.add_item(It("az/" + k, "Drug labels: " + k, "text/html",
                          '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                          '<title>Drug labels: %s</title><link rel="stylesheet" href="../index.css"></head><body>'
                          '<p><a href="../index">&larr; All letters</a></p><h1>%s</h1><ul>%s</ul></body></html>' % (esc(k), esc(k), items)))
    secs = time.time() - t0
    print("done: %s labels, %s images, %d skipped, %.1f min (%.1f labels per s) -> %s (%.2f GB)" % (
        "{:,}".format(len(entries)), "{:,}".format(n_img), errors, secs / 60, len(tasks) / max(secs, 1), out,
        os.path.getsize(out) / 1e9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch-stylesheet", "build"])
    ap.add_argument("--src", default=_ALX_STAGING + "/medical")
    ap.add_argument("--out")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int)
    ap.add_argument("--no-images", action="store_true")
    a = ap.parse_args()
    if a.cmd == "fetch-stylesheet":
        fetch_stylesheet()
    else:
        build(a)


if __name__ == "__main__":
    main()
