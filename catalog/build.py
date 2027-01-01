#!/usr/bin/env python3
"""Build the Alexandria interface as static pages into <staging>/site/.

    python3 build.py                          # reads ALX_STAGING (site.local.env), writes its site/
    python3 build.py --staging DIR            # another staging root
    python3 build.py --inventory inv.tsv      # build from a file listing instead of the disk (testing)

Writes: index.html, shelf/<id>/, item/<id>/ (+ files.json for collections), search/ (+ search.json),
status/, calc/, assets/. Leaves site/calcs, site/map and site/build alone. Every page also gets a .gz
copy for nginx's gzip_static. Re-run after any change to the library.
"""
import argparse, datetime, fnmatch, gzip, html, json, os, re, shutil, sys, urllib.parse
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C
import sitecfg as S

SKIP_EXT = (".meta.json", ".meta4", ".md5", ".out", ".log", ".lock", ".sha256", ".part", ".aria2", ".crdownload", ".tmp")
SKIP_DIRS = ("site/", "lost+found/", "_system/", "_transfer/", "reference/wsu-extension/html/")


# ---------------------------------------------------------------- inventory
def read_inventory(staging, inv_path):
    files = []
    if inv_path:
        for line in open(inv_path, encoding="utf-8", errors="replace"):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                files.append((p[0], int(p[1])))
    else:
        for root, dirs, names in os.walk(staging):
            rel_root = os.path.relpath(root, staging)
            if rel_root == ".":
                rel_root = ""
            dirs[:] = [d for d in dirs if not (rel_root + "/" + d + "/").lstrip("/").startswith(SKIP_DIRS)]
            for n in names:
                rel = (rel_root + "/" + n).lstrip("/")
                try:
                    files.append((rel, os.path.getsize(os.path.join(root, n))))
                except OSError:
                    pass
    out = []
    for rel, size in files:
        if rel.startswith(SKIP_DIRS) or rel.endswith(SKIP_EXT) or "/" not in rel and not rel.endswith(".zim"):
            continue
        out.append((rel, size))
    return out


# ---------------------------------------------------------------- titles
def clean(s):
    s = urllib.parse.unquote(s)
    s = re.sub(r"\.(pdf|epub|zim|zip|html?|xml|csv|exe|whl|tar\.gz|gz|xz|swu|docx|pmtiles|pbf)$", "", s, flags=re.I)
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s


def file_title(item_id, rel):
    base = rel.rsplit("/", 1)[-1]
    if base in getattr(C, "FILE_NAMES", {}):
        return C.FILE_NAMES[base], None
    if item_id == "wsu" and "/historical/" in rel:
        m = re.match(r"(\d{4})(?:-\d{2})?(?:-\d{2})? (.*)\.pdf$", base)
        if m:
            return m.group(2), (m.group(1) if m.group(1) >= "1800" else None)
    if item_id == "topo":
        m = re.match(r"WA_(.+?)_(\d{4})\d{4}_TM_geo\.pdf$", base)
        if m:
            name = m.group(1).replace("_", " ")
            name = re.sub(r"\bOE ([NSEW])\b", r"(offshore extension \1)", name)
            return name, m.group(2)
    if item_id == "rcw":
        m = re.match(r"(RCW|WAC)\s+([\d\w]+)\s*\.\s*([\d\w]+)\s+COMBINEDCHAPTER\.pdf$", base)
        if m:
            return "%s %s.%s" % (m.group(1), m.group(2), m.group(3)), None
    if item_id == "osm":
        return ("Washington protected areas: parks, forests and wilderness (add-on layer)" if "padus" in base
                else "Washington street map"), None
    if item_id == "practical":
        t = re.sub(r"(^KnO-\d+[_ ]*|[_ ]*KnO-\d+$)", "", clean(base)).strip(" -_")
        return (t[:1].upper() + t[1:]) if t else clean(base), None
    if item_id == "hesperian":
        return clean(base).replace("-", " ").title().replace(" For ", " for ").replace(" To ", " to ") \
            .replace(" Of ", " of ").replace(" With ", " with ").replace(" Who ", " Who ").replace(" A ", " a ") \
            .replace(" Is ", " Is ").replace(" No ", " No "), None
    t = clean(base)
    if item_id == "trauma":
        # JTS lists guidelines as "(Acute) Respiratory Failure": drop the brackets, keep the words; ":" was saved as "-"
        if t.startswith("("):
            t = re.sub(r"^\((.*?)\)\s*", r"\1 ", t)
            t = t[:1].upper() + t[1:]
        t = re.sub(r", (\d{1,2} \w{3} \d{4}) \(\1\)", r" (\1)", t)
        t = re.sub(r"(\w)- ", r"\1: ", t)
    if item_id == "survivor":
        m = re.match(r"(.*?)[ -]+(1[5-9]\d\d)$", t)
        if m:
            return m.group(1).replace("-", " ").strip().capitalize(), m.group(2)
        return t.replace("-", " ").strip().capitalize(), None
    m = re.search(r"\b(1[6-9]\d\d|20[0-2]\d)\b", t)
    return t, (m.group(1) if m else None)


def facet(item_id, rel, title, year):
    kind = C.FACETS.get(item_id, (None,))[0]
    if kind == "folder":
        return rel.split("/")[1].replace("_", " ").capitalize()
    if kind == "decade":
        m = re.search(r"/historical/([^/]+)/", rel)
        return (m.group(1).capitalize() if m.group(1) == "undated" else m.group(1)) if m else "Current guides"
    if kind == "series":
        m = re.match(r"(FM|TM|TC|ATP|DA[ -]?Pam|AR|EM|ST|GTA)\b", title, re.I)
        return m.group(1).upper().replace(" ", "") if m else "Other"
    if kind == "letter":
        return title[:1].upper()
    if kind == "pacat":
        return rel.split("/")[2] if rel.count("/") > 2 else "Other"
    if kind == "rcwwac":
        return title.split()[0]
    if kind == "sub":
        seg = rel.split("/")[2] if rel.count("/") >= 3 else ""
        return getattr(C, "SUB_NAMES", {}).get(seg, seg.replace("-", " ").capitalize()) if seg else getattr(C, "SUB_NAMES", {}).get("", "Other")
    return ""


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s), quote=True)


def gb(n):
    if n >= 1e12:
        return "%.2f TB" % (n / 1e12)
    if n >= 1e11:
        return "%.0f GB" % (n / 1e9)
    if n >= 1e9:
        return "%.1f GB" % (n / 1e9)
    if n >= 1e6:
        return "%.0f MB" % (n / 1e6)
    return "%.0f KB" % max(1, n / 1e3)


def num(n):
    return "{:,}".format(n)


def natkey(s):
    """Sort key that orders numbers by value: Title 2 before Title 10, 3A after 3."""
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", s.lower()) if t]


def files_url(rel):
    return "/files/" + urllib.parse.quote(rel)


READER_EXT = ("epub", "mobi", "azw3", "fb2", "cbz")


def open_url(rel):
    """Where a file opens: PDFs in the PDF.js viewer, e-books in the reader, the rest as plain files.
    Chrome on Android downloads PDFs instead of showing them, so every PDF goes through the viewer."""
    ext = rel.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        return "/pdfjs/web/viewer.html?file=" + urllib.parse.quote(files_url(rel), safe="/")
    if ext in READER_EXT:
        return "/read/?f=" + urllib.parse.quote(files_url(rel), safe="/")
    return files_url(rel)


def kiwix_name(rel):
    return rel.rsplit("/", 1)[-1][:-4]


def kiwix_url(rel):
    """Books open in Kiwix's viewer: the book with a bar on top holding a search box, home and random buttons,
    so every book can be searched even when its own front page is a dead end offline."""
    return "/kiwix/viewer#" + urllib.parse.quote(kiwix_name(rel))


def plural(n, word):
    return "%s %s%s" % (num(n), word, "" if n == 1 else "s")


ICON = '<svg class="ico" width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' \
       'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{p}</svg>'
SEARCH_ICON = '<circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path>'
ASK_ICON = ('<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-5A8 8 0 1 1 21 12z"></path>'
            '<path d="M10 9.6a2.2 2.2 0 1 1 2.9 2.1c-.6.2-.9.7-.9 1.3v.5"></path><path d="M12 16.3v.1"></path>')


def icon(paths, size=26):
    return ICON.format(s=size, p=paths)


