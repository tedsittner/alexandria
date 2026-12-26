#!/usr/bin/env python3
"""Turn the US Code (House OLRC, USLM XML) and the eCFR titles (GPO bulk XML) into one searchable ZIM for Kiwix.

Every section of every title becomes a page, with breadcrumbs, previous/next links, the statutory notes folded
away under "Notes", and working cross-references: US Code references link to their sections, "§ 1.1" in a CFR
section links to that section of the same title, and "7 U.S.C. 2131" in a CFR authority line links to the Code.

  python3 law_zim.py build                       # -> /mnt/workbench/staging/reference/uslaw_en_all_<yyyy-mm>.zim
  python3 law_zim.py build --test                # US Code titles 4 and 16 and CFR title 9 only -> uslaw-test.zim
  python3 law_zim.py html --usc FILE --cfr FILE --out DIR    # write plain HTML files instead (for checking)

Options: --usc-zip ZIP (default reference/xml_uscAll@*.zip), --cfr GLOB (default reference/ECFR-title*.xml),
--out FILE. Needs python3-lxml and, for ZIM output, libzim (pip install libzim), as for dailymed_zim.py.
"""
import argparse, datetime, glob, html, io, os, posixpath, re, struct, sys, time, zipfile, zlib
from lxml import etree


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

STAGING = _ALX_STAGING + "/reference"
U = "{http://xml.house.gov/schemas/uslm/1.0}"
XH = "{http://www.w3.org/1999/xhtml}"
esc = lambda s: html.escape(s or "", quote=False)
attr = lambda s: html.escape(s or "", quote=True)

USC_LEVELS = ("title", "subtitle", "chapter", "subchapter", "part", "subpart", "division", "subdivision",
              "article", "subarticle", "level")
APPENDIX_NAMES = {"5a": "Government Organization and Employees", "11a": "Bankruptcy Rules",
                  "18a": "Crimes and Criminal Procedure: Rules", "28a": "Judiciary and Judicial Procedure: Court Rules",
                  "50a": "War and National Defense (eliminated)"}
LEAVES = ("section", "courtRule", "reorganizationPlan")          # each becomes its own page
CONTAINERS = USC_LEVELS + ("appendix", "courtRules", "reorganizationPlans", "compiledAct")
LEAF_TAGS = tuple(U + t for t in LEAVES)
CONTAINER_TAGS = tuple(U + t for t in CONTAINERS)
SUB_LEVELS = ("subsection", "paragraph", "subparagraph", "clause", "subclause", "item", "subitem", "subsubitem")
CFR_NAMES = {"1": "General Provisions", "7": "Agriculture", "9": "Animals and Animal Products", "14": "Aeronautics and Space", "21": "Food and Drugs",
             "29": "Labor", "33": "Navigation and Navigable Waters", "36": "Parks, Forests, and Public Property",
             "40": "Protection of Environment", "46": "Shipping", "47": "Telecommunication", "49": "Transportation",
             "50": "Wildlife and Fisheries"}

CSS = """
:root{--bg:#fff;--ink:#1d1c1a;--dim:#6b6862;--line:#e3e0da;--acc:#8a5a00;--note:#f6f3ec}
@media (prefers-color-scheme:dark){:root{--bg:#121312;--ink:#e6e3dc;--dim:#9a968f;--line:#2e302e;--acc:#f0b85a;--note:#1b1c1a}}
html,body{margin:0;background:var(--bg);color:var(--ink)}
body{font:17px/1.6 Georgia,"Times New Roman",serif;max-width:46em;margin:0 auto;padding:16px 18px 60px}
a{color:var(--acc)} nav.crumbs{font:13px/1.5 system-ui,sans-serif;color:var(--dim);margin-bottom:10px}
nav.crumbs a{color:var(--dim)} h1{font-size:1.45em;line-height:1.3;margin:.2em 0 .6em}
h2{font-size:1.15em;margin:1.4em 0 .4em} h3{font-size:1.02em;margin:1.2em 0 .3em} h4{font-size:.95em;margin:1em 0 .3em}
.cite{font:13px system-ui,sans-serif;color:var(--dim);margin:-.4em 0 1em}
.lvl{margin:.35em 0 .35em 1.4em} .lvl>.num{font-weight:bold;margin-right:.3em} .lvl>b{margin-right:.3em}
.sec>.lvl{margin-left:0} p{margin:.45em 0}
.source,.cita,.auth{font-size:.88em;color:var(--dim)} .auth p{display:inline;margin:0 0 0 .3em} .quoted{display:block;margin:.4em 0 .4em 1.2em;padding-left:.8em;border-left:3px solid var(--line)}
details.notes{margin-top:1.6em;border-top:1px solid var(--line);padding-top:.6em}
details.notes summary{font:600 14px system-ui,sans-serif;cursor:pointer;color:var(--dim)}
.note{background:var(--note);padding:.5em .8em;margin:.6em 0;border-radius:4px}
table{border-collapse:collapse;margin:.6em 0;font-size:.9em} td,th{border:1px solid var(--line);padding:3px 6px;vertical-align:top}
table.toc td,table.toc th{border:0;padding:1px 8px 1px 0}
ul.toc{list-style:none;padding:0;margin:.4em 0} ul.toc li{padding:.3em 0;border-bottom:1px solid var(--line)}
ul.toc li.grp{border:0;padding-top:1em;font:600 13px system-ui,sans-serif;color:var(--dim);text-transform:uppercase;letter-spacing:.04em}
ul.toc a{display:grid;grid-template-columns:8em 1fr;gap:.6em;text-decoration:none} ul.toc a:hover .t{text-decoration:underline}
ul.toc .n{font-weight:bold;color:var(--ink)} ul.toc .t{color:var(--acc)}
.lvl>.num+.txt,.lvl>.num+.txt>p:first-child{display:inline} .gone{color:var(--dim)}
nav.pn{display:flex;justify-content:space-between;gap:1em;margin-top:2em;padding-top:.8em;border-top:1px solid var(--line);font:14px system-ui,sans-serif}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(18em,1fr));gap:0 2.5em}
.sc{font-variant:small-caps} .fig{font:13px system-ui,sans-serif;color:var(--dim);border:1px dashed var(--line);padding:.4em .6em;display:inline-block}
.foot{font-size:.85em;color:var(--dim)} .hint{font:14px system-ui,sans-serif;color:var(--dim)}
"""


