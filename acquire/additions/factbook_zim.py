#!/usr/bin/env python3
"""Build the CIA World Factbook's last data into one searchable ZIM for Kiwix.

The CIA took the Factbook offline on 4 Feb 2026. The public-domain factbook.json project had copied its data every week
until then; additions-fetch.py (item factbook) saves that copy to work/factbook/factbook-json.zip. One page per country
or place, contents by region and by name. Text only: the Factbook's maps, flags and photos are not in the data.

    python3 factbook_zim.py                -> staging/reference/factbook/theworldfactbook_en_all_2026-02.zim
    python3 factbook_zim.py --html DIR     plain HTML files instead, for checking (--zip FILE to read another copy)

Needs libzim for ZIM output, as for law_zim.py.
"""
import argparse, html, json, os, re, struct, sys, zipfile, zlib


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

SRC = _ALX_WORKBENCH + "/work/factbook/factbook-json.zip"
OUT = _ALX_STAGING + "/reference/factbook/theworldfactbook_en_all_2026-02.zim"
REGIONS = {"africa": "Africa", "antarctica": "Antarctica", "australia-oceania": "Australia and Oceania",
           "central-america-n-caribbean": "Central America and the Caribbean", "central-asia": "Central Asia",
           "east-n-southeast-asia": "East and Southeast Asia", "europe": "Europe", "middle-east": "Middle East",
           "north-america": "North America", "oceans": "Oceans", "south-america": "South America",
           "south-asia": "South Asia", "world": "The world as a whole"}
# places whose data has no country name of its own
NAMES = {"xx": "World", "oo": "Southern Ocean", "xo": "Indian Ocean", "xq": "Arctic Ocean", "zh": "Atlantic Ocean",
         "zn": "Pacific Ocean", "ay": "Antarctica", "ee": "European Union"}
CSS = """
:root{--bg:#fff;--ink:#1d1c1a;--dim:#6b6862;--line:#e3e0da;--acc:#8a5a00}
@media (prefers-color-scheme:dark){:root{--bg:#121312;--ink:#e6e3dc;--dim:#9a968f;--line:#2e302e;--acc:#f0b85a}}
html,body{margin:0;background:var(--bg);color:var(--ink)}
body{font:17px/1.6 Georgia,"Times New Roman",serif;max-width:46em;margin:0 auto;padding:16px 18px 60px}
a{color:var(--acc)} nav{font:14px/1.9 system-ui,sans-serif;color:var(--dim)} nav a{margin-right:.9em}
h1{font-size:1.5em;line-height:1.3;margin:.3em 0 .5em} h2{font-size:1.2em;margin:1.8em 0 .4em;border-bottom:1px solid var(--line)}
h3{font-size:1em;margin:1.1em 0 .1em} p{margin:.3em 0} .sub{margin:.2em 0 .2em 1.1em} .sub b{font-weight:600}
ul{columns:2 14em;padding-left:1.1em} .hint{font:14px/1.5 system-ui,sans-serif;color:var(--dim)}
"""
esc = lambda s: html.escape(s, quote=True)


def rich(s):
    """The data's text, keeping only its paragraph, bold, italic and line-break tags."""
    s = re.sub(r"</?(?!(?:p|b|strong|em|i|br)\b)[a-zA-Z][^>]*>", "", s)
    s = re.sub(r"<(/?)(p|b|strong|em|i|br)\b[^>]*>", r"<\1\2>", s)
    s = re.sub(r"&(?!#?\w+;)", "&amp;", s)
    return re.sub(r"<(?!/?(?:p|b|strong|em|i|br)>)", "&lt;", s).strip()


def block(node, depth=0):
    """One field: its own text, then its named parts."""
    out = []
    if isinstance(node, str):
        return "<p>%s</p>" % rich(node)
    if node.get("text"):
        out.append("<p>%s</p>" % rich(node["text"]))
    for k, v in node.items():
        if k in ("text", "note"):
            continue
        k = k.strip()
        if isinstance(v, dict) and set(v) == {"text"} and "<p>" not in v["text"]:
            out.append('<p class="sub"><b>%s:</b> %s</p>' % (esc(k), rich(v["text"])))
        else:
            out.append('<div class="sub"><b>%s</b>%s</div>' % (esc(k), block(v, depth + 1)))
    if node.get("note"):
        n = node["note"]
        out.append('<p class="sub"><b>Note:</b> %s</p>' % rich(n if isinstance(n, str) else n.get("text", "")))
    return "".join(out)


def name_of(code, data):
    n = (data.get("Government") or {}).get("Country name") or {}
    for k in ("conventional short form", "Dutch short form", "conventional long form", "Dutch long form"):
        t = (n.get(k) or {}).get("text", "")
        t = re.split(r"[;(]", html.unescape(re.sub(r"<[^>]+>", "", t)))[0].strip() if not t.startswith("Congo") else t
        if t and t.lower() != "none":
            return t
    return NAMES.get(code, code.upper())