# ---------------------------------------------------------------- model
class Item:
    def __init__(self, base):
        self.id = base["id"]
        self.title = C.TITLES.get(base["id"], base["title"])
        self.source = base["source"]
        self.tier = base["tier"]
        self.shelf = C.SHELF_OF.get(self.id, C.DEFAULT_SHELF.get(base["s"]))
        self.blurb = C.BLURBS.get(self.id, "")
        self.files = []          # (rel, size)

    @property
    def size(self):
        return sum(s for _, s in self.files)

    @property
    def zims(self):
        return [f for f in self.files if f[0].endswith(".zim")]

    @property
    def kind(self):
        if self.id in C.MAP_ITEMS:
            return "map"
        if self.id in C.SITE_ITEMS:
            return "site"
        if self.id in getattr(C, "EXTRA_LINKS", {}):
            return "list"                    # a library page plus its files, even if there is only one file
        if self.id in getattr(C, "START_PAGES", {}) and len(self.zims) == 1:
            return "start"                   # a library-made way into a book whose own front page doesn't work offline
        if self.files and len(self.zims) == len(self.files):
            return "zim" if len(self.files) == 1 else "zims"
        if self.id in C.DATA_ITEMS:
            return "data"
        if len(self.files) == 1:
            return "doc"
        return "collection" if len(self.files) > 40 else "list"

    @property
    def href(self):
        k = self.kind
        if k == "zim":
            return kiwix_url(self.files[0][0])
        if k == "doc":
            return open_url(self.files[0][0])
        if k == "map":
            return getattr(C, "MAP_LINK", {}).get(self.id, "/map/")
        return "/item/%s/" % self.id

    @property
    def unit(self):
        k = self.kind
        if k in ("zim", "start"):
            return "ZIM"
        exts = {f[0].rsplit(".", 1)[-1].upper() for f in self.files}
        noun = "PDF" if exts == {"PDF"} else "file"
        return noun

    def meta(self):
        n = len(self.files)
        k = self.kind
        if k in ("zim", "doc", "map", "start"):
            return gb(self.size)
        if k == "site":
            return "website &middot; %s" % gb(self.size)
        return "%s &middot; %s" % (plural(n, self.unit), gb(self.size))


def match(rel, pat):
    """* stays within one folder; ** reaches into subfolders."""
    if "**" in pat:
        return fnmatch.fnmatchcase(rel, pat.replace("**", "*"))
    return rel.count("/") == pat.count("/") and fnmatch.fnmatchcase(rel, pat)


def build_model(inv):
    base = json.load(open(os.path.join(HERE, "items_base.json"), encoding="utf-8"))
    have = {b["id"] for b in base}
    base += [b for b in getattr(C, "NEW_ITEMS", []) if b["id"] not in have]      # items added with the Nov 2026 shelves
    items = {b["id"]: Item(b) for b in base if b["id"] not in C.HIDDEN}
    # The PNW handbooks are part of the "wsu" row; they get their own entry when present.
    items["pnw"] = Item({"id": "pnw", "title": C.TITLES.get("pnw", "PNW pest, disease and weed handbooks"), "source": "pnwhandbooks.org",
                         "tier": 1, "s": "land"})
    items["pnw"].blurb = "The current Pacific Northwest insect, plant disease and weed management handbooks."
    claimed = set()
    order = [i for i in items if i in C.FILES]
    for iid in order:
        pats = C.FILES[iid]
        for rel, size in inv:
            if rel in claimed:
                continue
            if any(match(rel, p) for p in pats):
                items[iid].files.append((rel, size))
                claimed.add(rel)
    unclaimed = [(r, s) for r, s in inv if r not in claimed and not any(match(r, p) for p in C.IGNORE)]
    live = {i: it for i, it in items.items() if it.files and it.shelf}
    shelves = []
    for sid, name, task, hint, blurb, ic in C.SHELVES:
        members = [it for it in live.values() if it.shelf == sid and it.id not in C.REBUILD]
        start = [live[i] for i in C.START_HERE.get(sid, []) if i in live and live[i].shelf == sid]
        rest = sorted([it for it in members if it not in start], key=lambda it: -it.size)
        shelves.append(dict(id=sid, name=name, task=task, hint=hint, blurb=blurb, icon=ic,
                            items=start + rest, start=start, rest=rest, size=sum(it.size for it in members)))
    return live, shelves, unclaimed


# ---------------------------------------------------------------- pages (November 2026 design: see design.py)
import design as D
from design import page, crumb, ic


def short_title(it):
    t = it.title.split(" — ")[0]
    return {"topo": "USGS topo quads", "survivor": "Survivor Library", "armytm": "US Army manuals",
            "wsu": "WSU Extension archive"}.get(it.id, t)


def name(it):
    """The title as shown: the whole title, with its dash written as a colon ("Gutenberg: Medicine (R)")."""
    return it.title.replace(" — ", ": ")


def listed_files(it):
    keep = getattr(C, "LIST_ONLY", {}).get(it.id)
    return [f for f in it.files if not keep or f[0].lower().endswith(keep)]


def tag(it, size=False):
    """The short tag at the right of a row: what it is, and on Start here rows how big."""
    k = it.kind
    if k in ("zim", "start"):
        t = "Book"
    elif k == "zims":
        t = plural(len(it.zims), "book")
    elif k == "map":
        t = "Map layer"
    elif k == "site":
        t = "Web pages"
    elif k == "doc":
        t = it.files[0][0].rsplit(".", 1)[-1].upper()
    else:
        fs = listed_files(it)
        exts = {f[0].rsplit(".", 1)[-1].lower() for f in fs}
        t = plural(len(fs), "PDF" if exts == {"pdf"} else "file")
        pages = len(getattr(C, "EXTRA_LINKS", {}).get(it.id, []))
        if pages:
            t = (t + " and " if fs else "") + plural(pages, "page")
    return "%s, %s" % (t, gb(it.size)) if size else t


def row(t, d, href, k=""):
    return ('<a class="row" href="%s"><span class="n">%s</span><span class="d">%s</span>%s</a>' % (
        esc(href), esc(t), esc(d), ('<span class="k">%s</span>' % esc(k)) if k else ""))


def entry_row(e, live):
    """A shelf-page row: an item id, or a dict (t, d, href or file, k)."""
    if isinstance(e, str):
        it = live.get(e)
        return row(name(it), it.blurb, it.href, tag(it)) if it else ""
    href = e.get("href") or open_url(e["file"])
    k = e.get("k") or (e["file"].rsplit(".", 1)[-1].upper() if e.get("file") else "")
    return row(e["t"], e.get("d", ""), href, k)


def lead_card(it):
    return ('<a class="lead" href="%s"><span class="n">%s</span><span class="d">%s</span><span class="k">%s</span></a>' % (
        esc(it.href), esc(name(it)), esc(it.blurb), esc(tag(it, size=True))))


def chips(tools):
    return '<div class="chips tools">%s</div>' % "".join(
        '<a class="chip" href="%s">%s%s</a>' % (esc(h), ic(i, 18), esc(t)) for i, t, h in tools)


def render_home(live, shelves, stats):
    by = {s["id"]: s for s in shelves}
    groups = []
    for gid, gname, ids in C.SHELF_GROUPS:
        sp = "".join('<a class="spine" href="shelf/%s/">%s<span class="n">%s</span><span class="h">%s</span>'
                     '<span class="c">%s<br>%s</span></a>' % (
                         s["id"], ic(s["icon"], 26), esc(s["name"]), esc(s["hint"]), plural(len(s["items"]), "item"), gb(s["size"]))
                     for s in (by[i] for i in ids if i in by) if s["items"])
        if sp:
            groups.append('<section class="group g-%s"><div class="ghead"><h2>%s</h2></div><div class="spines">%s</div></section>' % (
                gid, esc(gname), sp))
    belt = "".join('<a class="tool" href="%s">%s<span>%s</span></a>' % (esc(h), ic(i, 26), esc(n)) for i, n, h in C.TOOL_BELT)
    pct = 100.0 * stats["bytes"] / C.LIBRARY_CAPACITY
    ok = stats["health_cls"] == "ok"
    body = ('<div class="brandbar"><h1 class="brand">Alexandria</h1><span class="brandside"><a class="state%s" id="state" href="status/"><i></i>%s</a>' + D.DAYNIGHT + '</span></div>'
            '<p class="intro">An offline library: books, manuals, maps and tools kept on the small computer in this case. '
            'It works with no internet, no account and no app. <a href="start/">New here? Start here</a></p>'
            '<form class="search" id="hsearch" action="search/" method="get" role="search">'
            '<label class="field">%s<span class="vh">Search the library</span>'
            '<input id="q" name="q" type="search" placeholder="Search the library" autocomplete="off"></label>'
            '<input type="hidden" name="t" value="titles"><input type="hidden" name="go" value="1" disabled><button type="submit">Search</button></form>'
            '<div class="scope" role="group" aria-label="What to search">'
            '<button type="button" data-t="titles" aria-pressed="true">Titles</button>'
            '<button type="button" data-t="text" aria-pressed="false">Inside the books</button>'
            '<button type="button" data-t="ask" data-go="1" aria-pressed="false">Ask Alex</button></div>'
            '<nav class="belt" aria-label="Tools">%s</nav>'
            '<div class="groups">%s</div>'
            '<section class="systems" aria-labelledby="sysh"><div class="syshead"><h2 id="sysh">Systems</h2>'
            '<a href="status/">Details and controls</a></div><div class="syscards" id="syscards">%s</div>'
            '<div class="syswarn" id="syswarn" hidden></div>'
            '<a class="system" href="status/"><strong>%s</strong> of %s used, %s items, %s files'
            '<span class="meter"><i style="width:%.1f%%"></i></span>%s Content built %s.</a></section>') % (
        "" if ok else " warn", "Offline, all checks nominal" if ok else "Check the System page",
        ic("search", 22), belt, "".join(groups), systems_cards(""),
        gb(stats["bytes"]), gb(C.LIBRARY_CAPACITY), num(stats["items"]), num(stats["files"]),
        pct, "Every file has its checksum." if ok else "The checksum list is missing.", D.esc(stats["date_long"]))
    script = ('<script>(function(){var f=document.getElementById("hsearch"),go=f.querySelector("[name=go]"),t=f.querySelector("[name=t]"),'
              'q=document.getElementById("q"),ph={titles:"Search the library",text:"Words inside the books",'
              'ask:"Ask Alex a question"};document.querySelectorAll(".scope button").forEach(function(b){'
              'b.addEventListener("click",function(){document.querySelectorAll(".scope button").forEach(function(x){'
              'x.setAttribute("aria-pressed",String(x===b))});t.value=b.dataset.t;go.disabled=!b.dataset.go;'
              'q.placeholder=ph[b.dataset.t];q.focus()})})})();</script>\n'
              '<script src="assets/systems.js" defer></script>\n')
    return page("Alexandria", body, 0, scripts=script, g="read", tab="home")