# ------------------------------------------------------------------------------------------------ pages
class Page:
    __slots__ = ("path", "title", "body", "front")

    def __init__(self, path, title, body, front=True):
        self.path, self.title, self.body, self.front = path, title, body, front


def rel(src, dst):
    """Relative link from page src to page dst (both ZIM paths like usc/t4/s1)."""
    if "#" in dst:
        dst, frag = dst.split("#", 1)
        frag = "#" + frag
    else:
        frag = ""
    if dst == src:
        return frag or "#"
    return posixpath.relpath(dst, posixpath.dirname(src) or ".") + frag


def wrap(path, title, crumbs, body):
    up = rel(path, "law.css")
    cr = " &rsaquo; ".join('<a href="%s">%s</a>' % (attr(rel(path, p)), esc(t)) for p, t in crumbs)
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><link rel="stylesheet" href="%s"></head><body>%s%s</body></html>') % (
        esc(title), attr(up), ('<nav class="crumbs">%s</nav>' % cr) if cr else "", body)


def toc_list(path, rows):
    """rows: (kind, target, number, title, gone) with kind 'item' or 'grp'."""
    out = ['<ul class="toc">']
    for kind, target, num, title, gone in rows:
        if kind == "grp":
            out.append('<li class="grp">%s</li>' % esc(title))
        else:
            out.append('<li%s><a href="%s"><span class="n">%s</span><span class="t">%s</span></a></li>' % (
                ' class="gone"' if gone else "", attr(rel(path, target)), esc(num), esc(title)))
    out.append("</ul>")
    return "".join(out)


def prevnext(path, prev, nxt):
    if not prev and not nxt:
        return ""
    a = lambda p, lab: '<a href="%s">%s</a>' % (attr(rel(path, p[0])), lab % esc(p[1])) if p else "<span></span>"
    return '<nav class="pn">%s%s</nav>' % (a(prev, "&larr; %s"), a(nxt, "%s &rarr;"))


