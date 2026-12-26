#!/usr/bin/env python3
"""Turn caselaw.sqlite (from caselaw_extract.py) into one searchable Kiwix book.

One page per case: the court's opinions in full (majority, concurrences, dissents), every citation to another
case in the library turned into a link, and a "Cited by" list of the library's later cases that cite it.
Index pages by court and year, by reporter volume (347 U.S., 120 Wash. 2d ...), and each court's most-cited cases.
Every case page says plainly that this is a research copy and can't show whether a case was later overruled.

  python3 caselaw_zim.py build --test            # 300 most-cited cases per court -> caselaw-test.zim (minutes)
  python3 caselaw_zim.py build                   # everything -> staging/reference/caselaw/caselaw_en_wa-scotus-ca9_2026-09.zim
  python3 caselaw_zim.py html --test --out DIR   # plain files instead, for checking

Needs libzim (pip install libzim), as for law_zim.py. The full build writes a few hundred thousand pages and then
the search index, which takes a long time with no progress lines: an hour or more.
"""
import argparse, datetime, html, os, posixpath, re, sqlite3, struct, sys, time, zlib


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

WORK = os.environ.get("CASELAW_WORK", _ALX_WORKBENCH + "/work/caselaw")
DB = os.path.join(WORK, "caselaw.sqlite")
STAGING = _ALX_STAGING + "/reference/caselaw"
SNAP = "2026-09-30"
SNAP_TEXT = "September 30, 2026"
ZIM_NAME = "caselaw_en_wa-scotus-ca9"

esc = lambda s: html.escape(s or "", quote=False)
attr = lambda s: html.escape(s or "", quote=True)

# id: (name, short label used in lists)
COURTS = {
    "scotus": ("US Supreme Court", "U.S. Sup. Ct."),
    "wash": ("Washington Supreme Court", "Wash. Sup. Ct."),
    "washctapp": ("Washington Court of Appeals", "Wash. Ct. App."),
    "washterr": ("Washington Territory Supreme Court", "Wash. Terr."),
    "ca9": ("Ninth Circuit Court of Appeals", "9th Cir."),
    "wawd": ("US District Court, Western District of Washington", "W.D. Wash."),
    "waed": ("US District Court, Eastern District of Washington", "E.D. Wash."),
    "washd": ("US District Court, District of Washington (to 1905)", "D. Wash."),
    "circtdwa": ("US Circuit Court, District of Washington (to 1905)", "C.C.D. Wash."),
    "circtwdwa": ("US Circuit Court, Western District of Washington (1905-1911)", "C.C.W.D. Wash."),
    "circtedwa": ("US Circuit Court, Eastern District of Washington (1905-1911)", "C.C.E.D. Wash."),
    "washag": ("Washington Attorney General opinions", "Wash. AGO"),
}
GROUPS = [("US Supreme Court", ["scotus"]),
          ("Washington state courts", ["wash", "washctapp", "washterr"]),
          ("Federal courts for Washington", ["ca9", "wawd", "waed", "washd", "circtdwa", "circtwdwa", "circtedwa"]),
          ("Not court decisions", ["washag"])]
NOT_COURTS = {"washag"}
ORDER = [c for _, cs in GROUPS for c in cs]

# CourtListener citation types: 1 federal, 2 state, 3 regional, 4 specialty, 5 early SCOTUS, 6 Lexis, 7 West, 8 neutral, 9 journal
TYPE_RANK = {1: 0, 2: 0, 5: 1, 8: 2, 3: 3, 7: 4, 4: 5, 6: 6, 9: 7}
VOLUME_TYPES = {1, 2, 5}
# other spellings courts use for a reporter in running text (Washington cites its own reports as Wn.2d, Wn. App.)
ALIASES = {"Wash.": ["Wn."], "Wash. 2d": ["Wn.2d", "Wn. 2d"], "Wash. 3d": ["Wn.3d", "Wn. 3d"],
           "Wash. App.": ["Wn. App."], "Wash. App. 2d": ["Wn. App. 2d"], "Wash. Terr.": ["Wn. Terr."]}            # reporters that get volume-by-volume index pages

OP_TYPES = {"010combined": "Opinion", "015unamimous": "Unanimous opinion", "020lead": "Opinion of the court",
            "025plurality": "Plurality opinion", "030concurrence": "Concurrence",
            "035concurrenceinpart": "Concurring in part, dissenting in part", "040dissent": "Dissent",
            "050addendum": "Addendum", "060remittitur": "Remittitur", "070rehearing": "On rehearing",
            "080onthemerits": "On the merits", "090onmotiontostrike": "On motion to strike",
            "100trialcourt": "Trial court opinion"}
# one-line orders left out of the book (see Library.drop_orders); --keep-orders keeps everything
ORDER_RE = re.compile(r"\b(denied|granted|dismissed|affirmed|vacated|remanded|reversed|withdrawn|stricken)\b", re.I)
ORDER_MAX_CHARS = 1500
ORDER_MAX_CITES = 5
MONTHS = "January February March April May June July August September October November December".split()