def shelf_head(s, extra=""):
    gid, gname = D.group_of(s["id"])
    return (crumb("../../", [(gname, None, True)]) + '<h1>%s</h1>' % esc(s["name"]) + '<p class="lede">%s</p>' % esc(s["blurb"]) +
            D.searchbox("../../", "Search %s" % s["name"], hidden={"s": s["name"]}) + extra), gid


def shelf_parts(s, live, skip_lead=False):
    used = set(it.id for it in s["start"])
    out = []
    tools = C.SHELF_TOOLS.get(s["id"])
    if tools:
        out.append('<h2>Tools for this shelf</h2>' + chips(tools))
    if s["start"] and not skip_lead:
        out.append('<h2>Start here</h2><div class="first">%s</div>' % "".join(lead_card(it) for it in s["start"]))
    for F in C.SHELF_FEATURES.get(s["id"], []):
        parts = ['<h2>%s</h2><p class="note" style="margin:0 0 6px">%s</p>' % (esc(F["title"]), esc(F["intro"]))]
        for sub, rows in F["groups"]:
            rs = "".join(entry_row(e, live) for e in rows)
            used.update(e for e in rows if isinstance(e, str))
            if rs:
                parts.append('<h3 class="sub">%s</h3><div class="list">%s</div>' % (esc(sub), rs))
        out.append("".join(parts))
    rest = [it for it in s["items"] if it.id not in used]
    if rest:
        out.append('<h2>%s</h2><div class="list">%s</div>' % (
            "Also on this shelf" if (s["start"] or C.SHELF_FEATURES.get(s["id"])) else "On this shelf",
            "".join(row(name(it), it.blurb, it.href, tag(it)) for it in rest)))
    rel = C.SHELF_RELATED.get(s["id"])
    if rel:
        out.append('<h2>Related elsewhere</h2><div class="list">%s</div>' % "".join(entry_row(e, live) for e in rel))
    return "".join(out)


def render_comms(s, live):
    """Comms and radio: the radio finder near the top, then the reference material in sections (config.COMMS_SECTIONS)."""
    import radio
    by = {it.id: it for it in s["items"]}
    secs = []
    for label, ids, links in getattr(C, "COMMS_SECTIONS", []):
        rows = "".join(row(name(by[i]), by[i].blurb, by[i].href, tag(by[i])) for i in ids if i in by)
        rows += "".join(row(t, n, h, "Page") for t, h, n in links)
        if rows:
            secs.append('<h3 class="sub">%s</h3><div class="list">%s</div>' % (esc(label.capitalize()), rows))
    listed = {i for _, ids, _ in getattr(C, "COMMS_SECTIONS", []) for i in ids}
    rest = [it for it in s["items"] if it.id not in listed]
    if rest:
        secs.append('<h3 class="sub">More</h3><div class="list">%s</div>' % "".join(row(name(it), it.blurb, it.href, tag(it)) for it in rest))
    head, gid = shelf_head(s)
    tools = C.SHELF_TOOLS.get("comms")
    body = (head + ('<h2>Tools for this shelf</h2>' + chips(tools) if tools else "") + radio.CSS +
            '<h2>Radio finder</h2>' + radio.finder_html(None) + '<h2 id="refs-label">Reference</h2><div class="refs">%s</div>' % "".join(secs))
    return page(s["name"] + " — Alexandria", body, 2, g=gid, scripts='<script src="../../assets/radio.js" defer></script>\n')


def render_shelf(s, live):
    if s["id"] == "comms":
        return render_comms(s, live)
    head, gid = shelf_head(s)
    return page(s["name"] + " — Alexandria", head + shelf_parts(s, live), 2, g=gid)


def file_rows(it, files):
    return "".join('<a class="file" href="%s"><span>%s%s</span><span class="m">%s, %s</span></a>' % (
        esc(open_url(r)), ('<span class="y">%s</span>' % esc(y)) if y and y not in t else "", esc(t), r.rsplit(".", 1)[-1].upper(), gb(sz))
        for (t, y), r, sz in sorted(((file_title(it.id, r), r, sz) for r, sz in files), key=lambda x: natkey(x[0][0])))


def render_item(it, shelf, live, depth=2):
    gid, gname = D.group_of(shelf["id"])
    k = it.kind
    if it.id in C.REBUILD:
        trail = crumb("../../", [("System", "../../status/", False)])
    else:
        trail = crumb("../../", [(shelf["name"], "../../shelf/%s/" % shelf["id"], True)])
    head = trail + '<h1>%s</h1>' % esc(name(it)) + ('<p class="lede">%s</p>' % esc(it.blurb) if it.blurb else "")
    first = getattr(C, "ITEM_FIRST", {}).get(it.id)
    acts = []
    if first:
        acts.append('<a class="btn" href="%s">%s%s</a>' % (esc(open_url(first[1])), ic("read", 20), esc(first[0])))
    if acts:
        head += '<div class="actions">%s</div>' % "".join(acts)
    if it.id in getattr(C, "NOTES", {}):
        head += '<p class="callout">%s</p>' % esc(C.NOTES[it.id])
    done = lambda body, scripts="": page(name(it) + " — Alexandria", body, depth, g=gid, scripts=scripts)
    if k == "start":
        sp = C.START_PAGES[it.id]
        book = kiwix_name(it.zims[0][0])
        q = urllib.parse.quote
        search = lambda words: "/kiwix/search?books.name=%s&pattern=%s" % (q(book), q(words))
        art = lambda path: "/kiwix/viewer#%s/%s" % (q(book), q(path, safe="/:()"))
        if sp.get("lookup"):
            form = ('<form class="search" onsubmit="var w=this.w.value.trim();if(w)location.href='
                    "'/kiwix/viewer#%s/'+encodeURIComponent(w.replace(/ /g,'_'));return false\">"
                    '<label class="field">%s<span class="vh">Look up a word</span><input name="w" type="search" placeholder="%s" autocomplete="off"></label>'
                    '<button type="submit">Look up</button></form>') % (esc(book), ic("search", 22), esc(sp.get("placeholder", "A word")))
        else:
            form = ('<form class="search" action="/kiwix/search" method="get"><input type="hidden" name="books.name" value="%s">'
                    '<label class="field">%s<span class="vh">Search this book</span><input name="pattern" type="search" placeholder="%s" autocomplete="off"></label>'
                    '<button type="submit">Search</button></form>') % (esc(book), ic("search", 22), esc(sp.get("placeholder", "Search this book")))
        rows = row("Open the book", sp.get("open_note", "Its own front page, with Kiwix's search bar on top."), kiwix_url(it.zims[0][0]), "Book")
        rows += "".join(row(t, d, art(path), "Page") for t, path, d in sp.get("links", []))
        parts = [form, '<div style="height:14px"></div><div class="list">%s</div>' % rows]
        if sp.get("topics"):
            parts.append('<h2>%s</h2><div class="chips">%s</div>' % (esc(sp.get("topics_label", "Topics").capitalize()),
                         "".join('<a class="chip" href="%s">%s</a>' % (esc(search(w)), esc(t)) for t, w in sp["topics"])))
        note = '<p class="note">%s</p>' % esc(sp["note"]) if sp.get("note") else ""
        return done(head + note + "".join(parts))
    if k == "site":
        rows = "".join(row(t, "", files_url(rel), "Page") for t, rel in C.SITE_ITEMS[it.id])
        return done(head + '<div style="height:10px"></div><div class="list">%s</div>' % rows +
                    '<p class="note">Saved copies of the original web pages, with their pictures. Links that lead off these pages need the internet.</p>')
    if k == "zims":
        rows = "".join(row(clean(r.rsplit("/", 1)[-1]), "", kiwix_url(r), "Book, %s" % gb(sz)) for r, sz in sorted(it.zims, key=lambda f: -f[1]))
        return done(head + '<div style="height:10px"></div><div class="list">%s</div>' % rows)
    if k in ("list", "data"):
        extra = "".join(row(t, "", h, "Page") for t, h in getattr(C, "EXTRA_LINKS", {}).get(it.id, []))
        fs = listed_files(it)
        note = ""
        if k == "data":
            note = ('<p class="note">These are data files for map, GIS or chart software, or for rebuilding the system. '
                    'They download rather than open.</p>')
        fk = C.FACETS.get(it.id, (None,))[0]
        if fk:
            groups = defaultdict(list)
            for r, sz in fs:
                t, y = file_title(it.id, r)
                groups[facet(it.id, r, t, y)].append((r, sz))
            names = sorted(groups, key=natkey)
            files = "".join('<details class="sec"%s><summary><span class="t">%s</span><span class="c">%s</span></summary>'
                            '<div class="files">%s</div></details>' % (" open" if len(names) <= 3 else "", esc(g or "Other"),
                                                                       plural(len(groups[g]), "file"), file_rows(it, groups[g])) for g in names)
        else:
            files = '<div class="files">%s</div>' % file_rows(it, fs) if fs else ""
        return done(head + note + ('<div style="height:10px"></div><div class="list">%s</div>' % extra if extra else "") +
                    ('<h2>Files</h2>' if extra and fs else '<div style="height:10px"></div>') + files)
    # collection: grouped and searchable on the page, from files.json (assets/list.js)
    fk, flabel = C.FACETS.get(it.id, (None, None))
    body = head + (
            '<div class="ctl"><form class="search" onsubmit="return false"><label class="field">%s<span class="vh">Search this collection</span>'
            '<input id="qw" type="search" placeholder="Search %s %s" autocomplete="off"></label></form>'
            '<div><span class="lbl">Sort by</span><span class="seg" id="sort">'
            '<button type="button" data-k="title" aria-pressed="true">Title</button>'
            '<button type="button" data-k="year">Year</button>'
            '<button type="button" data-k="size">Size</button></span></div></div>'
            '<p class="count" id="count">%s</p>'
            '<div id="list" data-facet="%s"><p class="note">Loading the list&hellip;</p></div>'
            '<div class="pager"><span id="range"></span><button type="button" id="more" hidden>Show more</button></div>'
            '<p class="note"><a href="%s">Browse the folders instead</a></p>') % (
        ic("search", 22), num(len(it.files)), it.unit.lower() + "s", esc(plural(len(it.files), it.unit.lower())),
        esc(flabel or ""), esc(files_url(common_dir(it.files)) + "/"))
    return done(body, scripts='<script src="../../assets/list.js" defer></script>\n')


