#!/usr/bin/env python3
"""Build StatPearls (the publisher's archive, saved by hand from NCBI) into one searchable ZIM for Kiwix.

    python3 statpearls_zim.py                 -> staging/medical/statpearls/statpearls_en_all_<yyyy-mm>.zim
    python3 statpearls_zim.py --html DIR [--only article-22919,article-161]
                                              a few articles as plain HTML files instead, for checking

Reads work/statpearls/statpearls_NBK430685.tar.gz without unpacking it. One page per article with its pictures, tables,
videos and references; contents by first letter. Articles the publisher has marked "(Archived)" are left out, because
they are no longer kept up to date; the count is printed. Articles missing from the publisher's contents list for any
other reason (nursing versions, mostly) are kept and listed on a page of their own.

License: CC BY-NC-ND 4.0 (some articles differ; the archive's license.txt is included). Every page credits its authors.
Household use only: don't pass the converted copy on. Needs libzim for ZIM output, as for factbook_zim.py.
"""
import argparse, collections, html, os, re, sys, tarfile, time
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from factbook_zim import CSS, _ALX_STAGING, _ALX_WORKBENCH, png_icon

SRC = _ALX_WORKBENCH + "/work/statpearls/statpearls_NBK430685.tar.gz"
OUT_DIR = _ALX_STAGING + "/medical/statpearls"
XL = "{http://www.w3.org/1999/xlink}href"
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".mp4": "video/mp4", ".mov": "video/quicktime"}
INLINE = {"bold": "b", "italic": "i", "sub": "sub", "sup": "sup", "underline": "u", "monospace": "code", "strike": "s"}
CELL = {"table", "thead", "tbody", "tfoot", "tr", "td", "th", "caption"}
CSS += """
figure{margin:1.2em 0} img,video{max-width:100%;height:auto} figcaption{font:14px/1.5 system-ui,sans-serif;color:var(--dim)}
.tbl{overflow-x:auto;margin:1em 0} table{border-collapse:collapse;font-size:15px} td,th{border:1px solid var(--line);padding:5px 8px;vertical-align:top;text-align:left}
.by,.refs{font:14px/1.6 system-ui,sans-serif;color:var(--dim)} h4{margin:1em 0 .1em} .az a{font-size:17px}
"""
esc = lambda s: html.escape(s or "", quote=True)
tag = lambda e: e.tag.split("}")[-1] if isinstance(e.tag, str) else ""
stem = lambda n: re.sub(r"\.(jpe?g|png|gif|mp4|mov)$", "", n, flags=re.I)


def text(e):
    return re.sub(r"\s+", " ", "".join(e.itertext())).strip() if e is not None else ""


def parse(data):
    s = data.decode("utf-8")
    try:
        return ET.fromstring(s)
    except ET.ParseError:                          # named entities that only the DTD explains
        return ET.fromstring(re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)(\w+;)", lambda m: esc(html.unescape(m.group(0))), s))