CSS = """
:root{--bg:#fbfaf7;--ink:#1f1d1a;--dim:#6c675f;--line:#e2ddd3;--acc:#7a3e12;--warn:#f4ead8;--warnline:#d9b77a;--chip:#efe9de}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--ink:#e7e3da;--dim:#9c968c;--line:#2f2e2b;--acc:#e9a76a;--warn:#2a2318;--warnline:#7a5d2c;--chip:#23221f}}
html,body{margin:0;background:var(--bg);color:var(--ink)}
body{font:17px/1.62 Georgia,"Times New Roman",serif;max-width:46em;margin:0 auto;padding:16px 18px 60px}
a{color:var(--acc)} nav.crumbs{font:13px/1.5 system-ui,sans-serif;color:var(--dim);margin-bottom:10px}
nav.crumbs a{color:var(--dim)}
h1{font-size:1.5em;line-height:1.25;margin:.2em 0 .35em;text-wrap:balance}
h2{font-size:1.15em;margin:1.6em 0 .5em;padding-top:.6em;border-top:1px solid var(--line)}
h3{font-size:1em;margin:1.2em 0 .3em}
.cites{font:15px system-ui,sans-serif;margin:0 0 .8em;color:var(--ink)} .cites span{white-space:nowrap}
.cites span+span:before{content:" \\00b7  ";color:var(--dim)}
dl.facts{display:grid;grid-template-columns:max-content 1fr;gap:.15em 1em;font:14px/1.5 system-ui,sans-serif;margin:0 0 1em}
dl.facts dt{color:var(--dim)} dl.facts dd{margin:0}
.warn{font:14px/1.45 system-ui,sans-serif;background:var(--warn);border-left:3px solid var(--warnline);padding:.55em .8em;margin:1em 0 1.4em}
.hint{font:14px/1.5 system-ui,sans-serif;color:var(--dim)}
details.syl{font-size:.95em;margin:.8em 0;border:1px solid var(--line);border-radius:4px;padding:.4em .8em}
details.syl summary{font:600 14px system-ui,sans-serif;cursor:pointer;color:var(--dim)}
section.op{margin-top:1.2em} .who{font:14px system-ui,sans-serif;color:var(--dim);margin:-.3em 0 .8em}
pre.plain{white-space:pre-wrap;font:15px/1.55 Georgia,serif;margin:0}
p{margin:.55em 0} blockquote{margin:.6em 0 .6em 1.2em;padding-left:.8em;border-left:3px solid var(--line)}
table{border-collapse:collapse;font-size:.9em} td,th{border:1px solid var(--line);padding:2px 6px;vertical-align:top}
opinion,casebody,author,footnote,parties,docketnumber,court,decisiondate,attorneys,judges,disposition{display:block}
author{font-style:italic;margin:.6em 0} footnote{font-size:.88em;margin:.5em 0;padding-left:.8em;border-left:2px solid var(--line)}
footnotemark,.footnote_reference{font-size:.75em;vertical-align:super}
page-number,.page-number,.star-pagination{font:12px system-ui,sans-serif;color:var(--dim)}
headnotes,summary,syllabus,headmatter{display:none}
ul.cases{list-style:none;padding:0;margin:.4em 0}
ul.cases li{padding:.38em 0;border-bottom:1px solid var(--line);font-size:16px}
ul.cases .ct,ul.cases .dt,ul.cases .cr{font:13px system-ui,sans-serif;color:var(--dim);margin-left:.5em;white-space:nowrap}
.years{display:grid;grid-template-columns:4.2em 1fr;gap:.25em .8em;font:14px system-ui,sans-serif;margin:.5em 0}
.years b{color:var(--dim);font-weight:600} .years span a{display:inline-block;min-width:3.2em;padding:.1em 0}
.vols{display:flex;flex-wrap:wrap;gap:.3em;font:14px system-ui,sans-serif}
.vols a{display:inline-block;min-width:2.6em;text-align:center;padding:.15em .3em;background:var(--chip);border-radius:3px;text-decoration:none}
ul.toc{list-style:none;padding:0;margin:.4em 0} ul.toc li{padding:.45em 0;border-bottom:1px solid var(--line)}
ul.toc .n{font:13px system-ui,sans-serif;color:var(--dim);margin-left:.5em}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(17em,1fr));gap:0 2.5em}
"""


# ------------------------------------------------------------------------------------------------ helpers
def rel(src, dst):
    frag = ""
    if "#" in dst:
        dst, frag = dst.split("#", 1)
        frag = "#" + frag
    if dst == src:
        return frag or "#"
    # go via the target's folder, so a link to a page that is also a "folder" (court/wash from court/wash/1990)
    # comes out as ../wash, never as "." (which Kiwix would read as court/wash/)
    up = posixpath.relpath(posixpath.dirname(dst) or ".", posixpath.dirname(src) or ".")
    out = posixpath.basename(dst) if up == "." else posixpath.join(up, posixpath.basename(dst))
    return out + frag


def wrap(path, title, crumbs, body):
    cr = " &rsaquo; ".join('<a href="%s">%s</a>' % (attr(rel(path, p)), esc(t)) for p, t in crumbs)
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><link rel="stylesheet" href="%s"></head><body>%s%s</body></html>') % (
        esc(title), attr(rel(path, "caselaw.css")), ('<nav class="crumbs">%s</nav>' % cr) if cr else "", body)


def nice_date(d):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", d or "")
    if not m:
        return d or "Undated"
    y, mo, da = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return "%s %d, %d" % (MONTHS[mo - 1], da, y) if 1 <= mo <= 12 else str(y)


def short_date(d):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", d or "")
    return "%s %d" % (MONTHS[int(m.group(2)) - 1][:3], int(m.group(3))) if m and 1 <= int(m.group(2)) <= 12 else ""