def common_dir(files):
    parts = [f[0].split("/")[:-1] for f in files]
    out = []
    for seg in zip(*parts):
        if all(s == seg[0] for s in seg):
            out.append(seg[0])
        else:
            break
    return "/".join(out)


SEARCH_CSS = ('<style>'
    '.stabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;margin:14px 0 4px;border:1px solid var(--rule);border-radius:12px;overflow:hidden;background:var(--ink1)}'
    '.stabs button{min-height:52px;padding:6px 8px;border:0;border-left:1px solid var(--rule);background:transparent;color:var(--dim);font:600 15px/1.2 var(--sans);cursor:pointer;'
    'display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px}'
    '.stabs button:first-child{border-left:0} .stabs button .n{font:500 12.5px var(--sans);color:var(--dim);min-height:1em}'
    '.stabs button[aria-selected="true"]{background:var(--paper);color:var(--ink0)} .stabs button[aria-selected="true"] .n{color:var(--ink0)}'
    '.stabs button:focus-visible{outline:2px solid var(--paper);outline-offset:-4px}'
    '.spanel{padding-top:6px} .spanel h2[hidden]{display:none}'
    '.adv{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px 18px;margin:8px 0 14px}'
    '.adv label{display:flex;flex-direction:column;gap:4px;color:var(--dim);font-size:14px}'
    '.adv input,.adv select{min-height:46px;padding:0 12px;background:var(--ink1);border:1px solid var(--rule);'
    'border-radius:10px;color:var(--paper);font:16px var(--sans)} .adv .years{flex-direction:row;flex-wrap:wrap;align-items:flex-end;gap:6px}'
    '.adv .years span{flex-basis:100%} .adv .years input{width:calc(50% - 3px);min-width:0}'
    '#ahow{border:0;margin:6px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:4px 16px;align-items:center}'
    '#ahow legend{float:left;color:var(--dim);font-size:14px;padding:0;margin-right:12px;line-height:40px}'
    '#ahow label{display:flex;align-items:center;gap:6px;color:var(--paper);font-size:15px;min-height:40px}'
    '#ahow input{accent-color:var(--paper);width:18px;height:18px}'
    '.opts{border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);margin:6px 0 10px}'
    '.opts summary{cursor:pointer;min-height:48px;display:flex;align-items:center;color:var(--paper);font-size:15px}'
    '.adoc{border-bottom:1px solid var(--rule);padding:12px 0}'
    '.atitle{font:600 17px/1.3 var(--serif);color:var(--paper);text-decoration:none} .ameta{color:var(--dim);font-size:13px;margin:2px 0 6px}'
    '.ahit{display:flex;gap:10px;padding:7px 0;border-top:1px solid var(--rule);color:var(--ink3);font-size:14.5px;text-decoration:none;line-height:1.45}'
    '.apg{font-size:13px;color:var(--g);min-width:4.5em;padding-top:2px}'
    '.pager button{min-height:44px;padding:0 16px;border-radius:10px;border:1px solid var(--rule);background:var(--ink1);color:var(--paper)}'
    '#askq{margin:8px 0 4px;color:var(--ink2);font-size:15px} #askq b{color:var(--paper)}'
    '.kchk{display:flex;gap:8px;align-items:center;color:var(--ink2);font-size:14.5px;min-height:44px}'
    '.kchk input{accent-color:var(--paper);width:20px;height:20px} [hidden]{display:none!important}</style>')


def render_search(stats, live=None):
    """Search (/search/): one box, three tabs. Titles (search.json in the tablet), Inside the books (the Pi's
    pdfsearch service and Kiwix's own search) and Ask Alex (ask.py). assets/searchall.js runs it."""
    tabs = ('<div class="stabs" id="stabs" role="tablist" aria-label="How to search">'
            '<button type="button" role="tab" id="tab-titles" data-t="titles" aria-controls="p-titles" aria-selected="true">Titles<span class="n" id="n-titles"></span></button>'
            '<button type="button" role="tab" id="tab-text" data-t="text" aria-controls="p-text" aria-selected="false">Inside the books<span class="n" id="n-text"></span></button>'
            '<button type="button" role="tab" id="tab-ask" data-t="ask" aria-controls="p-ask" aria-selected="false">Ask Alex<span class="n" id="n-ask">answers with sources</span></button></div>')
    p_titles = ('<section class="spanel" id="p-titles" role="tabpanel" aria-labelledby="tab-titles">'
                '<div class="chips" id="tshelves"></div><p class="note" id="tstatus"></p>'
                '<h2 id="titems-h" hidden>Items</h2><div class="list" id="titems"></div>'
                '<h2 id="tfiles-h" hidden>Files and books</h2><div class="list" id="tfiles"></div>'
                '<div class="pager"><span id="trange"></span><button type="button" id="tmore" hidden>Show more</button></div></section>')
    p_text = ('<section class="spanel" id="p-text" role="tabpanel" aria-labelledby="tab-text" hidden>'
              '<p class="note" id="acover">Loading&hellip;</p>'
              '<fieldset id="ahow"><legend>Match</legend>'
              '<label><input type="radio" name="how" value="all" checked> All of the words</label>'
              '<label><input type="radio" name="how" value="any"> Any of the words</label>'
              '<label><input type="radio" name="how" value="phrase"> The exact phrase</label></fieldset>'
              '<details class="opts" id="aopts"><summary>More options: leave words out, nearness, shelf, item, years</summary><div class="adv">'
              '<label><span>Leave out pages with</span><input id="anot" type="text" placeholder="words to exclude"></label>'
              '<label><span>Words within</span><select id="anear"><option value="">anywhere on the page</option>'
              '<option value="5">5 words of each other</option><option value="10">10 words</option>'
              '<option value="25">25 words</option><option value="50">50 words</option></select></label>'
              '<label><span>Shelf</span><select id="ashelf"><option value="">Any shelf</option></select></label>'
              '<label><span>Item</span><select id="aitem"><option value="">Any item</option></select></label>'
              '<label class="years"><span>Published</span><input id="afrom" type="number" aria-label="Published, from year" min="1500" max="2100" placeholder="from year">'
              '<input id="ato" type="number" aria-label="Published, to year" min="1500" max="2100" placeholder="to year"></label></div></details>'
              '<h2>In the PDFs</h2><p class="note" id="astatus">Type a word or two above.</p><div id="aresults"></div>'
              '<div class="pager"><button type="button" id="amore" hidden>Show more</button></div>'
              '<h2>In the Kiwix books</h2><p class="note" id="kstatus"></p><div id="kresults"></div>'
              '<div class="pager"><a class="btn ghost" id="kmore" href="/books/" hidden>More from the Kiwix books</a></div>'
              '<p class="note">Tips: a word ending in * matches its beginnings (vaccin* finds vaccine, vaccination). Word endings '
              'are matched loosely, so &ldquo;chinking&rdquo; also finds &ldquo;chinked&rdquo;. A result opens the PDF at that page '
              'with your words highlighted. Years only apply to dated collections such as the WSU Extension archive.</p></section>')
    p_ask = ('<section class="spanel" id="p-ask" role="tabpanel" aria-labelledby="tab-ask" hidden>'
             '<p class="note" id="askstate">Checking the language model&hellip;</p>'
             '<p id="askq"></p>'
             '<label class="kchk"><input type="checkbox" id="askkiwix" checked> Also use the Kiwix books (encyclopedias, medical references)</label>'
             '<div id="askout"></div>'
             '<p class="note">Alex finds the best passages for your key words, then a small language model on this computer writes an answer '
             'from them, with numbered sources. One question at a time; an answer takes about a minute. Check the source before acting on it.</p>'
             '</section>')
    body = (crumb("../", []) + '<h1>Search</h1><p class="lede">Find a title, search the words inside every book, or ask Alex a question.</p>' +
            D.searchbox("../", "Search the library") + tabs + p_titles + p_text + p_ask)
    kd = kiwix_data(live)
    return page("Search — Alexandria", SEARCH_CSS + body, 1, tab="search",
                scripts='<script>window.ALX_KIWIX=%s;</script>\n<script src="../assets/askalex.js" defer></script>\n'
                        '<script src="../assets/searchall.js" defer></script>\n' % json.dumps(kd, separators=(",", ":")))