class Page:
    """One article's XML -> HTML. media: {name with or without its ending: file name}; known: article ids in the book."""

    def __init__(self, media, known):
        self.media, self.known, self.missing, self.unknown = media, known, [], collections.Counter()

    def kids(self, e, d):
        return esc(e.text) + "".join(self.one(c, d) + esc(c.tail) for c in e)

    def file(self, e):
        name = e.get(XL) or ""
        f = self.media.get(name) or self.media.get(stem(name))
        if not f:
            self.missing.append(name)
        return f

    def show(self, e):
        f = self.file(e)
        if not f:
            return '<p class="hint">[Picture not in the archive]</p>'
        if MIME[os.path.splitext(f)[1].lower()].startswith("video"):
            return '<video controls preload="metadata" src="%s"></video>' % esc(f)
        return '<img loading="lazy" src="%s" alt="">' % esc(f)

    def one(self, e, d=2):
        t = tag(e)
        if not t:
            return ""                              # a comment or processing instruction
        k = lambda: self.kids(e, d)
        if t in INLINE:
            return "<%s>%s</%s>" % (INLINE[t], k(), INLINE[t])
        if t == "sec":
            i = ' id="%s"' % esc(e.get("id")) if e.get("id") else ""
            return "<section%s>%s</section>" % (i, "".join(self.one(c, d + (tag(c) != "title")) for c in e))
        if t == "title":
            return "<h%d>%s</h%d>" % (min(d, 4), k(), min(d, 4)) if text(e) else ""
        if t == "p":
            # a figure, list or table can't sit inside an HTML paragraph
            has = any(tag(c) in ("list", "fig", "table-wrap", "disp-formula", "media", "graphic", "boxed-text", "disp-quote") for c in e)
            return "<%s>%s</%s>" % (("div class=\"p\"" if has else "p"), k(), "div" if has else "p")
        if t == "list":
            tg = "ol" if e.get("list-type") in ("order", "ordered", "number", "alpha-lower", "alpha-upper", "roman-lower", "roman-upper") else "ul"
            return "<%s>%s</%s>" % (tg, "".join(self.one(c, d) for c in e), tg)
        if t == "list-item":
            return "<li>%s</li>" % k()
        if t in ("fig", "media"):
            c0 = e.find("caption")
            cap = " ".join(x for x in [text(e.find("label"))] + [self.kids(c, d).strip() for c in (c0 if c0 is not None else [])] if x)
            pics = [g for g in e.iter() if tag(g) in ("graphic", "media") and g.get(XL)]
            return '<figure id="%s">%s<figcaption>%s</figcaption></figure>' % (esc(e.get("id")), "".join(self.show(g) for g in pics), cap)
        if t in ("graphic", "inline-graphic"):
            return self.show(e)
        if t == "table-wrap":
            cap = e.find("caption")
            head = " ".join(x for x in (text(e.find("label")), text(cap)) if x)
            body = "".join(self.one(c, d) for c in e if tag(c) not in ("label", "caption"))
            return '<div class="tbl" id="%s">%s%s</div>' % (esc(e.get("id")), "<p><b>%s</b></p>" % esc(head) if head else "", body)
        if t in CELL:
            span = "".join(' %s="%s"' % (a, esc(e.get(a))) for a in ("colspan", "rowspan") if (e.get(a) or "").isdigit())
            return "<%s%s>%s</%s>" % (t, span, k(), t)
        if t in ("col", "colgroup"):
            return ""
        if t == "break":
            return "<br>"
        if t == "xref":
            return '<a href="#%s">%s</a>' % (esc((e.get("rid") or "").split()[0]), k()) if (e.get("rid") or "").strip() else k()
        if t == "related-object":
            to = e.get("document-id")
            return '<a href="%s">%s</a>' % (esc(to), k()) if to in self.known else k()
        if t in ("ext-link", "uri"):
            u = e.get(XL) or ""
            return '<a href="%s">%s</a>' % (esc(u), k()) if re.match(r"https?://", u) else k()
        if t == "disp-quote":
            return "<blockquote>%s</blockquote>" % k()
        if t in ("disp-formula", "boxed-text", "supplementary-material"):
            return "<div>%s</div>" % k()
        if t == "label":
            return "<b>%s</b> " % k()
        if t not in ("caption", "alternatives", "named-content", "styled-content", "inline-formula", "table-wrap-foot", "fn", "fn-group", "floats-group", "body"):
            self.unknown[t] += 1                   # shown as its text; counted so a new kind of element gets noticed
        return k()

    def article(self, root):
        """-> (title, html body)"""
        bp = next(x for x in root.iter() if tag(x) == "book-part")
        meta = bp.find("book-part-meta")
        title = text(meta.find("title-group/title"))
        who = []
        for c in meta.iter("contrib"):
            if c.get("contrib-type") in (None, "author"):
                n = c.find("name")
                w = " ".join(x for x in (text(n.find("given-names")), text(n.find("surname"))) if x) if n is not None else text(c.find("collab"))
                if w:
                    who.append(w)
        when = ""
        for x in meta.iter("date"):
            if x.get("date-type") == "updated":
                y, m, dd = (text(x.find(f)) for f in ("year", "month", "day"))
                when = "-".join([y] + [v.zfill(2) for v in (m, dd) if v])
        body, back = bp.find("body"), bp.find("back")
        secs = [s for s in (body if body is not None else []) if tag(s) == "sec" and text(s.find("title")) and s.get("id")]
        out = ["<h1>%s</h1>" % esc(title), '<p class="by">%s%s</p>' % (esc(", ".join(who)), (". Last updated " + esc(when)) if when else ""),
               "<nav>%s</nav>" % " ".join('<a href="#%s">%s</a>' % (esc(s.get("id")), esc(text(s.find("title")))) for s in secs)]
        out += [self.one(c) for c in (body if body is not None else [])]
        if back is not None:
            for c in back:
                if tag(c) == "ref-list":
                    out.append('<h2>References</h2><div class="refs">%s</div>' % "".join(self.ref(r) for r in c.iter("ref")))
                else:
                    out.append(self.one(c))
        out.append('<p class="hint">From <a href="index">StatPearls</a>, StatPearls Publishing, Treasure Island (FL). '
                   '<a href="license">License: CC BY-NC-ND 4.0</a> unless the article says otherwise. General medical reference, not advice for one patient.</p>')
        return title, "".join(out)

    def ref(self, r):
        lab = text(r.find("label"))
        body = " ".join(re.sub(r"\s+", " ", " ".join(x.strip() for x in c.itertext() if x.strip())) for c in r if tag(c) != "label")
        return '<p id="%s">%s %s</p>' % (esc(r.get("id")), esc(lab), esc(re.sub(r" ([.,;:)])", r"\1", body)))