SMALL = {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on", "or", "the", "to", "with", "under"}


def tcase(s):
    """Title-case an ALL-CAPS heading without capitalising small words."""
    if not s or not s.isupper():
        return s
    words = s.lower().split(" ")
    return " ".join(w if (i and w in SMALL) else w[:1].upper() + w[1:] for i, w in enumerate(words))


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def slug(s):
    return re.sub(r"[^0-9A-Za-z.\-]+", "-", s).strip("-") or "x"


# ================================================================================================ US Code
def uslm_text(e):
    return clean("".join(e.itertext()))


def usc_page_path(identifier):
    p = identifier.strip("/").replace("us/usc/", "usc/", 1)
    return re.sub(r"[\s\"'<>#?%\\]+", "-", p)       # a few source identifiers contain spaces


class USC:
    """One US Code title file -> pages. Registry of identifier -> path is shared across titles for links."""

    def __init__(self, root, registry):
        self.root, self.reg = root, registry
        self.tree, self.memo, self.claimed = root.getroottree(), {}, set()
        self.title_num = (root.findtext(".//" + U + "docNumber") or "").strip()
        self.release = (root.findtext(".//" + U + "docPublicationName") or "").strip()
        main = root.find(U + "main")
        self.top = main.find(U + "title") if main is not None else root.find(U + "appendix")
        if self.top is None:
            raise ValueError("no <title> or <appendix> in this file")
        self.is_app = self.top.tag == U + "appendix"
        m = re.match(r"(\d+)[aA]$", self.title_num)
        self.disp = ("%s Appendix" % m.group(1)) if m else self.title_num        # "28 Appendix"
        self.cite = ("%s U.S.C. App." % m.group(1)) if m else "%s U.S.C." % self.title_num

    # ---------- pass 1: which identifiers become pages
    def collect(self):
        for e in self.top.iter(*[U + t for t in LEAVES + CONTAINERS]):
            if self._inside_quote(e) or self._inside_section(e):
                continue
            ident = self.ident(e)
            if not ident:
                continue
            if ident in self.claimed:            # the source repeats an identifier: give this one its own page
                k = 2
                while "%s-%d" % (ident, k) in self.claimed:
                    k += 1
                ident = "%s-%d" % (ident, k)
                self.memo[self.tree.getpath(e)] = ident
            self.claimed.add(ident)
            self.reg[ident] = usc_page_path(ident)

    def _inside_quote(self, e):
        p = e.getparent()
        while p is not None:
            if p.tag == U + "quotedContent":
                return True
            p = p.getparent()
        return False

    def _inside_section(self, e):
        p = e.getparent()
        while p is not None:
            if p.tag in LEAF_TAGS:
                return True
            p = p.getparent()
        return False

    def ident(self, e):
        """The element's identifier, or one made from its nearest identified ancestor and its number.
        None for an unnumbered grouping (it is then looked through, its contents listed one level up)."""
        k = self.tree.getpath(e)
        if k not in self.memo:
            self.memo[k] = self._ident(e)
        return self.memo[k]

    def _ident(self, e):
        i = e.get("identifier")
        if i:
            return i
        if e is self.top or (e.getparent() is not None and e.getparent() is self.root):
            return "/us/usc/t%s" % self.title_num.lower()          # e.g. Title 50 Appendix has no identifier
        num = e.find(U + "num")
        val = ((num.get("value") if num is not None else None) or (uslm_text(num) if num is not None else "")).strip()
        if not val:
            return None
        p = e.getparent()
        while p is not None and not (isinstance(p.tag, str) and p.tag in CONTAINER_TAGS + LEAF_TAGS and self.ident(p)):
            p = p.getparent()
        if p is None:
            return None
        key = {"section": "s", "courtRule": "r", "reorganizationPlan": "rp"}.get(e.tag.replace(U, ""), e.tag.replace(U, "")[:2])
        return "%s/%s%s" % (self.ident(p), key, slug(val))

    def children(self, e):
        """Child elements, looking through unnumbered groupings such as <courtRules>."""
        for c in e:
            if not isinstance(c.tag, str):
                continue
            if c.tag in CONTAINER_TAGS and not self.ident(c):
                yield from self.children(c)
            else:
                yield c

    # ---------- links
    def link(self, href, src):
        if not href or not href.startswith("/us/usc/"):
            return None
        h = href
        while h.count("/") > 2:
            if h in self.reg:
                frag = href[len(h):].strip("/").replace("/", "_")
                if frag and not h.rsplit("/", 1)[-1].startswith("s"):
                    return None      # a section that isn't in the Code any more: don't point at its chapter instead
                return rel(src, self.reg[h] + ("#" + frag if frag else ""))
            h = h.rsplit("/", 1)[0]
        return None

    # ---------- rendering of section content
    def render(self, e, src, sec_id, depth=0):
        out = []
        self._render(e, out, src, sec_id, depth)
        return "".join(out)

    def _kids(self, e, out, src, sec_id, depth):
        if e.text:
            out.append(esc(e.text))
        for c in e:
            self._render(c, out, src, sec_id, depth)
            if c.tail:
                out.append(esc(c.tail))

    def _render(self, e, out, src, sec_id, depth):
        if not isinstance(e.tag, str):
            return
        tag = e.tag
        if tag.startswith(XH):
            t = tag[len(XH):]
            if t in ("table", "thead", "tbody", "tfoot", "tr", "td", "th", "colgroup", "col", "p", "span", "i", "b",
                     "sup", "sub", "br", "em", "strong", "caption"):
                keep = "".join(' %s="%s"' % (k, attr(v)) for k, v in e.attrib.items() if k in ("colspan", "rowspan"))
                if t in ("br", "col"):
                    out.append("<%s%s>" % (t, keep))
                    return
                out.append("<%s%s>" % (t, keep))
                self._kids(e, out, src, sec_id, depth)
                out.append("</%s>" % t)
            else:
                self._kids(e, out, src, sec_id, depth)
            return
        t = tag.replace(U, "")
        if t in SUB_LEVELS or (t == "level" and depth > 0):
            ident = e.get("identifier") or ""
            anchor = ident[len(sec_id):].strip("/").replace("/", "_") if sec_id and ident.startswith(sec_id) else ""
            out.append('<div class="lvl"%s>' % (' id="%s"' % attr(anchor) if anchor else ""))
            for c in e:
                self._render(c, out, src, sec_id, depth + 1)
                if c.tail and c.tail.strip():
                    out.append(esc(c.tail))
            out.append("</div>")
        elif t == "num":
            out.append('<span class="num">%s</span>' % esc(uslm_text(e)))
        elif t == "heading":
            out.append("<b>%s</b> " % esc(uslm_text(e)))
        elif t in ("content", "chapeau", "continuation", "proviso"):
            out.append('<div class="txt">')
            self._kids(e, out, src, sec_id, depth)
            out.append("</div>")
        elif t == "p":
            out.append("<p>")
            self._kids(e, out, src, sec_id, depth)
            out.append("</p>")
        elif t in ("b", "i", "sup", "sub"):
            out.append("<%s>" % t)
            self._kids(e, out, src, sec_id, depth)
            out.append("</%s>" % t)
        elif t == "inline":
            cls = e.get("class") or ""
            out.append('<span class="%s">' % ("sc" if "smallCaps" in cls else ""))
            self._kids(e, out, src, sec_id, depth)
            out.append("</span>")
        elif t == "ref":
            href = self.link(e.get("href"), src)
            if href:
                out.append('<a href="%s">' % attr(href))
                self._kids(e, out, src, sec_id, depth)
                out.append("</a>")
            else:
                self._kids(e, out, src, sec_id, depth)
        elif t == "quotedContent":
            out.append('<span class="quoted">')
            self._kids(e, out, src, sec_id, depth + 1)
            out.append("</span>")
        elif t == "sourceCredit":
            out.append('<p class="source">')
            self._kids(e, out, src, sec_id, depth)
            out.append("</p>")
        elif t == "notes":
            out.append('<details class="notes"><summary>Notes: history, amendments and related provisions</summary>')
            self._kids(e, out, src, sec_id, depth)
            out.append("</details>")
        elif t == "note":
            out.append('<div class="note">')
            h = e.find(U + "heading")
            if h is not None:
                out.append("<h4>%s</h4>" % esc(uslm_text(h)))
            for c in e:
                if c is not h:
                    self._render(c, out, src, sec_id, depth)
                if c.tail and c.tail.strip():
                    out.append(esc(c.tail))
            out.append("</div>")
        elif t in ("toc", "layout"):
            out.append('<table class="toc">')
            for c in e.iter(U + "tocItem", U + "header"):
                out.append("<tr>")
                for col in c.findall(U + "column"):
                    out.append("<td>")
                    self._kids(col, out, src, sec_id, depth)
                    out.append("</td>")
                out.append("</tr>")
            out.append("</table>")
        elif t in ("section",) and depth > 0:      # a section quoted inside an amendment
            for c in e:
                self._render(c, out, src, sec_id, depth + 1)
        else:
            self._kids(e, out, src, sec_id, depth)

    # ---------- pass 2: pages
    def pages(self):
        h = self.top.find(U + "heading")
        tname = re.sub(r"\s*Current through.*$", "", clean(uslm_text(h)) if h is not None else "")
        tname = APPENDIX_NAMES.get(self.title_num.lower(), tname)
        self.title_label = "Title %s — %s" % (self.disp, tcase(tname))
        crumbs0 = [("index", "US Code and CFR")]
        yield from self._struct(self.top, crumbs0, top=True)

    def _label(self, e):
        num = e.find(U + "num")
        head = e.find(U + "heading")
        n = clean(uslm_text(num)) if num is not None else ""
        h = clean(uslm_text(head)) if head is not None else ""
        n = n.rstrip("—–-. ")
        if n.isupper():
            n = n[:1] + n[1:].lower() if " " not in n else n.split(" ", 1)[0].capitalize() + " " + n.split(" ", 1)[1]
        return n, h

    def _struct(self, e, crumbs, top=False):
        ident = self.ident(e)
        path = self.reg[ident]
        n, h = self._label(e)
        label = ("%s %s" % (n, tcase(h))).strip() if n.lower().startswith(("title", "chapter", "subchapter", "part", "subpart",
                                                                            "subtitle", "division", "article", "rule")) else tcase(h) or n
        if top:
            label = self.title_label
        here = crumbs + [(path, ("Title %s" % self.disp) if top else (n or tcase(h)))]
        rows, intro, leaves, subs = [], [], [], []
        for c in self.children(e):
            cid = self.ident(c)
            if c.tag in LEAF_TAGS and cid in self.reg:
                leaves.append(c)
                cn, chd = self._label(c)
                gone = c.get("status") in ("repealed", "omitted", "transferred") or chd.startswith("[")
                rows.append(("item", self.reg[cid], cn.rstrip("."), chd, gone))
            elif c.tag in CONTAINER_TAGS and cid in self.reg:
                subs.append(c)
                cn, chd = self._label(c)
                rows.append(("item", self.reg[cid], cn, tcase(chd), False))
            elif c.tag in (U + "notes", U + "note"):
                intro.append(self.render(c, path, ident))
        body = "<h1>%s</h1>" % esc(label)
        if not top:
            body += '<p class="cite">%s U.S. Code</p>' % esc(self.disp)
        body += toc_list(path, rows) + "".join(intro)
        yield Page(path, "%s %s" % (self.cite, label) if not top else "US Code " + label, wrap(path, label, crumbs, body))
        for i, s in enumerate(leaves):
            yield self._section(s, here, leaves[i - 1] if i else None, leaves[i + 1] if i + 1 < len(leaves) else None)
        for c in subs:
            yield from self._struct(c, here)

    def _section(self, s, crumbs, prev, nxt):
        ident = self.ident(s)
        path = self.reg[ident]
        n, h = self._label(s)
        if n.startswith("§") or s.tag == U + "section":
            num = n.replace("§", "").strip().rstrip(".")
            short, h1 = "§ " + num, "§ %s. %s" % (num, h)
        else:                                                # Rule 12, Reorg. Plan No. 3 of 1970 ...
            num = n.rstrip(".")
            short, h1 = num, ("%s. %s" % (num, h)) if h else num
        title = "%s %s — %s" % (self.cite, short, h) if h else "%s %s" % (self.cite, short)
        out = ['<div class="sec">']
        for c in s:
            if not isinstance(c.tag, str) or c.tag in (U + "num", U + "heading", U + "notes"):
                continue
            self._render(c, out, path, ident, 0)
        out.append("</div>")
        for c in s.findall(U + "notes"):
            self._render(c, out, path, ident, 0)
        pn = lambda x: (self.reg[self.ident(x)], self._label(x)[0].rstrip(".")) if x is not None else None
        body = ('<h1>%s</h1><p class="cite">%s U.S. Code %s</p>' % (esc(h1), esc(self.disp), esc(short))
                + "".join(out) + prevnext(path, pn(prev), pn(nxt)))
        return Page(path, title, wrap(path, title, crumbs, body))


# ================================================================================================ CFR
CFR_E = {"01": "b", "02": "b", "03": "i", "04": "i", "05": "i", "51": "sub", "52": "sub", "53": "sup", "54": "sub"}


class CFR:
    def __init__(self, root, registry, usc_reg):
        self.root, self.reg, self.usc = root, registry, usc_reg
        self.tree = root.getroottree()
        idno = root.find(".//IDNO")
        self.t = clean(idno.text if idno is not None else "") or "?"
        self.base = "cfr/t%s" % self.t
        self.secs = {}          # section number -> path, for "§ 1.1" links inside this title

    # ---------- helpers
    def key(self, e):
        """Stable key for an element (lxml makes a new Python object each time, so id() won't do)."""
        return self.tree.getpath(e)        # not NODE: the source repeats NODE values for some reprinted sections

    def head(self, e):
        h = e.find("HEAD")
        return clean("".join(h.itertext())) if h is not None else ""

    def sec_num(self, e):
        n = clean(e.get("N") or "")
        return re.sub(r"^§+\s*", "", n)

    def collect(self):
        used = set()
        for e in self.root.iter("DIV3", "DIV4", "DIV5", "DIV8", "DIV9"):
            path = self._path(e)
            if path in used and e.tag != "DIV3":      # chapters split across volumes are merged; anything else
                k = 2                                  # repeated (a subchapter split across volumes, a section number
                while "%s-%d" % (path, k) in used:     # printed twice) gets its own page
                    k += 1
                path = "%s-%d" % (path, k)
            used.add(path)
            self.reg[self.key(e)] = path
            if e.tag == "DIV8":
                self.secs.setdefault(self.sec_num(e), self.reg[self.key(e)])

    def _path(self, e):
        n = slug(clean(e.get("N") or ""))
        if e.tag == "DIV3":
            return "%s/ch-%s" % (self.base, n)
        if e.tag == "DIV4":
            ch = e.getparent()
            return "%s/ch-%s/sc-%s" % (self.base, slug(clean(ch.get("N") or "")) if ch.tag == "DIV3" else "x", n)
        if e.tag == "DIV5":
            return "%s/pt-%s" % (self.base, n)
        if e.tag == "DIV8":
            return "%s/s-%s" % (self.base, slug(self.sec_num(e)))
        if e.tag == "DIV9":
            part = e
            while part is not None and part.tag != "DIV5":
                part = part.getparent()
            pn = slug(clean(part.get("N") or "")) if part is not None else "x"
            if n == "x":                               # appendix or exhibit with no number: name it from its heading
                n = slug(self.head(e))[:60] or "x"
            return "%s/pt-%s/app-%s" % (self.base, pn, n)
        return None

    def autolink(self, text, src):
        """Escape text and link '§ 1.1' to this title's sections and '7 U.S.C. 2131' to the US Code."""
        out, pos = [], 0
        pat = re.compile(r"(§§?\s?)(\d+\.\d+[a-z]?)|\b(\d{1,2})\s+U\.\s?S\.\s?C\.\s+(\d+[a-z]?)")
        for m in pat.finditer(text):
            out.append(esc(text[pos:m.start()]))
            target = None
            if m.group(2) and m.group(2) in self.secs:
                target = self.secs[m.group(2)]
            elif m.group(3):
                target = self.usc.get("/us/usc/t%s/s%s" % (m.group(3), m.group(4)))
            out.append('<a href="%s">%s</a>' % (attr(rel(src, target)), esc(m.group(0))) if target else esc(m.group(0)))
            pos = m.end()
        out.append(esc(text[pos:]))
        return "".join(out)

    # ---------- content
    def render(self, e, src):
        out = []
        self._kids(e, out, src)
        return "".join(out)

    def _kids(self, e, out, src):
        if e.text:
            out.append(self.autolink(e.text, src))
        for c in e:
            self._render(c, out, src)
            if c.tail:
                out.append(self.autolink(c.tail, src))

    def _wrap(self, open_, close, e, out, src):
        out.append(open_)
        self._kids(e, out, src)
        out.append(close)

    def _render(self, e, out, src):
        if not isinstance(e.tag, str):
            return
        t = e.tag
        if t in ("HEAD",) or t.startswith("DIV"):
            return                                   # headings and sub-divisions are handled by the page builder
        if t in ("P", "FP", "FP-1", "FP-2", "FP-DASH", "FRP", "PSPACE"):
            cls = {"FP-1": ' style="margin-left:1.5em"', "FP-2": ' style="margin-left:3em"'}.get(t, "")
            self._wrap("<p%s>" % cls, "</p>", e, out, src)
        elif t in ("HD1", "HD2", "HD3", "HED"):
            tag = {"HD1": "h3", "HD2": "h4", "HD3": "h4", "HED": "b"}[t]
            self._wrap("<%s>" % tag, "</%s> " % tag, e, out, src)
        elif t in ("I",):
            self._wrap("<i>", "</i>", e, out, src)
        elif t in ("B",):
            self._wrap("<b>", "</b>", e, out, src)
        elif t in ("SU", "sup", "FTREF"):
            self._wrap("<sup>", "</sup>", e, out, src)
        elif t in ("sub",):
            self._wrap("<sub>", "</sub>", e, out, src)
        elif t == "E":
            tag = CFR_E.get(e.get("T") or "", "span")
            self._wrap("<%s>" % tag, "</%s>" % tag, e, out, src)
        elif t in ("br", "BR"):
            out.append("<br>")
        elif t == "img":
            out.append('<span class="fig">[Figure not included in this offline copy]</span>')
        elif t in ("EXTRACT", "EXAMPLE"):
            self._wrap('<div class="quoted">', "</div>", e, out, src)
        elif t in ("NOTE", "EDNOTE", "FTNT"):
            self._wrap('<div class="note">', "</div>", e, out, src)
        elif t == "CITA":
            self._wrap('<p class="cita">', "</p>", e, out, src)
        elif t in ("AUTH", "SOURCE", "SECAUTH", "APPRO"):
            self._wrap('<div class="auth">', "</div>", e, out, src)
        elif t in ("TABLE",):
            self._wrap("<table>", "</table>", e, out, src)
        elif t in ("TR",):
            self._wrap("<tr>", "</tr>", e, out, src)
        elif t in ("TD", "TH"):
            span = "".join(' %s="%s"' % (k.lower(), attr(v)) for k, v in e.attrib.items() if k.lower() in ("colspan", "rowspan"))
            self._wrap("<%s%s>" % (t.lower(), span), "</%s>" % t.lower(), e, out, src)
        elif t in ("GPOTABLE",):
            self._wrap('<div class="tbl">', "</div>", e, out, src)
        else:
            self._kids(e, out, src)

    # ---------- pages
    def pages(self):
        name = CFR_NAMES.get(self.t, "")
        tpath = self.base
        label = "Title %s — %s" % (self.t, name) if name else "Title %s" % self.t
        crumbs0 = [("index", "US Code and CFR")]
        here = crumbs0 + [(tpath, "%s CFR" % self.t)]
        # chapters can span volumes (DIV1): merge them by chapter number
        chapters, order = {}, []
        for ch in self.root.iter("DIV3"):
            k = clean(ch.get("N") or "")
            if k not in chapters:
                chapters[k] = []
                order.append(k)
            chapters[k].append(ch)
        rows = []
        for k in order:
            rows.append(("item", self.reg[self.key(chapters[k][0])], "Chapter %s" % k,
                         tcase(re.sub(r"^\s*CHAPTER\s+\S+\s*[—-]\s*", "", self.head(chapters[k][0]))), False))
        amd = clean(self.root.findtext(".//AMDDATE") or "")
        body = "<h1>%s CFR %s</h1>%s" % (esc(self.t), esc("— " + name if name else ""),
                                        ('<p class="cite">Code of Federal Regulations, current as of %s</p>' % esc(amd)) if amd else "")
        yield Page(tpath, "%s CFR %s" % (self.t, label), wrap(tpath, label, crumbs0, body + toc_list(tpath, rows)))
        for k in order:
            yield from self._container(chapters[k], here, "Chapter %s" % k)

    def _container(self, els, crumbs, short):
        """A chapter or subchapter page (els: the same chapter from several volumes)."""
        first = els[0]
        path = self.reg[self.key(first)]
        here = crumbs + [(path, short)]
        rows, subs, parts = [], [], []
        for e in els:
            for c in e:
                if c.tag == "DIV4":
                    subs.append(c)
                    rows.append(("item", self.reg[self.key(c)], "Subchapter %s" % clean(c.get("N") or ""),
                                 tcase(re.sub(r"^\s*SUBCHAPTER\s+\S+\s*[—-]\s*", "", self.head(c))), False))
                elif c.tag == "DIV5":
                    parts.append(c)
                    rows.append(("item", self.reg[self.key(c)], "Part %s" % clean(c.get("N") or ""), self._part_title(c), False))
        label = self.head(first)
        label = tcase(label)
        yield Page(path, "%s CFR %s" % (self.t, label), wrap(path, label, crumbs,
                   "<h1>%s</h1>" % esc(label) + toc_list(path, rows)))
        for s in subs:
            yield from self._container([s], here, "Subchapter %s" % clean(s.get("N") or ""))
        for p in parts:
            yield from self._part(p, here)

    def _part_title(self, p):
        return tcase(re.sub(r"^\s*PART\s+\S+\s*[—-]\s*", "", self.head(p)).strip())

    def _part(self, p, crumbs):
        path = self.reg[self.key(p)]
        n = clean(p.get("N") or "")
        label = "Part %s — %s" % (n, self._part_title(p))
        here = crumbs + [(path, "Part %s" % n)]
        rows, secs, intro = [], [], []
        def walk(e):
            for c in e:
                if not isinstance(c.tag, str):
                    continue
                if c.tag in ("DIV6", "DIV7"):
                    rows.append(("grp", None, "", self.head(c), False))
                    walk(c)
                elif c.tag in ("DIV8", "DIV9"):
                    secs.append(c)
                    head = self.head(c)
                    num = self.sec_num(c) if c.tag == "DIV8" else ""
                    t = re.sub(r"^§+\s*[\d.]+[a-z]?(\s*[-–]\s*[\d.]+[a-z]?)?\s*", "", head) if num else head
                    rows.append(("item", self.reg[self.key(c)], ("§ " + num) if num else "", t, "[Reserved]" in head))
                elif c.tag in ("AUTH", "SOURCE", "EDNOTE", "NOTE"):
                    intro.append(self.render_block(c, path))
        walk(p)
        body = "<h1>%s</h1><p class=\"cite\">%s CFR Part %s</p>%s%s" % (
            esc(label), esc(self.t), esc(n), "".join(intro), toc_list(path, rows))
        yield Page(path, "%s CFR Part %s — %s" % (self.t, n, self._part_title(p)), wrap(path, label, crumbs, body))
        for i, s in enumerate(secs):
            yield self._section(s, here, secs[i - 1] if i else None, secs[i + 1] if i + 1 < len(secs) else None)

    def render_block(self, e, src):
        out = []
        self._render(e, out, src)
        return "".join(out)

    def _section(self, s, crumbs, prev, nxt):
        path = self.reg[self.key(s)]
        head = self.head(s)
        num = self.sec_num(s) if s.tag == "DIV8" else ""
        if num:
            t = re.sub(r"^§+\s*[\d.]+[a-z]?(\s*[-–]\s*[\d.]+[a-z]?)?\s*", "", head)
            title = "%s CFR § %s — %s" % (self.t, num, t)
            h1 = "§ %s %s" % (num, t)
            cite = "%s CFR &sect; %s" % (esc(self.t), esc(num))
        else:
            title = "%s CFR %s" % (self.t, head)
            h1, cite = head, "%s CFR" % esc(self.t)
        body_parts = []
        for c in s:
            if isinstance(c.tag, str) and c.tag != "HEAD":
                body_parts.append(self.render_block(c, path))
        pn = lambda x: (self.reg[self.key(x)], ("§ " + self.sec_num(x)) if x.tag == "DIV8" else "Appendix") if x is not None else None
        body = '<h1>%s</h1><p class="cite">%s</p><div class="sec">%s</div>%s' % (
            esc(h1), cite, "".join(body_parts), prevnext(path, pn(prev), pn(nxt)))
        return Page(path, title, wrap(path, title, crumbs, body))


# ================================================================================================ build
def load_usc(sources):
    """sources: list of (name, bytes-or-path). Returns parsed roots in title order."""
    roots = []
    parser = etree.XMLParser(huge_tree=True, remove_comments=True)
    for name, data in sources:
        root = etree.fromstring(data, parser) if isinstance(data, bytes) else etree.parse(data, parser).getroot()
        roots.append((name, root))
    return roots


def title_key(name):
    m = re.search(r"(\d+)([A-Za-z]?)", os.path.basename(name).replace("usc", ""))
    return (int(m.group(1)), m.group(2).lower()) if m else (999, name)


def index_page(usc_titles, cfr_titles, stamp):
    path = "index"
    u = toc_list(path, [("item", p, "Title %s" % n, lab, False) for n, p, lab in usc_titles])
    c = toc_list(path, [("item", p, "Title %s" % n, lab, False) for n, p, lab in cfr_titles])
    body = ('<h1>US Code and Code of Federal Regulations</h1>'
            '<p class="hint">Search with the box at the top of Kiwix: try a phrase such as <i>migratory bird</i>, '
            '<i>pesticide</i> or <i>commercial driver</i>. Every section is its own page. %s</p>'
            '<div class="cols"><div><h2>United States Code</h2>%s</div><div><h2>Code of Federal Regulations</h2>%s'
            '<p class="hint">Only these CFR titles are in the library.</p></div></div>') % (esc(stamp), u, c)
    return Page(path, "US Code and CFR", wrap(path, "US Code and Code of Federal Regulations", [], body))


def build(a, sink):
    t0 = time.time()
    usc_reg, n = {}, 0
    # ---- US Code
    if a.usc:
        usc_src = [(f, f) for f in a.usc]
    else:
        zips = sorted(glob.glob(a.usc_zip))
        if not zips:
            sys.exit("STOP: no US Code zip matching %s" % a.usc_zip)
        z = zipfile.ZipFile(zips[-1])
        names = sorted((n_ for n_ in z.namelist() if re.search(r"usc\d+[A-Za-z]?\.xml$", n_)), key=title_key)
        if a.test:
            names = [x for x in names if os.path.basename(x) in ("usc04.xml", "usc16.xml")]
        usc_src = [(x, z) for x in names]
    print("== US Code: %d title files" % len(usc_src), flush=True)
    # pass 1: register every page identifier (needs all titles, for cross-title links)
    for name, src in usc_src:
        root = (etree.fromstring(src.read(name), etree.XMLParser(huge_tree=True)) if isinstance(src, zipfile.ZipFile)
                else etree.parse(src, etree.XMLParser(huge_tree=True)).getroot())
        USC(root, usc_reg).collect()
        del root
    print("  %d US Code pages to write" % len(usc_reg), flush=True)
    usc_titles, release = [], ""
    for name, src in usc_src:
        root = (etree.fromstring(src.read(name), etree.XMLParser(huge_tree=True)) if isinstance(src, zipfile.ZipFile)
                else etree.parse(src, etree.XMLParser(huge_tree=True)).getroot())
        doc = USC(root, usc_reg)
        doc.collect()                 # again: settles the same page names for repeated identifiers as pass 1
        k = 0
        for page in doc.pages():
            sink.add(page)
            k += 1
        n += k
        release = getattr(doc, "release", "") or release
        usc_titles.append((doc.disp, usc_page_path(doc.ident(doc.top)), doc.title_label.split("—", 1)[-1].strip()))
        print("  US Code title %-11s %6d pages   (%s)" % (doc.disp, k, doc.title_label.split("—", 1)[-1].strip()[:50]), flush=True)
        del root, doc
    # ---- CFR
    cfr_files = a.cfr if isinstance(a.cfr, list) else sorted(glob.glob(a.cfr), key=title_key)
    if a.test and not isinstance(a.cfr, list):
        cfr_files = [f for f in cfr_files if f.endswith("title9.xml")]
    print("== CFR: %d title files" % len(cfr_files), flush=True)
    cfr_titles = []
    for f in sorted(cfr_files, key=lambda x: int(re.search(r"title(\d+)", x).group(1)) if re.search(r"title(\d+)", x) else 0):
        root = etree.parse(f, etree.XMLParser(huge_tree=True)).getroot()
        doc = CFR(root, {}, usc_reg)
        doc.collect()
        k = 0
        for page in doc.pages():
            sink.add(page)
            k += 1
        n += k
        cfr_titles.append((doc.t, doc.base, CFR_NAMES.get(doc.t, "")))
        print("  CFR title %-4s %6d pages" % (doc.t, k), flush=True)
        del root, doc
    m = re.search(r"@([\d-]+)", release)
    stamp = ("The US Code is current through Public Law %s. " % m.group(1) if m else "") + \
            "Each CFR title shows the date it is current to on its title page."
    sink.add(index_page(usc_titles, cfr_titles, stamp))
    sink.css(CSS)
    print("== %d pages in %.1f min" % (n + 1, (time.time() - t0) / 60), flush=True)
    return n + 1


class DirSink:
    def __init__(self, out):
        self.out = out

    def add(self, page):
        p = os.path.join(self.out, page.path) + ".page"     # ".page": a path can be both a page and a folder
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(page.body)

    def css(self, text):
        open(os.path.join(self.out, "law.css.page"), "w").write(text)


def png_icon():
    """A 48x48 amber section-sign-like square, as PNG bytes (no image library needed)."""
    w = h = 48
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            edge = x < 3 or y < 3 or x > 44 or y > 44
            bar = 14 <= x <= 33 and (12 <= y <= 15 or 22 <= y <= 25 or 32 <= y <= 35)
            row += bytes((240, 169, 59, 255) if edge or bar else (30, 31, 30, 255))
        rows.append(bytes(row))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


class ZimSink:
    def __init__(self, out):
        from libzim.writer import Creator, Item, StringProvider, Hint
        class It(Item):
            def __init__(self, path, title, mime, content, front=False):
                super().__init__()
                self.p, self.t, self.m, self.c, self.f = path, title, mime, content, front
            def get_path(self): return self.p
            def get_title(self): return self.t
            def get_mimetype(self): return self.m
            def get_contentprovider(self): return StringProvider(self.c)
            def get_hints(self): return {Hint.FRONT_ARTICLE: self.f}
        self.It = It
        self.seen, self.dupes = set(), 0
        self.creator = Creator(out).config_indexing(True, "eng").config_nbworkers(max(2, (os.cpu_count() or 4) // 4))
        self.c = self.creator.__enter__()
        self.c.set_mainpath("index")
        try:
            self.c.add_illustration(size=48, content=png_icon())
        except TypeError:
            self.c.add_metadata("Illustration_48x48@1", png_icon(), mimetype="image/png")
        today = datetime.date.today().isoformat()
        for k, v in [("Name", "uslaw_en_all"), ("Title", "US Code and CFR"), ("Language", "eng"),
                     ("Creator", "Office of the Law Revision Counsel; Office of the Federal Register"),
                     ("Publisher", "Alexandria library"), ("Date", today), ("Tags", "law;_category:other"),
                     ("Description", "The United States Code and selected titles of the Code of Federal Regulations"),
                     ("LongDescription", "Every section of the US Code (all titles) and of the library's CFR titles, "
                      "one page per section, with cross-references linked and statutory notes folded away.")]:
            self.c.add_metadata(k, v)

    def add(self, page):
        if page.path in self.seen:          # libzim refuses a second item at the same path
            self.dupes += 1
            if self.dupes <= 10:
                print("  skipped a second page at %s (%s)" % (page.path, page.title[:60]))
            return
        self.seen.add(page.path)
        self.c.add_item(self.It(page.path, page.title, "text/html", page.body, front=page.front))

    def css(self, text):
        self.c.add_item(self.It("law.css", "law.css", "text/css", text))

    def close(self):
        self.creator.__exit__(None, None, None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "html"])
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--usc", nargs="*", help="US Code XML files instead of the zip")
    ap.add_argument("--usc-zip", default=os.path.join(STAGING, "xml_uscAll@*.zip"))
    ap.add_argument("--cfr", nargs="*", default=None, help="CFR XML files (default: reference/ECFR-title*.xml)")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cfr is None:
        a.cfr = os.path.join(STAGING, "ECFR-title*.xml")
    if a.cmd == "html":
        out = a.out or "law-html"
        os.makedirs(out, exist_ok=True)
        build(a, DirSink(out))
        print("HTML pages in %s (open %s/index)" % (out, out))
        return
    out = a.out or ("uslaw-test.zim" if a.test else os.path.join(STAGING, "uslaw_en_all_%s.zim" % datetime.date.today().strftime("%Y-%m")))
    for leftover in (out, out + ".tmp"):
        if os.path.exists(leftover):
            sys.exit("STOP: %s already exists - move or remove it first" % leftover)
    sink = ZimSink(out)
    n = build(a, sink)
    print("== writing the ZIM and its search index (several minutes, no progress lines)...", flush=True)
    sink.close()
    print("done: %d pages -> %s (%.0f MB)" % (n, out, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    main()