def kiwix_data(live):
    """The English Kiwix books, all and by shelf, for searching inside them from the Search page."""
    kd = {"all": english_books(live), "byShelf": {}} if live else {"all": [], "byShelf": {}}
    for it in (live or {}).values():
        for r, _ in it.zims:
            if re.search(r"_(en|eng)([_-]|\.)", r.rsplit("/", 1)[-1]):
                kd["byShelf"].setdefault(it.shelf, []).append(kiwix_name(r))
                if it.shelf == "water":
                    kd["byShelf"].setdefault("power", []).append(kiwix_name(r))     # the PDF index still knows the old Power shelf
    return kd


ADV_REDIRECT = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Search inside the books</title>'
                '<script>location.replace("../?t=text" + (location.search ? "&" + location.search.slice(1) : "") + location.hash);</script>'
                '<meta http-equiv="refresh" content="1; url=../?t=text"></head><body style="background:#142233;color:#ece4d3;font-family:sans-serif">'
                '<p>Search inside the books is now part of <a style="color:#ece4d3" href="../?t=text">Search</a>.</p></body></html>\n')


def render_status(shelves, stats, live):
    mx = max(s["size"] for s in shelves) or 1
    bars = "".join('<div class="sbar g-%s"><span>%s</span><span class="track"><span style="width:%.1f%%"></span></span><span class="meta">%s</span></div>' % (
        D.group_of(s["id"])[0], esc(s["name"]), max(0.6, 100.0 * s["size"] / mx), gb(s["size"]))
        for s in sorted(shelves, key=lambda s: -s["size"]) if s["items"])
    kpis = ('<div class="kpi"><span class="k">Items</span><b>%d</b><span>Collections count once</span></div>'
            '<div class="kpi"><span class="k">Files</span><b>%s</b><span>%s Kiwix books</span></div>'
            '<div class="kpi"><span class="k">Library</span><b>%s</b><span>of %s, %.0f%% used</span></div>'
            '<div class="kpi"><span class="k">This device</span><b id="temp">&mdash;</b><span id="uptime">Live readings when available</span></div>') % (
        stats["items"], num(stats["files"]), stats["zims"], gb(stats["bytes"]), gb(C.LIBRARY_CAPACITY), 100.0 * stats["bytes"] / C.LIBRARY_CAPACITY)
    facts = "".join('<div class="kv"><span>%s</span><b class="%s">%s</b></div>' % (esc(k), c, v) for k, v, c in [
        ("Checksum list", stats["sum_label"], stats["sum_cls"]),
        ("Content built", esc(stats["date_long"]), ""),
        ("Library WiFi", "Alexandria Library", ""),
        ("Address", "%s, %s" % (esc(C.HOSTNAME), esc(S.AP_ADDR)), ""),
        ("Clock", "Real-time clock with backup cell", "ok"),
    ])
    pill = '<span class="pill %s">%s</span>' % (stats["health_cls"], "All checks nominal" if stats["health_cls"] == "ok" else "Check needed")
    body = (crumb("../", []) + '<h1>System</h1><div class="pillrow">' + pill + D.DAYNIGHT + '</div>' + '<div class="kpis">%s</div>' % kpis + systems_detail() +
            '<h2>Storage by shelf</h2>%s<h2>Facts</h2><div class="kvs">%s</div><p class="callout">%s</p>' % (bars, facts, esc(stats["todo"])) +
            rebuild_kit(live) + PIN_SHEET)
    return page("System — Alexandria", body, 1, scripts='<script src="../assets/status.js" defer></script>\n'
                                                       '<script src="../assets/systems.js" defer></script>\n')


# ---- Systems: the Pi and the Jetson (8 Nov 2026). Filled in by assets/systems.js from /api/sys/ (alx-sys.service).
SYS_CARDS = [("pi", "Pi", "Library, WiFi, search", [("cpu", "CPU"), ("mem", "Memory"), ("temp", "Temperature"), ("disk", "Library drive")]),
             ("jetson", "Jetson", "Ask Alex", [("gpu", "GPU"), ("mem", "Memory"), ("temp", "Temperature"), ("watts", "Power")])]


def systems_cards(up):
    out = []
    for sid, name, sub, gauges in SYS_CARDS:
        g = "".join('<div class="gauge none" data-f="%s"><span>%s</span><b>&mdash;</b><i><u></u></i></div>' % (f, esc(l)) for f, l in gauges)
        out.append('<a class="syscard" href="%sstatus/#%s" data-card="%s"><div class="sch"><i class="dot off"></i><b>%s</b>'
                   '<span>%s</span><em data-f="up"></em></div><div class="gauges">%s</div>'
                   '<p class="scnote" data-f="note">Waiting for readings&hellip;</p></a>' % (up, sid, sid, esc(name), esc(sub), g))
    return "".join(out)


def systems_detail():
    ctl_pi = ('<div class="ctl"><button type="button" class="btn ghost" data-act="pi:reboot">Restart the Pi</button>'
              '<button type="button" class="btn ghost" data-act="pi:poweroff">Shut down the Pi</button>'
              '<span class="one"><label class="vh" for="sysunit">Part to restart</label><select id="sysunit"></select>'
              '<button type="button" class="btn ghost" data-act="pi:restart">Restart this part</button></span></div>')
    ctl_j = ('<div class="ctl"><button type="button" class="btn ghost" data-act="jetson:restart-llama">Restart Ask Alex&rsquo;s model</button>'
             '<button type="button" class="btn ghost" data-act="jetson:reboot">Restart the Jetson</button>'
             '<button type="button" class="btn ghost" data-act="jetson:poweroff">Shut down the Jetson</button></div>')
    sec = ('<section class="sysd" data-sys="%s" id="%s"><h2>%s <small>%s</small></h2><div class="kvs" data-f="kv">'
           '<p class="note">Live readings need the system monitor (sys-setup.sh on the Pi).</p></div>'
           '<div class="uchips" data-f="units"></div><div class="sparks" data-f="spark"></div>%s</section>')
    return ('<div id="sysdetail"><h2>Systems</h2><div class="syscards">%s</div><div class="syswarn" id="syswarn" data-all="1" hidden></div>'
            '<p class="sysstatus" id="sysstatus" role="status" hidden></p>'
            '<div class="callout" id="sysclock" hidden><p></p><button type="button" class="btn">Set the clock</button></div>'
            '<p class="callout" id="syshttps" hidden>The buttons need the secure address: open '
            '<a href="https://{{HOSTNAME}}/status/">https://{{HOSTNAME}}/status/</a> (this device needs the library&rsquo;s '
            'certificate first, from <a href="/ca/">/ca/</a>).</p>'
            '<p class="callout" id="sysnopin" hidden>No control PIN is set yet, so the buttons won&rsquo;t work. '
            'On the Pi: bash ~/sys/sys-setup.sh --set-pin</p>' % systems_cards("../") +
            sec % ("pi", "pi", "Pi", "the library computer", ctl_pi) +
            sec % ("jetson", "jetson", "Jetson", "Ask Alex&rsquo;s computer", ctl_j) +
            '<h2>Recent events</h2><div class="kvs" id="sysev"><p class="note">Nothing yet.</p></div></div>')