def rslug(rep):
    return re.sub(r"[^a-z0-9]+", "-", rep.lower()).strip("-") or "x"


def rnorm(rep):
    return re.sub(r"\s+", "", rep).lower()


def page_key(p):
    m = re.match(r"\d+", p or "")
    return (int(m.group(0)) if m else 10 ** 9, p or "")


class Page:
    __slots__ = ("path", "title", "body", "front")

    def __init__(self, path, title, body, front=False):
        self.path, self.title, self.body, self.front = path, title, body, front


# ------------------------------------------------------------------------------------------------ library data
class Library:
    def __init__(self, db, test, keep_orders=False):
        self.db = db
        self.courts = [c for c in ORDER if db.execute("SELECT 1 FROM clusters WHERE court=? LIMIT 1", (c,)).fetchone()]
        extra = [r[0] for r in db.execute("SELECT DISTINCT court FROM clusters") if r[0] not in ORDER]
        self.courts += extra
        names = {r[0]: (r[2] or r[1] or r[0]) for r in db.execute("SELECT id, short_name, full_name FROM courts")}
        self.cname = {c: COURTS.get(c, (names.get(c, c), c))[0] for c in self.courts}
        self.cshort = {c: COURTS.get(c, (c, names.get(c, c)))[1] for c in self.courts}
        q = "SELECT id, court, date_filed, case_name, case_name_short, case_name_full, citation_count FROM clusters"
        rows = db.execute(q).fetchall()
        self.size = dict(db.execute("SELECT cluster_id, sum(length(body)) FROM opinions GROUP BY cluster_id"))
        self.dropped = {}
        if not keep_orders:
            rows = self.drop_orders(rows)
        if test:
            keep = []
            for c in self.courts:
                cs = sorted((r for r in rows if r[1] == c), key=lambda r: -(r[6] or 0))[:test]
                keep += cs
            rows = keep
        self.case = {}
        for cid, court, date, n1, n2, n3, cc in rows:
            name = (n1 or n3 or n2 or "Untitled case").strip()
            if len(name) > 220:
                name = name[:217].rstrip() + "..."
            self.case[cid] = (court, date or "", name, cc or 0)
        print("  %d cases" % len(self.case), flush=True)
        self.cites = {}
        for cl, vol, rep, page, typ in db.execute("SELECT cluster_id, volume, reporter, page, type FROM cites"):
            if cl in self.case and vol and rep and page:
                self.cites.setdefault(cl, []).append((TYPE_RANK.get(typ, 9), vol.strip(), rep.strip(), page.strip(), typ))
        for v in self.cites.values():
            v.sort(key=lambda x: (x[0], x[2], page_key(x[1])))
        self.merged, self.merged_from = {}, {}     # duplicate case -> the copy that is kept, and back
        self.merge_duplicates()
        # citation lookup for linking: (volume, reporter, page) -> case
        self.lookup, counts = {}, {}
        for cl, cs in self.cites.items():
            for _, vol, rep, page, _t in cs:
                self.lookup.setdefault((vol, rnorm(rep), page), cl)
                counts[rep] = counts.get(rep, 0) + 1
        reps = {r for r, n in counts.items() if n >= (1 if test else 20)}
        self.alias = {}
        for canon, alts in ALIASES.items():
            if canon in reps:
                for alt in alts:
                    self.alias[rnorm(alt)] = rnorm(canon)
                    reps.add(alt)
        reps = sorted(reps, key=len, reverse=True)
        self.cite_re = None
        if reps:
            alt = "|".join(r"\s*".join(re.escape(t).replace(r"\.", r"\.\s?") for t in r.split()) for r in reps)
            self.cite_re = re.compile(r"(?<![\w.])(\d{1,4})\s+(%s)\s+(\d{1,5})(?![\d])" % alt)
        self.op_cl = dict(db.execute("SELECT id, cluster_id FROM opinions"))
        self.citedby_n = {}
        for cited, n in db.execute("SELECT cited, count(*) FROM citedby GROUP BY cited"):
            cited = self.merged.get(cited, cited)
            if cited in self.case:
                self.citedby_n[cited] = self.citedby_n.get(cited, 0) + n
        print("  %d citations, %d reporters linked, %d cases cited by others in the library" % (
            sum(len(v) for v in self.cites.values()), len(reps), len(self.citedby_n)), flush=True)

    # ---------- clean-up of the source
    def drop_orders(self, rows):
        """Leave out one-line orders ('Certiorari denied.', 'Affirmed.'): 1900 or later, short, reading like an
        order, and cited fewer than ORDER_MAX_CITES times. Early reported cases are kept whatever their length."""
        keep, n = [], 0
        for r in rows:
            cid, court, date, cc = r[0], r[1], r[2] or "", r[6] or 0
            y = int(date[:4]) if date[:4].isdigit() else 0
            if (y and y < 1900) or cc >= ORDER_MAX_CITES or self.size.get(cid, 0) >= 1200:
                keep.append(r)
                continue
            text = " ".join(zlib.decompress(b).decode("utf-8", "replace") for (b,) in
                            self.db.execute("SELECT body FROM opinions WHERE cluster_id=?", (cid,)))
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()
            if len(text) < ORDER_MAX_CHARS and ORDER_RE.search(text):
                self.dropped[court] = self.dropped.get(court, 0) + 1
                n += 1
                if n % 50000 == 0:
                    print("  %s one-line orders left out so far" % "{:,}".format(n), flush=True)
                continue
            keep.append(r)
        if self.dropped:
            print("  one-line orders left out: %s" % ", ".join("%s %s" % (c, "{:,}".format(k)) for c, k in
                                                             sorted(self.dropped.items(), key=lambda x: -x[1])), flush=True)
        return keep

    def merge_duplicates(self):
        """The same case from two sources: same court, same official citation, same first word of the name.
        Keep the copy with more text; links to the other go to it."""
        groups = {}
        for cid, cs in self.cites.items():
            court = self.case[cid][0]
            for _, vol, rep, page, typ in cs:
                if typ in VOLUME_TYPES:
                    first = (re.findall(r"[a-z]+", self.case[cid][2].lower()) or [""])[0]
                    groups.setdefault((court, vol, rnorm(rep), page, first), set()).add(cid)
        n = 0
        for key, ids in groups.items():
            ids = [i for i in ids if i in self.case and i not in self.merged]
            if len(ids) < 2:
                continue
            ids.sort(key=lambda i: (-(self.size.get(i) or 0), i))
            for d in ids[1:]:
                self.merged[d] = ids[0]
                n += 1
        for d in self.merged:
            self.case.pop(d, None)
            self.cites.pop(d, None)
        if n:
            print("  %s duplicate copies merged" % "{:,}".format(n), flush=True)
        self.merged_from = {}
        for d, k in self.merged.items():
            self.merged_from.setdefault(k, []).append(d)

    def path(self, cid):
        cid = self.merged.get(cid, cid)
        return "case/%d" % cid

    def primary(self, cid):
        cs = self.cites.get(cid)
        return "%s %s %s" % (cs[0][1], cs[0][2], cs[0][3]) if cs else ""

    def title(self, cid):
        court, date, name, _ = self.case[cid]
        p, y = self.primary(cid), date[:4]
        return "%s%s%s" % (name, (", " + p) if p else "", (" (%s)" % y) if y else "")

    # ---------- link a citation in running text
    def autolink(self, text, src):
        if not self.cite_re or not any(ch.isdigit() for ch in text):
            return text
        out, pos = [], 0
        for m in self.cite_re.finditer(text):
            r = rnorm(m.group(2))
            cl = self.lookup.get((m.group(1), self.alias.get(r, r), m.group(3)))
            if cl is None or self.path(cl) == src:
                continue
            out.append(text[pos:m.start()])
            out.append('<a href="%s">%s</a>' % (attr(rel(src, self.path(cl))), m.group(0)))
            pos = m.end()
        if not out:
            return text
        out.append(text[pos:])
        return "".join(out)

    def resolve(self, href, data_id):
        m = re.match(r"(?:https?://(?:www\.)?courtlistener\.com)?/opinion/(\d+)/", href or "")
        if m:
            c = int(m.group(1))
            c = self.merged.get(c, c)
            if c in self.case:
                return self.path(c)
        if data_id and data_id.isdigit():
            cl = self.op_cl.get(int(data_id))
            cl = self.merged.get(cl, cl)
            if cl in self.case:
                return self.path(cl)
        return None