def wrap(title, body, home=True):
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><link rel="stylesheet" href="style.css"></head><body>%s%s</body></html>') % (
                esc(title), '<nav><a href="index">StatPearls</a></nav>' if home else "", body)


def survey(path):
    """First read: the publisher's contents list, the media names and the license. -> toc ids, article ids, media, license"""
    toc, arts, media, lic = [], [], {}, ""
    with tarfile.open(path, "r|gz") as t:
        for m in t:
            n = os.path.basename(m.name)
            ext = os.path.splitext(n)[1].lower()
            if not m.isfile():
                continue
            if n == "TOC.nxml":
                toc = [x.get("document-id") for x in parse(t.extractfile(m).read()).iter("related-object") if x.get("document-id")]
            elif ext == ".nxml":
                arts.append(n[:-5])
            elif ext in MIME:
                media[n] = media[stem(n)] = n
            elif n == "license.txt":
                lic = t.extractfile(m).read().decode("utf-8", "replace")
    if len(toc) < 1000 or len(arts) < len(toc):
        sys.exit("STOP: %d contents entries and %d articles in %s - is it the StatPearls archive?" % (len(toc), len(arts), path))
    return toc, arts, media, lic


def contents(listed, extra, lic):
    """[(id, title)] -> the index, A-Z, extra and license pages"""
    groups = collections.defaultdict(list)
    for i, t in listed:
        c = t[:1].upper()
        groups[c if "A" <= c <= "Z" else "0-9"].append((t, i))
    links = lambda rows: "<ul>%s</ul>" % "".join('<li><a href="%s">%s</a></li>' % (esc(i), esc(t)) for t, i in sorted(rows, key=lambda r: r[0].lower()))
    keys = sorted(groups)
    az = '<nav class="az">%s</nav>' % " ".join('<a href="list-%s">%s</a>' % (k.lower(), k) for k in keys)
    out = [("index", "StatPearls", "<h1>StatPearls</h1><p>%d medical articles written for clinicians: conditions, medicines, procedures and anatomy. "
            "Use the search box, or pick a first letter.</p>%s%s<p class=\"hint\"><a href=\"license\">License and credits</a>. Articles the publisher has "
            "archived are left out.</p>" % (len(listed) + len(extra), az, '<p><a href="list-extra">%d more articles outside the main contents</a> '
            '(nursing versions, mostly)</p>' % len(extra) if extra else ""))]
    out += [("list-" + k.lower(), "StatPearls: " + k, "<h1>%s</h1>%s%s" % (k, az, links(groups[k]))) for k in keys]
    if extra:
        out.append(("list-extra", "StatPearls: outside the main contents", "<h1>Outside the main contents</h1>" + links([(t, i) for i, t in extra])))
    out.append(("license", "StatPearls: license", '<h1>License</h1><p>StatPearls Publishing. <a href="https://creativecommons.org/licenses/by-nc-nd/4.0/">'
                'CC BY-NC-ND 4.0</a>. This copy changes only the file format, for use in this household; don\'t pass it on.</p>'
                '<pre style="white-space:pre-wrap">%s</pre>' % esc(lic)))
    return out