PIN_SHEET = ('<div class="pinsheet" id="pinsheet" hidden><form class="pinbox" id="pinform" autocomplete="off">'
             '<h2 id="pintitle">Restart?</h2><p id="pintext"></p>'
             '<label for="pin">Control PIN</label><input id="pin" type="password" inputmode="numeric" pattern="[0-9]*" '
             'maxlength="12" autocomplete="off" enterkeyhint="done">'
             '<p class="pinmsg" id="pinmsg" role="alert"></p>'
             '<div class="pinbtns"><button type="button" class="btn ghost" id="pincancel">Cancel</button>'
             '<button type="submit" class="btn" id="pingo">Restart</button></div></form></div>')


def rebuild_kit(live):
    kit = [live[i] for i in C.REBUILD if i in live]
    if not kit:
        return ""
    return ('<h2 id="rebuild">Rebuild kit</h2><p class="note" style="margin:0 0 8px">What it takes to rebuild this library\'s computer: '
            'the operating system image, its software and documentation, plus firmware and installers for the solar '
            'system and radios. Downloads, not reading.</p>'
            '<div class="list">%s</div>' % "".join(row(name(it), it.blurb, it.href, tag(it)) for it in kit))


def english_books(live):
    """Kiwix searches several books at once only when they share a language (the TED talks book is multilingual),
    so a search across books names the English ones explicitly."""
    return sorted(kiwix_name(r) for it in live.values() for r, _ in it.zims if re.search(r"_(en|eng)([_-]|\.)", r.rsplit("/", 1)[-1]))


def render_books(live, shelves):
    """/books/: every Kiwix book, grouped by shelf and searchable, in place of Kiwix's own library page."""
    groups, scopes = [], []
    by = {s["id"]: s for s in shelves}
    for gid, gname, ids in C.SHELF_GROUPS:
        for sid in ids:
            s = by.get(sid)
            if not s:
                continue
            rows, names = [], []
            for it in s["items"]:
                zs = sorted(it.zims, key=lambda f: -f[1])
                for r, sz in zs:
                    t = name(it) if len(zs) == 1 else clean(r.rsplit("/", 1)[-1])
                    d = it.blurb if len(zs) == 1 else name(it)
                    rows.append('<a class="row" href="%s" data-t="%s"><span class="n">%s</span><span class="d">%s</span>'
                                '<span class="k">%s</span></a>' % (esc(kiwix_url(r)), esc((t + " " + d).lower()), esc(t), esc(d), gb(sz)))
                    if re.search(r"_(en|eng)([_-]|\.)", r.rsplit("/", 1)[-1]):
                        names.append(kiwix_name(r))
            if rows:
                groups.append('<section class="g-%s bk"><h3 class="sub">%s</h3><div class="list">%s</div></section>' % (gid, esc(s["name"]), "".join(rows)))
                if names:
                    scopes.append((s["name"], names))
    allen = english_books(live)
    opts = '<option value="all">All books</option>' + "".join('<option value="%d">%s</option>' % (i, esc(n)) for i, (n, _) in enumerate(scopes))
    data = json.dumps({"all": allen, "shelves": [ns for _, ns in scopes]}, separators=(",", ":"))
    n_books = sum(len(it.zims) for it in live.values())
    body = (crumb("../", []) + '<h1>Books</h1><p class="lede">All %d Kiwix books in the library: encyclopedias, dictionaries, '
            'medical references, courses and more. Each opens in the reader, with a search box for that book.</p>' % n_books +
            '<h2 style="margin-top:8px">Search inside the books</h2>'
            '<form class="search" id="kform"><label class="field">%s<span class="vh">Words to find inside the books</span>'
            '<input id="kq" type="search" placeholder="Words inside the books" autocomplete="off"></label>'
            '<button type="submit">Search</button></form>'
            '<div class="scope"><label class="vh" for="kscope">Which books</label><select id="kscope" class="kscope">%s</select></div>'
            '<p class="note">Searching every book at once takes a little while on the Pi; picking one shelf is quicker.</p>'
            '<h2>Find a book</h2><form class="search" onsubmit="return false"><label class="field">%s<span class="vh">Filter the list</span>'
            '<input id="bq" type="search" placeholder="Filter by title" autocomplete="off"></label></form>'
            '<div id="books">%s</div><p class="note" id="none" hidden>No book titles match.</p>'
            '<p class="note"><a href="/kiwix/?library=1">Kiwix\'s own library page</a> lists the same books with Kiwix\'s filters.</p>') % (
        ic("search", 22), opts, ic("search", 22), "".join(groups))
    css = ('<style>.kscope{min-height:44px;padding:0 12px;border-radius:10px;border:1px solid var(--rule);background:var(--ink1);color:var(--paper);'
           'font:15px var(--sans);max-width:100%} .bk .list{border-top:0}</style>')
    js = ('<script>(function(){var D=%s;var f=document.getElementById("kform");var q0=new URLSearchParams(location.search).get("q");'
          'if(q0)document.getElementById("kq").value=q0;f.addEventListener("submit",function(e){e.preventDefault();'
          'var q=document.getElementById("kq").value.trim();if(!q)return;var v=document.getElementById("kscope").value;'
          'var ns=v==="all"?D.all:D.shelves[+v];location.href="/kiwix/search?"+ns.map(function(n){return "books.name="+encodeURIComponent(n)}).join("&")'
          '+"&pattern="+encodeURIComponent(q)});var b=document.getElementById("bq");b.addEventListener("input",function(){'
          'var w=b.value.toLowerCase().split(/\\s+/).filter(Boolean),any=false;document.querySelectorAll("#books .row").forEach(function(r){'
          'var ok=w.every(function(x){return r.dataset.t.indexOf(x)>=0});r.hidden=!ok;any=any||ok});'
          'document.querySelectorAll("#books section").forEach(function(s){s.hidden=!s.querySelector(".row:not([hidden])")});'
          'document.getElementById("none").hidden=any})})();</script>\n') % data
    return page("Books — Alexandria", css + body, 1, scripts=js)



def render_start(stats):
    """/start/: plain words for someone who finds the box and knows nothing about it (tracker APP-07)."""
    def li(rows):
        return '<ul class="guide">%s</ul>' % "".join("<li>%s</li>" % r for r in rows)
    body = (crumb("../", [("Start here", None, False)]) +
            '<h1>Start here</h1>'
            '<p class="lede">Alexandria is a library of books, manuals, maps and tools kept on a small computer in this case. '
            'It needs no internet, no account and no app, and it sends nothing anywhere. Everything below works as it is.</p>'
            '<h2>If someone is hurt or in danger</h2>' + li([
                '<a href="../shelf/med/">Medical</a>: first aid, bleeding control, illness and drugs. The first three items on the shelf answer most questions.',
                '<a href="../shelf/fire/">Fire, rescue and hazmat</a>: the Emergency Response Guidebook for chemical spills, and wildfire and rescue guides.',
                '<a href="../shelf/security/">Security and disasters</a>: earthquake, flood, wildfire, volcano, nuclear attack and civil unrest.',
                '<a href="../ask/">Ask Alex</a>: type a question in plain words and get a short answer from the library, with its sources numbered. '
                'Alex can be wrong: open the sources before acting on anything that matters.']) +
            '<h2>Finding things</h2>' + li([
                '<b>Search</b> on the home page finds titles. Switch it to <b>Inside the books</b> to search the words inside every book and document.',
                'The shelves are in four groups: <b>Emergency</b>, <b>Homestead</b> (water, power, weather, food, repair), '
                '<b>In The Field</b> (maps and radio) and <b>Reference and Reading</b> (encyclopedia, law, learning, literature, history).',
                'The <a href="../map/">map</a> works with no internet: aerial photos, topographic maps, streets, nautical charts and flood zones.',
                '<a href="../tools/">Tools</a> has calculators: water treatment, canning, drug doses by weight, battery and solar, radio, tides and more.',
                'Older books (many from before 1930) are here for skills. Their advice on medicine, canning times and chemicals can be unsafe: '
                'use the modern guides first, which are listed at the top of each shelf.']) +
            '<h2>Connecting another phone or tablet</h2>' + li([
                'Join the WiFi called <b>Alexandria Library</b>. It has no password.',
                'A page may open by itself. If not, open the web browser and go to <b>{{HOSTNAME}}</b> (or <b>{{AP_ADDR}}</b>).',
                'If the phone warns that the WiFi has no internet, choose to stay connected. If pages still don\'t load, turn off mobile data.',
                'Showing your own location on the map, and pointing at the sky, need the library\'s certificate: open '
                '<a href="/ca/">{{HOSTNAME}}/ca/</a>, follow the steps, then use <b>https://{{HOSTNAME}}</b>. Everything else works without it.']) +
            '<h2>Keeping it running</h2>' + li([
                'It runs from the 12-volt lead in the case (a car, boat or house battery), drawing about 1 amp.',
                '<b>To turn it off:</b> press the white power button on the computer <b>once, briefly</b>. Do not hold it down. '
                'Wait for the green light to stop flickering, count to ten, then disconnect the power.',
                '<b>To turn it on:</b> connect the power, or press the button once if it is already connected. Give it about a minute.',
                'The <a href="../status/">System page</a> shows how full the drive is and whether every file still matches its checksum.']) +
            '<p class="note">Content last built %s.</p>') % D.esc(stats["date_long"])
    return page("Start here — Alexandria", body, 1, g="read", tab="home")