# ------------------------------------------------------------------------------------------------ opinion html
TAG = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<\?.*?\?>|<![^>]*>|"
                 r"<(/?)([a-zA-Z][\w:.-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.S)
ATTR = re.compile(r"([a-zA-Z_:][-\w:.]*)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
DROP_BLOCK = re.compile(r"<(script|style|head|noscript)\b.*?</\1\s*>", re.S | re.I)
DROP_TAGS = {"html", "body", "meta", "link", "title", "img", "input", "form", "button", "iframe", "object", "embed",
             "base", "svg", "video", "audio", "source", "picture"}
KEEP_ATTR = {"id", "name", "class", "colspan", "rowspan", "label", "type"}
VOID = {"br", "hr", "wbr", "col"}


def attrs_of(s):
    out = {}
    for k, v in ATTR.findall(s or ""):
        if v[:1] in "\"'":
            v = v[1:-1]
        out[k.lower()] = html.unescape(v)
    return out


def clean_html(raw, src, lib):
    raw = DROP_BLOCK.sub("", raw)
    out, pos, a_stack, span_ids, open_links = [], 0, [], [], 0
    for m in TAG.finditer(raw):
        text = raw[pos:m.start()]
        pos = m.end()
        if text:
            out.append(text if open_links else lib.autolink(text, src))
        if m.group(2) is None:
            continue                                   # comment, doctype, processing instruction
        closing, name, rest = m.group(1) == "/", m.group(2).lower(), m.group(3) or ""
        if name in DROP_TAGS:
            continue
        if name == "a":
            if closing:
                if a_stack and a_stack.pop():
                    out.append("</a>")
                    open_links -= 1
                continue
            at = attrs_of(rest)
            href = at.get("href", "")
            target = lib.resolve(href, span_ids[-1] if span_ids else None)
            ids = "".join(' %s="%s"' % (k, attr(at[k])) for k in ("id", "name") if at.get(k))
            if target:
                out.append('<a href="%s"%s>' % (attr(rel(src, target)), ids))
            elif href.startswith("#"):
                out.append('<a href="%s"%s>' % (attr(href), ids))
            elif ids:
                out.append("<a%s>" % ids)
            else:
                a_stack.append(False)
                continue
            a_stack.append(True)
            open_links += 1
            continue
        selfclose = rest.rstrip().endswith("/")
        if name == "span" and not selfclose:
            if closing:
                if span_ids:
                    span_ids.pop()
            else:
                span_ids.append(attrs_of(rest).get("data-id"))
        if closing:
            if name not in VOID:
                out.append("</%s>" % name)
            continue
        at = attrs_of(rest)
        keep = "".join(' %s="%s"' % (k, attr(v)) for k, v in at.items() if k in KEEP_ATTR)
        out.append("<%s%s%s>" % (name, keep, " /" if selfclose and name not in VOID else ""))
    tail = raw[pos:]
    if tail:
        out.append(tail if open_links else lib.autolink(tail, src))
    out.extend("</a>" for _ in range(open_links))
    return "".join(out)


def opinion_html(src_field, body, path, lib):
    if src_field == "plain_text":
        return '<pre class="plain">%s</pre>' % lib.autolink(esc(body), path)
    return clean_html(body, path, lib)


# ------------------------------------------------------------------------------------------------ pages
def case_list(src, lib, ids, show_court=False, show_date=True):
    out = ['<ul class="cases">']
    for cid in ids:
        court, date, name, _ = lib.case[cid]
        p = lib.primary(cid)
        bits = ""
        if p:
            bits += '<span class="ct">%s</span>' % esc(p)
        if show_court:
            bits += '<span class="cr">%s %s</span>' % (esc(lib.cshort[court]), esc(date[:4]))
        elif show_date:
            bits += '<span class="dt">%s</span>' % esc(short_date(date) or date[:4])
        out.append('<li><a href="%s">%s</a>%s</li>' % (attr(rel(src, lib.path(cid))), esc(name), bits))
    out.append("</ul>")
    return "".join(out)


def case_page(cid, lib):
    db = lib.db
    path = lib.path(cid)
    court, date, name, ccount = lib.case[cid]
    row = db.execute("SELECT c.judges, c.syllabus, c.disposition, d.docket_number, c.status FROM clusters c "
                     "LEFT JOIN dockets d ON d.id = c.docket_id WHERE c.id=?", (cid,)).fetchone()
    judges, syllabus, disposition, docket, status = row or ("", "", "", "", "")
    year = date[:4] or "undated"
    crumbs = [("index", "Case law"), ("court/" + court, lib.cname[court]), ("court/%s/%s" % (court, year), year)]
    o = ["<h1>%s</h1>" % esc(name)]
    cs = lib.cites.get(cid, [])
    if cs:
        o.append('<p class="cites">%s</p>' % "".join("<span>%s %s %s</span>" % (esc(v), esc(r), esc(p)) for _, v, r, p, _t in cs))
    facts = [("Court", '<a href="%s">%s</a>' % (attr(rel(path, "court/" + court)), esc(lib.cname[court]))),
             ("Decided", esc(nice_date(date)))]
    if docket:
        facts.append(("Docket", esc(docket)))
    if judges and judges.strip():
        facts.append(("Judges", esc(re.sub(r"\s+", " ", judges).strip()[:400])))
    if status and status != "Published":
        facts.append(("Status", esc(status)))
    o.append('<dl class="facts">%s</dl>' % "".join("<dt>%s</dt><dd>%s</dd>" % f for f in facts))
    if court in NOT_COURTS:
        o.append('<p class="warn">A formal opinion of the Washington Attorney General: the office&rsquo;s reading of the law, '
                 'given to a state or local official. Courts give it weight but are not bound by it, and a later court '
                 'decision or change in the statute can make it out of date. <a href="%s">What to check</a></p>'
                 % attr(rel(path, "about#check")))
    else:
        o.append('<p class="warn">Research copy from CourtListener, %s. It can&rsquo;t show whether this case was later '
                 'overruled or limited. <a href="%s">What to check</a></p>' % (SNAP_TEXT, attr(rel(path, "about#check"))))
    if syllabus and syllabus.strip() and court == "scotus":
        o.append('<details class="syl"><summary>Syllabus (prepared by the Reporter of Decisions; not part of the '
                 'opinion)</summary>%s</details>' % clean_html(syllabus, path, lib))
    ops = db.execute("SELECT id, type, author_str, per_curiam, joined_by_str, src, body FROM opinions WHERE cluster_id=? "
                     "ORDER BY type, id", (cid,)).fetchall()
    multi = len(ops) > 1
    for oid, typ, author, pc, joined, src_field, body in ops:
        text = zlib.decompress(body).decode("utf-8", "replace")
        label = OP_TYPES.get(typ, (typ or "Opinion").lstrip("0123456789").capitalize() or "Opinion")
        who = "Per curiam" if pc else (author or "").strip()
        o.append('<section class="op" id="op%d">' % oid)
        if multi or who:
            o.append("<h2>%s</h2>" % esc(label))
            line = who + ((", joined by " + joined.strip()) if joined and joined.strip() else "")
            if line:
                o.append('<p class="who">%s</p>' % esc(line))
        o.append(opinion_html(src_field, text, path, lib))
        o.append("</section>")
    if not ops:
        o.append('<p class="hint">CourtListener has no text for this case.</p>')
    if disposition and disposition.strip() and len(disposition) < 2000:
        o.append('<p class="hint">Disposition: %s</p>' % esc(disposition.strip()))
    cited_ids = [cid] + [d for d in lib.merged_from.get(cid, ())]
    citing = set()
    for c0 in cited_ids:
        for (r,) in db.execute("SELECT citing FROM citedby WHERE cited=?", (c0,)):
            r = lib.merged.get(r, r)
            if r in lib.case and r != cid:
                citing.add(r)
    citing = list(citing)
    if citing:
        citing.sort(key=lambda c: lib.case[c][1], reverse=True)
        o.append('<h2 id="citedby">Cited by %d %s in this library</h2>' % (len(citing), "case" if len(citing) == 1 else "cases"))
        o.append('<p class="hint">Newest first. A later case that criticizes, limits or overrules this one will be in this list.</p>')
        o.append(case_list(path, lib, citing[:400], show_court=True))
        if len(citing) > 400:
            o.append('<p class="hint">and %d older ones.</p>' % (len(citing) - 400))
    if ccount:
        o.append('<p class="hint">CourtListener counted %s citations to this case in courts across the country.</p>' % "{:,}".format(ccount))
    title = lib.title(cid)
    return Page(path, title, wrap(path, title, crumbs, "".join(o)), front=True)


def court_pages(court, lib, vol_reps):
    ids = sorted((c for c, v in lib.case.items() if v[0] == court), key=lambda c: (lib.case[c][1], c))
    path = "court/" + court
    name = lib.cname[court]
    crumbs = [("index", "Case law")]
    years = {}
    for c in ids:
        years.setdefault(lib.case[c][1][:4] or "undated", []).append(c)
    ylist = sorted(y for y in years if y != "undated")
    o = ["<h1>%s</h1>" % esc(name)]
    o.append('<p class="hint">%s %s%s.</p>' % ("{:,}".format(len(ids)), "opinions" if court in NOT_COURTS else "published opinions",
             (", %s to %s" % (ylist[0], ylist[-1])) if ylist else ""))
    top = sorted(ids, key=lambda c: -lib.case[c][3])[:60]
    if top and lib.case[top[0]][3]:
        o.append("<h2>Most cited</h2>")
        o.append('<p class="hint">By how often courts across the country have cited them, as CourtListener counted on %s. '
                 'A count of citations is not a measure of whether a case is still good law.</p>' % SNAP_TEXT)
        o.append(case_list(path, lib, top, show_court=False))
    o.append("<h2>By year</h2>")
    decades = {}
    for y in ylist:
        decades.setdefault(y[:3] + "0s", []).append(y)
    o.append('<div class="years">')
    for d in sorted(decades, reverse=True):
        o.append("<b>%s</b><span>%s</span>" % (esc(d), " ".join(
            '<a href="%s" title="%d cases">%s</a>' % (attr(rel(path, "court/%s/%s" % (court, y))), len(years[y]), y)
            for y in decades[d])))
    o.append("</div>")
    if "undated" in years:
        o.append('<p class="hint"><a href="%s">%d cases with no date</a></p>' % (attr(rel(path, "court/%s/undated" % court)), len(years["undated"])))
    if vol_reps:
        o.append("<h2>By volume</h2><ul class=\"toc\">")
        for rep, n in vol_reps:
            o.append('<li><a href="%s">%s</a><span class="n">%s cases</span></li>' % (
                attr(rel(path, "reporter/" + rslug(rep))), esc(rep), "{:,}".format(n)))
        o.append("</ul>")
    yield Page(path, name, wrap(path, name, crumbs, "".join(o)))
    for y, cs in years.items():
        p = "court/%s/%s" % (court, y)
        t = "%s, %s" % (name, y if y != "undated" else "undated cases")
        body = "<h1>%s</h1><p class=\"hint\">%d cases, in date order.</p>%s" % (esc(t), len(cs), case_list(p, lib, cs))
        yield Page(p, t, wrap(p, t, crumbs + [(path, name)], body))


def reporter_pages(lib, reps):
    """reps: reporter display names that get volume pages."""
    byrep = {}
    for cid, cs in lib.cites.items():
        for _, vol, rep, page, typ in cs:
            if rep in reps:
                byrep.setdefault(rslug(rep), (rep, {}))[1].setdefault(vol, []).append((page, cid))
    for slug, (rep, vols) in byrep.items():
        path = "reporter/" + slug
        crumbs = [("index", "Case law")]
        vkeys = sorted(vols, key=page_key)
        t = "%s, by volume" % rep
        body = ('<h1>%s</h1><p class="hint">%d volumes with cases in the library. Pick a volume to see its cases in page order.</p>'
                '<div class="vols">%s</div>') % (esc(t), len(vkeys), "".join(
                    '<a href="%s">%s</a>' % (attr(rel(path, "%s/%s" % (path, rslug(v)))), esc(v)) for v in vkeys))
        yield Page(path, t, wrap(path, t, crumbs, body))
        for v in vkeys:
            p = "%s/%s" % (path, rslug(v))
            items = sorted(vols[v], key=lambda x: page_key(x[0]))
            tt = "%s %s" % (v, rep)
            o = ['<h1>%s</h1><ul class="cases">' % esc(tt)]
            seen = set()
            for page, cid in items:
                if cid in seen:
                    continue
                seen.add(cid)
                court, date, name, _ = lib.case[cid]
                o.append('<li><span class="ct" style="margin:0 .6em 0 0">%s</span><a href="%s">%s</a><span class="cr">%s %s</span></li>' % (
                    esc("p. " + page), attr(rel(p, lib.path(cid))), esc(name), esc(lib.cshort[court]), esc(date[:4])))
            o.append("</ul>")
            yield Page(p, tt, wrap(p, tt, crumbs + [(path, rep)], "".join(o)))


def count_label(court, n):
    word = "opinion" if court in NOT_COURTS else "case"
    return "%s %s%s" % ("{:,}".format(n), word, "" if n == 1 else "s")


def index_page(lib, counts):
    path = "index"
    o = ['<h1>Case law</h1>',
         '<p class="hint">The published opinions of the courts whose decisions bind in Washington, as of %s. '
         'Search with the box at the top of Kiwix: a case name such as <i>Miranda</i>, a citation such as '
         '<i>384 U.S. 436</i>, or words from the text such as <i>adverse possession</i>.</p>' % SNAP_TEXT,
         '<p class="warn">This is a research copy. It can&rsquo;t tell you whether a case has been overruled. '
         '<a href="about#check">What to check before relying on a case</a></p>', '<div class="cols">']
    for gname, cs in GROUPS:
        cs = [c for c in cs if c in lib.courts]
        if not cs:
            continue
        o.append("<div><h2>%s</h2><ul class=\"toc\">" % esc(gname))
        for c in cs:
            o.append('<li><a href="court/%s">%s</a><span class="n">%s</span></li>' % (c, esc(lib.cname[c]), count_label(c, counts.get(c, 0))))
        o.append("</ul></div>")
    extra = [c for c in lib.courts if c not in ORDER]
    if extra:
        o.append("<div><h2>Other courts</h2><ul class=\"toc\">%s</ul></div>" % "".join(
            '<li><a href="court/%s">%s</a><span class="n">%s</span></li>' % (c, esc(lib.cname[c]), count_label(c, counts.get(c, 0))) for c in extra))
    o.append("</div><p class=\"hint\"><a href=\"about\">About this book: sources, what&rsquo;s left out, and how to update it</a></p>")
    return Page(path, "Case law", wrap(path, "Case law", [], "".join(o)), front=True)


def about_page(lib, counts):
    path = "about"
    rows = "".join("<li>%s<span class=\"n\">%s</span></li>" % (esc(lib.cname[c]), count_label(c, counts.get(c, 0))) for c in lib.courts)
    body = """<h1>About this book</h1>
<h2>What&rsquo;s in it</h2><ul class="toc">%s</ul>
<p>Only published (precedential) opinions are included: the decisions courts treat as law. The Supreme Court&rsquo;s
in-chambers opinions are included too. Washington Court of Appeals unpublished opinions are not; since 2013 they may be
cited as nonbinding authority (GR 14.1), but they don&rsquo;t bind. Cases CourtListener has blocked for privacy are left out.
The Washington Attorney General&rsquo;s formal opinions are included in their own section; they are not court decisions
and don&rsquo;t bind courts. One-line orders since 1900 (&ldquo;Certiorari denied.&rdquo;, &ldquo;Affirmed.&rdquo;) are left out unless courts have cited
them at least five times: the Supreme Court alone has several hundred thousand. Where the same case came from two sources,
only the fuller copy is kept.</p>
<h2>Where it comes from</h2>
<p>CourtListener&rsquo;s bulk data from the Free Law Project, the snapshot of %s, which is marked public domain. It includes
the Harvard Law School Caselaw Access Project&rsquo;s scans of the printed reporters (nearly all published American case law
through 2018) and opinions collected from the courts&rsquo; own websites since. The opinions are the courts&rsquo; own words;
headnotes and editors&rsquo; summaries are not included. Older cases come from scans, so they can have small reading
errors: the printed reporter is the official text. For the Supreme Court, the official U.S. Reports volumes are on the
same shelf as PDFs.</p>
<h2 id="check">What to check before relying on a case</h2>
<p>A frozen copy of case law can&rsquo;t tell you whether a case is still good law. A later decision may have overruled it,
narrowed it, or a statute may have changed the rule. Lawyers check with a citator (Westlaw&rsquo;s KeyCite or Lexis&rsquo;s
Shepard&rsquo;s) before relying on any case. Offline, the best you can do here:</p>
<ul>
<li>Open the case&rsquo;s <b>Cited by</b> list and read the newest cases there that discuss it. Words like <i>overruled</i>,
<i>abrogated</i>, <i>superseded</i> or <i>limited</i> near its name are the warning signs.</li>
<li>Search this book for the case&rsquo;s name together with <i>overruled</i>.</li>
<li>Check whether the statute it interprets has changed: the RCW and the US Code are elsewhere on the Law shelf.</li>
<li>When the internet is back, look the case up in a citator or ask a lawyer.</li>
</ul>
<h2>Updating it</h2>
<p>CourtListener publishes a new snapshot every quarter. Once a year is plenty: run caselaw-fetch.sh,
caselaw_extract.py and caselaw_zim.py again (after changing the snapshot date at the top of each), then copy the new
book to the Pi in place of this one.</p>""" % (rows, SNAP_TEXT)
    return Page(path, "About this book", wrap(path, "About this book", [("index", "Case law")], body))


def build(a, sink):
    t0 = time.time()
    if not os.path.exists(DB):
        sys.exit("STOP: %s not found - run caselaw_extract.py first" % DB)
    db = sqlite3.connect(DB)
    st = {r[0] for r in db.execute("SELECT stage FROM meta")}
    missing = [s for s in ("courts", "dockets", "clusters", "citations", "opinions", "citemap") if s not in st]
    if missing:
        sys.exit("STOP: caselaw_extract.py hasn't finished (%s not done)" % ", ".join(missing))
    print("== reading %s" % DB, flush=True)
    lib = Library(db, a.test, a.keep_orders)
    counts = {}
    for c in lib.case.values():
        counts[c[0]] = counts.get(c[0], 0) + 1
    # reporters with volume pages, per court
    per = {}
    for cid, cs in lib.cites.items():
        court = lib.case[cid][0]
        for _, vol, rep, page, typ in {(x[0], x[1], x[2], x[3], x[4]) for x in cs}:
            if typ in VOLUME_TYPES:
                per.setdefault(court, {}).setdefault(rep, set()).add(cid)
    vol_reps, allreps = {}, set()
    for court, reps in per.items():
        lst = [(r, len(s)) for r, s in reps.items() if len(s) >= (1 if a.test else 20)]
        lst.sort(key=lambda x: -x[1])
        vol_reps[court] = lst
        allreps |= {r for r, _ in lst}
    sink.add(index_page(lib, counts))
    sink.add(about_page(lib, counts))
    n = 2
    for court in lib.courts:
        for p in court_pages(court, lib, vol_reps.get(court, [])):
            sink.add(p)
            n += 1
    for p in reporter_pages(lib, allreps):
        sink.add(p)
        n += 1
    print("  %d index pages" % n, flush=True)
    done, last = 0, time.time()
    for court in lib.courts:
        ids = sorted((c for c, v in lib.case.items() if v[0] == court), key=lambda c: (lib.case[c][1], c))
        for cid in ids:
            sink.add(case_page(cid, lib))
            done += 1
            if time.time() - last > 30:
                last = time.time()
                print("  %s of %s case pages (%s)  %.1f min" % ("{:,}".format(done), "{:,}".format(len(lib.case)),
                                                              lib.cname[court], (last - t0) / 60), flush=True)
    sink.css(CSS)
    print("== %s pages in %.1f min" % ("{:,}".format(n + done), (time.time() - t0) / 60), flush=True)
    return n + done


class DirSink:
    def __init__(self, out):
        self.out = out

    def add(self, page):
        p = os.path.join(self.out, page.path) + ".page"
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(page.body)

    def css(self, text):
        open(os.path.join(self.out, "caselaw.css.page"), "w").write(text)


def png_icon():
    """48x48: a dark square with a pale gavel-like bar, as PNG bytes."""
    w = h = 48
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            edge = x < 3 or y < 3 or x > 44 or y > 44
            head = 12 <= x <= 35 and 12 <= y <= 21
            handle = 21 <= x <= 26 and 21 <= y <= 38
            row += bytes((233, 167, 106, 255) if edge or head or handle else (31, 29, 26, 255))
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
        self.It, self.seen = It, set()
        self.creator = Creator(out).config_indexing(True, "eng").config_nbworkers(max(2, (os.cpu_count() or 4) // 4))
        self.c = self.creator.__enter__()
        self.c.set_mainpath("index")
        try:
            self.c.add_illustration(size=48, content=png_icon())
        except TypeError:
            self.c.add_metadata("Illustration_48x48@1", png_icon(), mimetype="image/png")
        for k, v in [("Name", ZIM_NAME), ("Title", "Case law: Supreme Court, Washington, Ninth Circuit"),
                     ("Language", "eng"), ("Creator", "Free Law Project (CourtListener); Harvard Caselaw Access Project"),
                     ("Publisher", "Alexandria library"), ("Date", datetime.date.today().isoformat()),
                     ("Tags", "law;_category:other"),
                     ("Description", "Published opinions: US Supreme Court, Washington courts, Ninth Circuit"),
                     ("LongDescription", "Every published opinion of the US Supreme Court, the Washington Supreme Court "
                      "and Court of Appeals, the Ninth Circuit and the federal district courts in Washington, from "
                      "CourtListener's bulk data of " + SNAP_TEXT + ", with citations linked and cited-by lists.")]:
            self.c.add_metadata(k, v)

    def add(self, page):
        if page.path in self.seen:
            return
        self.seen.add(page.path)
        self.c.add_item(self.It(page.path, page.title, "text/html", page.body, front=page.front))

    def css(self, text):
        self.c.add_item(self.It("caselaw.css", "caselaw.css", "text/css", text))

    def close(self):
        self.creator.__exit__(None, None, None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "html"])
    ap.add_argument("--test", nargs="?", type=int, const=300, default=0,
                    help="only the N most-cited cases per court (default 300)")
    ap.add_argument("--keep-orders", action="store_true", help="keep one-line orders such as 'Certiorari denied.'")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "html":
        out = a.out or "caselaw-html"
        os.makedirs(out, exist_ok=True)
        build(a, DirSink(out))
        print("HTML pages in %s" % out)
        return
    out = a.out or ("caselaw-test.zim" if a.test else os.path.join(STAGING, "%s_%s.zim" % (ZIM_NAME, SNAP[:7])))
    for leftover in (out, out + ".tmp"):
        if os.path.exists(leftover):
            sys.exit("STOP: %s already exists - move or rename it first" % leftover)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sink = ZimSink(out)
    n = build(a, sink)
    print("== writing the ZIM and its search index (a long time, no progress lines)...", flush=True)
    sink.close()
    print("done: %s pages -> %s (%.0f MB)" % ("{:,}".format(n), out, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    main()