def build(path, put, only=None):
    """Second read: convert each article and hand every file to put(path, title, mimetype, content, is_article)."""
    toc, arts, media, lic = survey(path)
    known, in_toc = set(arts), set(toc)
    listed, extra, archived, bad, missing, unknown = [], [], 0, [], 0, collections.Counter()
    put("style.css", "", "text/css", CSS, False)
    with tarfile.open(path, "r|gz") as t:
        for m in t:
            n = os.path.basename(m.name)
            ext = os.path.splitext(n)[1].lower()
            if not m.isfile() or n == "TOC.nxml":
                continue
            if ext == ".nxml":
                i = n[:-5]
                if only and i not in only:
                    continue
                pg = Page(media, known)
                try:
                    title, body = pg.article(parse(t.extractfile(m).read()))
                except (ET.ParseError, StopIteration, AttributeError) as e:
                    bad.append("%s (%s)" % (n, e))
                    continue
                if re.search(r"\(\s*archived\s*\)", title, re.I):
                    archived += 1
                    continue
                (listed if i in in_toc else extra).append((i, title))
                missing += len(pg.missing)
                unknown += pg.unknown
                put(i, title, "text/html", wrap(title, body), True)
            elif ext in MIME and not only:
                put(n, "", MIME[ext], t.extractfile(m).read(), False)
    for p, title, body in contents(listed, extra, lic):
        put(p, title, "text/html", wrap(title, body, p != "index"), p == "index")
    print("%d articles from the contents list, %d others, %d archived ones left out" % (len(listed), len(extra), archived))
    print("%d pictures or videos named in articles but not in the archive" % missing)
    if unknown:
        print("elements shown as plain text: " + ", ".join("%s %d" % x for x in unknown.most_common(15)))
    if bad:
        print("%d articles could not be read: %s" % (len(bad), "; ".join(bad[:10])))
    if not only and len(bad) > 20:
        sys.exit("STOP: too many unreadable articles")
    return len(listed) + len(extra)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--html", metavar="DIR")
    ap.add_argument("--only", help="with --html: article ids, separated by commas")
    a = ap.parse_args()
    if a.html:
        os.makedirs(a.html, exist_ok=True)

        def put(path, title, mime, content, front):
            if mime == "text/html":
                content = re.sub(r'href="((?:article|nurse-article|list|index|license)[\w-]*)"', r'href="\1.html"', content)
                path += ".html"
            with open(os.path.join(a.html, path), "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        build(a.src, put, set(a.only.split(",")) if a.only else None)
        return
    month = time.strftime("%Y-%m", time.localtime(os.path.getmtime(a.src)))
    out = os.path.join(OUT_DIR, "statpearls_en_all_%s.zim" % month)
    if os.path.exists(out):
        print("already built: %s" % out)
        return
    from libzim.writer import Creator, Item, StringProvider, Hint

    class It(Item):
        def __init__(self, *v):
            super().__init__()
            self.v = v
        def get_path(self): return self.v[0]
        def get_title(self): return self.v[1]
        def get_mimetype(self): return self.v[2]
        def get_contentprovider(self): return StringProvider(self.v[3])
        def get_hints(self): return {Hint.FRONT_ARTICLE: self.v[4]}

    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = out + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    with Creator(tmp).config_indexing(True, "eng").config_nbworkers(4) as c:
        c.set_mainpath("index")
        try:
            c.add_illustration(size=48, content=png_icon())
        except TypeError:
            c.add_metadata("Illustration_48x48@1", png_icon(), mimetype="image/png")
        for k, v in [("Name", "statpearls_en_all"), ("Title", "StatPearls"), ("Language", "eng"), ("Creator", "StatPearls Publishing"),
                     ("Publisher", "Alexandria library"), ("Date", month + "-01"), ("License", "CC BY-NC-ND 4.0"),
                     ("Tags", "medicine;_category:other"), ("Description", "Medical articles for clinicians: conditions, medicines, procedures")]:
            c.add_metadata(k, v)
        build(a.src, lambda *v: c.add_item(It(*v)))
    os.replace(tmp, out)
    print("-> %s (%.2f GB)" % (out, os.path.getsize(out) / 1e9))
    lst, rel = _ALX_WORKBENCH + "/work/additions/new-files.txt", os.path.relpath(out, _ALX_STAGING)      # for additions-push.sh
    have = open(lst).read().split("\n") if os.path.exists(lst) else []
    if rel not in have:
        os.makedirs(os.path.dirname(lst), exist_ok=True)
        with open(lst, "a") as f:
            f.write(rel + "\n")


if __name__ == "__main__":
    main()