def render_tools(live):
    cards = "".join('<a class="tcard g-%s" href="%s">%s<span class="n">%s</span><span class="d">%s</span></a>' % (
        g, esc(h), ic(i, 24), esc(n), esc(d)) for i, n, d, h, g in C.TOOL_CARDS)
    order = ["emer", "home", "way", "read"]
    groups = sorted(C.CALC_GROUPS, key=lambda g: order.index(C.CALC_GROUP_COLOR.get(g[0], "read")))
    calcs = "".join('<div class="cg g-%s"><div class="gn"><a href="%s">%s</a></div><div class="ci">%s</div></div>' % (
        C.CALC_GROUP_COLOR.get(name, "read"), esc(ph), esc(name), "".join('<a href="%s">%s</a>' % (esc(h), esc(t)) for t, h in cs))
        for name, ph, cs in groups)
    lib = "".join('<a class="tcard" href="%s">%s<span class="n">%s</span><span class="d">%s</span></a>' % (esc(h), ic(i, 24), esc(n), esc(d)) for i, n, d, h in [
        ("books", "All books", "Every Kiwix book, by shelf, and search inside them", "/books/"), ("files", "All files", "Every folder on the drive", "/files/"),
        ("status", "System", "Space, checksums, temperature", "../status/"), ("tools", "Rebuild kit", "OS image, software, installers", "../status/#rebuild")])
    body = (crumb("../", []) + '<h1>Tools</h1><p class="lede">Everything here works with no internet. Calculators are grouped the same way as the shelves.</p>'
            '<div class="tgrid">%s</div><h2>Calculators</h2><div class="calcs">%s</div><h2>The library itself</h2><div class="tgrid">%s</div>') % (
        cards, calcs, lib)
    return page("Tools — Alexandria", body, 1, tab="tools")


# ---------------------------------------------------------------- data files
def files_json(it):
    rows = []
    for rel, size in it.files:
        t, y = file_title(it.id, rel)
        rows.append([t, y or "", size, rel, facet(it.id, rel, t, y)])
    rows.sort(key=lambda r: natkey(r[0]))
    return rows


def search_json(live, shelves):
    shelf_name = {s["id"]: s["name"] for s in shelves}
    items = [[it.title, it.blurb, it.href, shelf_name.get(it.shelf, ""), it.meta().replace("&middot;", "·")]
             for it in live.values()]
    files = []
    for it in live.values():
        if it.kind in ("collection", "list", "data") or (it.kind == "doc"):
            for rel, size in it.files:
                t, y = file_title(it.id, rel)
                files.append([t, y or "", files_url(rel), it.id])   # search.js routes PDFs/e-books to the readers
    names = {it.id: short_title(it) for it in live.values()}
    shelves_of = {it.id: shelf_name.get(it.shelf, "") for it in live.values()}
    seen = set()
    for t, h in C.CALCS:                       # calculators are found by the search too
        if (t, h) not in seen:
            seen.add((t, h))
            items.append([t + " (calculator)", "Works offline on the library.", h, "Tools", "Calculator"])
    items.append(["Start here: how to use the library", "What this is, emergencies, connecting a phone, turning it off.",
                  "/start/", "Library", "Guide"])
    return {"items": items, "files": files, "names": names, "shelf": shelves_of, "kiwix_en": english_books(live)}


# ---------------------------------------------------------------- write
def write(out, rel, text):
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = S.fill(text).encode("utf-8")                # {{SITE_A}} and friends -> this site's values
    with open(path, "wb") as f:
        f.write(data)
    with gzip.open(path + ".gz", "wb", compresslevel=9) as f:
        f.write(data)


TEXT_EXT = (".html", ".js", ".mjs", ".css", ".json", ".ftl", ".svg", ".bcmap", ".pfb", ".ttf", ".icc", ".wasm")