def wrap(title, body, css="style.css", nav=True):
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>%s</title><link rel="stylesheet" href="%s"></head><body>%s%s'
            '</body></html>') % (esc(title), css, '<nav><a href="index">World Factbook</a></nav>' if nav else "", body)


def pages(zpath):
    """-> [(path, title, html)], index first."""
    places = []
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            m = re.search(r"([^/]+)/([a-z]{2})\.json$", n)
            if m and m.group(1) in REGIONS:
                d = json.loads(z.read(n).decode("utf-8"))
                places.append((m.group(1), m.group(2), name_of(m.group(2), d), d))
    if len(places) < 200:
        sys.exit("STOP: only %d places in %s - is it the factbook.json download?" % (len(places), zpath))
    out = []
    for region, code, name, d in places:
        secs = [(s, v) for s, v in d.items() if isinstance(v, dict) and v]
        ids = {s: re.sub(r"\W+", "-", s.lower()) for s, _ in secs}
        b = ["<h1>%s</h1>" % esc(name), "<nav>%s</nav>" % " ".join('<a href="#%s">%s</a>' % (ids[s], esc(s)) for s, _ in secs)]
        for s, v in secs:
            b.append('<h2 id="%s">%s</h2>' % (ids[s], esc(s)))
            b += ["<h3>%s</h3>%s" % (esc(f.strip()), block(x)) for f, x in v.items()]
        out.append((code, name, wrap(name, "".join(b))))
    idx = ["<h1>The World Factbook</h1><p class=\"hint\">The CIA's reference on every country, as it stood when the CIA took "
           "it offline on 4 February 2026. Text only: the maps, flags and photos were not saved with the data. Figures carry "
           "the year they were estimated.</p>"]
    for region, label in REGIONS.items():
        here = sorted((n, c) for r, c, n, _ in places if r == region)
        if here:
            idx.append("<h2>%s</h2><ul>%s</ul>" % (esc(label), "".join('<li><a href="%s">%s</a></li>' % (c, esc(n)) for n, c in here)))
    return [("index", "The World Factbook", wrap("The World Factbook", "".join(idx), nav=False))] + out


def png_icon():
    """48x48 icon: amber frame and disc on dark."""
    rows = []
    for y in range(48):
        row = bytearray([0])
        for x in range(48):
            on = x < 3 or y < 3 or x > 44 or y > 44 or (x - 23.5) ** 2 + (y - 23.5) ** 2 < 150
            row += bytes((240, 169, 59, 255) if on else (30, 31, 30, 255))
        rows.append(bytes(row))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 48, 48, 8, 6, 0, 0, 0))
            + ch(b"IDAT", zlib.compress(b"".join(rows), 9)) + ch(b"IEND", b""))


def write_zim(out, pgs):
    from libzim.writer import Creator, Item, StringProvider, Hint

    class It(Item):
        def __init__(self, path, title, mime, content, front):
            super().__init__()
            self.a = (path, title, mime, content, front)
        def get_path(self): return self.a[0]
        def get_title(self): return self.a[1]
        def get_mimetype(self): return self.a[2]
        def get_contentprovider(self): return StringProvider(self.a[3])
        def get_hints(self): return {Hint.FRONT_ARTICLE: self.a[4]}

    with Creator(out).config_indexing(True, "eng").config_nbworkers(2) as c:
        c.set_mainpath("index")
        try:
            c.add_illustration(size=48, content=png_icon())
        except TypeError:
            c.add_metadata("Illustration_48x48@1", png_icon(), mimetype="image/png")
        for k, v in [("Name", "theworldfactbook_en_all"), ("Title", "The World Factbook"), ("Language", "eng"),
                     ("Creator", "Central Intelligence Agency"), ("Publisher", "Alexandria library"), ("Date", "2026-02-04"),
                     ("Tags", "reference;_category:other"), ("Description", "The CIA's facts on every country, final edition (February 2026)")]:
            c.add_metadata(k, v)
        c.add_item(It("style.css", "style.css", "text/css", CSS, False))
        for path, title, body in pgs:
            c.add_item(It(path, title, "text/html", body, True))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", default=SRC)
    ap.add_argument("--html", metavar="DIR")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if not a.html and os.path.exists(a.out):
        print("already built: %s" % a.out)
        return
    pgs = pages(a.zip)
    if a.html:
        os.makedirs(a.html, exist_ok=True)
        open(os.path.join(a.html, "style.css"), "w").write(CSS)
        for path, _, body in pgs:
            open(os.path.join(a.html, path + ".html"), "w", encoding="utf-8").write(re.sub(r'href="(index|[a-z]{2})"', r'href="\1.html"', body))
        print("%d pages in %s" % (len(pgs), a.html))
        return
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    tmp = a.out + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    write_zim(tmp, pgs)
    os.replace(tmp, a.out)
    print("%d pages -> %s (%.1f MB)" % (len(pgs), a.out, os.path.getsize(a.out) / 1e6))


if __name__ == "__main__":
    main()