def copy_tree(src, out, dest):
    """Copy a folder into the site byte for byte, with a .gz beside each file worth compressing.
    Files the source no longer has are removed, so an upgrade leaves nothing stale behind."""
    target = os.path.join(out, dest)
    keep = set()
    for root, dirs, files in os.walk(src):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), src)
            path = os.path.join(target, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(os.path.join(root, name), "rb") as f:
                data = f.read()
            with open(path, "wb") as f:
                f.write(data)
            keep.add(path)
            if name.lower().endswith(TEXT_EXT) and len(data) > 1024:
                with gzip.open(path + ".gz", "wb", compresslevel=9) as f:
                    f.write(data)
                keep.add(path + ".gz")
    for root, dirs, files in os.walk(target):
        if dest == "read" and root == target:
            dirs[:] = [d for d in dirs if d != "foliate"]   # copied separately, from vendor/foliate
        for name in files:
            p = os.path.join(root, name)
            if p not in keep:
                os.remove(p)


CALC_GROUP_OF = {"fire-ems.html": "emer", "druglabel.html": "emer", "farm.html": "home", "field.html": "home",
                 "power.html": "home", "nav.html": "way", "radio.html": "way", "morse.html": "way", "units.html": "read"}


def restyle_calcs(out):
    """Give the calculator pages (site/calcs, installed from the calcs packages) the November 2026 look: the shared
    calculator stylesheet, the trail back to Tools in place of the old header line, and the bottom bar.
    Done in place and only once per page (the marker comment), so a newly installed page is picked up next build."""
    d = os.path.join(out, "calcs")
    if not os.path.isdir(d):
        return 0
    mark = "<!-- alx-design 2026-11 -->"
    done = 0
    for name in sorted(os.listdir(d)):
        if not name.endswith(".html"):
            continue
        path = os.path.join(d, name)
        text = open(path, encoding="utf-8").read()
        if mark in text or "</head>" not in text:
            continue
        g = CALC_GROUP_OF.get(name, "read")
        trail = ('<nav class="crumb" aria-label="Where you are"><a href="/">%s</a><span>/</span><a href="/tools/">Tools</a></nav>'
                 % D.HOME_NAME)
        text = text.replace("</head>", '<link rel="stylesheet" href="/assets/alx-calc.css">\n%s\n</head>' % mark, 1)
        text, n = re.subn(r'<p class="kicker">.*?</p>', trail, text, count=1, flags=re.S)
        if not n:
            text = re.sub(r"(<header[^>]*>)", r"\1" + trail, text, count=1)
        text = re.sub(r"<body([^>]*)>", lambda m: '<body%s class="g-%s">' % (re.sub(r'\s*class="[^"]*"', "", m.group(1)), g), text, count=1)
        text = text.replace("practise", "practice")                     # American spelling on the tablets
        text = text.replace("</body>", D.tabbar("tools") + "\n</body>", 1)
        write(out, "calcs/" + name, text)
        done += 1
    return done


def add_theme(out):
    """Day/Night (13 Nov 2026): the calculator pages load assets/theme.js like every other page. Done in place and
    once per page, like restyle_calcs. The map, games, weather and Mail pages carry the line themselves; the
    night sky doesn't get it (it stays dark)."""
    d = os.path.join(out, "calcs")
    tag = '<script src="/assets/theme.js"></script>'
    done = 0
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not name.endswith(".html"):
            continue
        text = open(os.path.join(d, name), encoding="utf-8").read()
        if "assets/theme.js" in text or "</head>" not in text:
            continue
        write(out, "calcs/" + name, text.replace("</head>", tag + "\n</head>", 1))
        done += 1
    return done


APP_PAGES = {"sky/index.html": "#6db3d9", "map/index.html": "#6db3d9"}      # page in site/ -> its group color


TABBAR_RE = re.compile(r'<div class="tabbar"><nav aria-label="Main">.*?</nav></div>', re.S)
TABBAR_PAGES = {"calcs": "tools", "map/index.html": "maps"}     # pages outside the catalog that carry the bottom bar
CRUMB_HOME_RE = re.compile(r'(<nav class="crumb" aria-label="Where you are"><a href="[^"]*">)[^<]*</a>')


def sync_tabbars(out):
    """Pages outside the catalog keep a copy of the bottom bar (calculators: restyle_calcs; the map: build_map.py).
    Rewrite each copy from design.TABS at every build, so a change to the bar reaches them too (Mail, 3 Nov 2026)."""
    cols = "repeat(%d, 1fr)" % len(D.TABS)
    paths = []
    for rel, tab in TABBAR_PAGES.items():
        full = os.path.join(out, rel)
        if os.path.isdir(full):
            paths += [(rel + "/" + n, tab) for n in sorted(os.listdir(full)) if n.endswith(".html")]
        elif os.path.isfile(full):
            paths.append((rel, tab))
    done = 0
    for rel, tab in paths:
        text = open(os.path.join(out, rel), encoding="utf-8").read()
        new = TABBAR_RE.sub(lambda m: D.tabbar(tab), text)
        new = CRUMB_HOME_RE.sub(lambda m: m.group(1) + D.HOME_NAME + "</a>", new, count=1)   # the top-left name
        new = re.sub(r"(\.tabbar nav\s*\{[^}]*grid-template-columns:\s*)repeat\(\d+,\s*1fr\)", r"\g<1>" + cols, new)
        if new != text:
            write(out, rel, new)
            done += 1
    return done


def check_home_name(out):
    """Report any page under site/ whose top-left trail doesn't start with design.HOME_NAME (3 Nov 2026)."""
    bad = []
    for root, dirs, files in os.walk(out):
        dirs[:] = [d for d in dirs if d not in ("pdfjs", "vendor", "build")]
        for n in files:
            if n.endswith(".html"):
                path = os.path.join(root, n)
                with open(path, encoding="utf-8", errors="replace") as f:
                    m = CRUMB_HOME_RE.search(f.read())
                if m and not m.group(0).endswith(">%s</a>" % D.HOME_NAME):
                    bad.append(os.path.relpath(path, out))
    if bad:
        print("WARNING: %d page(s) don't say %s at the top left: %s" % (len(bad), D.HOME_NAME, ", ".join(bad[:10])))
    return bad


def restyle_apps(out):
    """Night sky and the map (static pages in site/, from their own packages): the November 2026 colors and fonts,
    linked in once per page (marker comment). Their layouts are left alone."""
    mark = "<!-- alx-design 2026-11 -->"
    done = 0
    for rel, color in APP_PAGES.items():
        path = os.path.join(out, rel)
        if not os.path.isfile(path):
            continue
        text = open(path, encoding="utf-8").read()
        if mark in text or "</head>" not in text:
            continue
        sel = ':root,:root:not([data-theme="light"]),:root[data-theme="dark"]'
        css = ('<link rel="stylesheet" href="/assets/alx-apps.css"><style>%s{--tape:%s;--accent:%s;'
               '--tint:color-mix(in srgb,%s 13%%,#1b2c40)}</style>' % (sel, color, color, color))
        write(out, rel, text.replace("</head>", "%s\n%s\n</head>" % (css, mark), 1))
        done += 1
    return done


def stats_for(live, staging, inv_path, unclaimed):
    n_files = sum(len(it.files) for it in live.values())
    total = sum(it.size for it in live.values())
    zims = sum(len(it.zims) for it in live.values())
    manifest = os.path.join(staging, "MANIFEST.sha256")
    covered = None
    if os.path.exists(manifest):
        covered = sum(1 for _ in open(manifest, encoding="utf-8", errors="replace"))
    pnw = live.get("pnw")
    todo = ""
    if covered is None:
        sum_label, sum_cls = "NOT FOUND", "warn"
    else:
        sum_label, sum_cls = "%s FILES" % num(covered), "ok"
    today = datetime.date.today()
    return dict(items=len(live), files=n_files, bytes=total, zims=zims,
                date=today.isoformat(), date_long="%d %s %d" % (today.day, today.strftime("%B"), today.year), sum_label=sum_label, sum_cls=sum_cls,
                health="ALL NOMINAL" if covered else "CHECK", health_cls="ok" if covered else "warn", todo=todo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--staging", default=S.STAGING)                    # site.local.env: ALX_STAGING
    ap.add_argument("--inventory")
    ap.add_argument("--out")
    a = ap.parse_args()
    out = a.out or os.path.join(a.staging, "site")
    inv = read_inventory(a.staging, a.inventory)
    live, shelves, unclaimed = build_model(inv)
    stats = stats_for(live, a.staging, a.inventory, unclaimed)
    by_id = {s["id"]: s for s in shelves}

    os.makedirs(out, exist_ok=True)
    for d in ("shelf", "item"):            # these are wholly generated: clear stale pages
        shutil.rmtree(os.path.join(out, d), ignore_errors=True)
    assets = os.path.join(HERE, "assets")
    for name in os.listdir(assets):
        if os.path.isfile(os.path.join(assets, name)):
            with open(os.path.join(assets, name), encoding="utf-8") as f:
                write(out, "assets/" + name, f.read())
    copy_tree(os.path.join(assets, "fonts"), out, "assets/fonts")      # the page fonts, stored on the Pi
    # the readers: e-book reader at /read/ (foliate-js), PDF viewer at /pdfjs/ (PDF.js)
    for src, dest in (("reader", "read"), ("vendor/foliate", "read/foliate"), ("vendor/pdfjs", "pdfjs")):
        copy_tree(os.path.join(HERE, src), out, dest)

    write(out, "index.html", render_home(live, shelves, stats))
    import radio
    rj, rs = radio.build(a.staging)
    write(out, "radio/radio.json", rj)
    write(out, "radio/index.html", radio.REDIRECT)        # the finder moved to the Comms & Radio shelf
    print("radio finder: %(rows)d channels (%(rr)d public safety, %(repeaters)d repeaters, %(located)d of them placed in a "
          "county, %(plans)d channel-plan entries), %(systems)d trunked systems" % rs)
    for s in shelves:
        if s["items"]:
            write(out, "shelf/%s/index.html" % s["id"], render_shelf(s, live))
    for old, new in getattr(C, "SHELF_MOVED", {}).items():          # old shelf addresses forward to the new shelf
        write(out, "shelf/%s/index.html" % old, D.redirect("../%s/" % new, by_id[new]["name"]))
    for it in live.values():
        if it.kind in ("zims", "list", "data", "collection", "site", "start"):
            write(out, "item/%s/index.html" % it.id, render_item(it, by_id[it.shelf], live))
            if it.kind == "collection":
                write(out, "item/%s/files.json" % it.id, json.dumps(
                    {"facet": C.FACETS.get(it.id, (None, None))[1], "unit": it.unit.lower(),
                     "rows": files_json(it)}, separators=(",", ":"), ensure_ascii=False))
    write(out, "search/index.html", render_search(stats, live))
    write(out, "search/advanced/index.html", ADV_REDIRECT)           # 2 Nov: part of Search now (?t=text keeps old links working)
    import ask_page                                       # Ask Alex (ask.py on the Pi)
    write(out, "ask/index.html", ask_page.render(page))
    write(out, "search/search.json", json.dumps(search_json(live, shelves), separators=(",", ":"), ensure_ascii=False))
    write(out, "status/index.html", render_status(shelves, stats, live))
    write(out, "tools/index.html", render_tools(live))
    write(out, "start/index.html", render_start(stats))
    import extras                          # the 2 Nov 2026 tools (APP-14 to APP-16)
    extras.write_all(out, write, stats)
    write(out, "books/index.html", render_books(live, shelves))
    n = restyle_apps(out)
    if n:
        print("night sky and map pages given the new colors: %d" % n)
    n = restyle_calcs(out)
    if n:
        print("calculator pages given the new design: %d" % n)
    n = add_theme(out)
    if n:
        print("calculator pages given the Day/Night colors: %d" % n)
    n = sync_tabbars(out)
    if n:
        print("bottom bar and top-left name brought up to date on %d calculator / map pages" % n)
    check_home_name(out)
    write(out, "calc/index.html", D.redirect("../tools/", "Tools"))         # the calculators page became Tools

    print("built %d items on %d shelves, %s files, %s" % (
        len(live), sum(1 for s in shelves if s["items"]), num(stats["files"]), gb(stats["bytes"])))
    for s in shelves:
        print("  %-24s %3d items  %9s" % (s["name"], len(s["items"]), gb(s["size"])))
    big = sorted(unclaimed, key=lambda f: -f[1])
    with open(os.path.join(HERE, "unassigned.txt"), "w", encoding="utf-8") as f:
        for rel, size in big:
            f.write("%s\t%s\n" % (gb(size), rel))
    print("%d files belong to no item (largest first in catalog/unassigned.txt)" % len(unclaimed))
    for rel, size in big[:12]:
        print("  %9s  %s" % (gb(size), rel))


if __name__ == "__main__":
    main()
