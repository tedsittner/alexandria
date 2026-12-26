#!/usr/bin/env python3
"""Give the saved pnwhandbooks.org mirror an offline search, and stop its pages calling the live site.

The handbooks' own search boxes (the "Search all handbooks" box and every "Quick find") ask pnwhandbooks.org's server,
so on the library they fail, and Drupal's autocomplete pops up "An AJAX HTTP request terminated abnormally" at every
keystroke. This adds three files at the top of the mirror:

    alx-search.json   the title, folder and path of every saved page (pagination and print copies left out)
    alx-search.html   an offline search over those titles, grouped by handbook
    alx-offline.js    loaded by every page: removes the autocomplete (so no more pop-ups), quiets Drupal's AJAX
                      error box, and sends both kinds of search box to alx-search.html (a Quick find searches its own
                      section first, with a link to search everything)

and adds one <script> line, just before </body>, to every saved page. Pages already copied to
/mnt/workbench/work/pnw/originals keep that copy (the true original); any page without one is copied there first.
MANIFEST.sha256 is updated for every changed or new file. Running it again changes nothing.

    python3 pnw-offline.py          PREVIEW: counts what it would do, changes nothing
    python3 pnw-offline.py --go     does it
"""
import hashlib, html, json, os, re, shutil, sys, time
from urllib.parse import quote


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

HOST = "pnwhandbooks.org"
STAGING = os.environ.get("ALX_STAGING", _ALX_STAGING)
MIRROR_REL = "reference/pnwhandbooks/" + HOST
ROOT = os.path.join(STAGING, MIRROR_REL)
WORK = os.environ.get("ALX_PNWWORK", _ALX_WORKBENCH + "/work/pnw")
ORIG = os.path.join(WORK, "originals")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")
MARK = "alx-offline.js"

HANDBOOKS = {"insect": "Insect Management Handbook", "plantdisease": "Plant Disease Management Handbook",
             "weed": "Weed Management Handbook", "pesticide-safety": "Pesticide safety"}
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.I | re.S)
TAGS = re.compile(r"<[^>]+>")
SKIP_TITLES = ("page not found", "access denied", "just a moment")

JS = r"""/* Alexandria: the PNW handbooks work offline. Added by pnw-offline.py; the pages are otherwise as saved. */
(function () {
  var me = document.currentScript, root = me ? me.src.replace(/alx-offline\.js[^\/]*$/, "") : "";
  // 1. There is no server here: take out Drupal's autocomplete (each keystroke asked pnwhandbooks.org) and its error box.
  var i, ac = document.querySelectorAll("input.autocomplete");
  for (i = 0; i < ac.length; i++) ac[i].parentNode.removeChild(ac[i]);
  var fa = document.querySelectorAll(".form-autocomplete");
  for (i = 0; i < fa.length; i++) { fa[i].classList.remove("form-autocomplete"); fa[i].setAttribute("autocomplete", "off"); }
  function quiet() { if (window.Drupal) Drupal.displayAjaxError = function (m) { if (window.console) console.warn(m); }; }
  quiet(); document.addEventListener("DOMContentLoaded", quiet);
  // 2. Every search box goes to the library's offline title search.
  function section(form) {
    try {
      var u = new URL(form.getAttribute("action") || "", location.href), r = new URL(root);
      if (u.href.indexOf(r.href) !== 0) return "";
      return decodeURIComponent(u.pathname.slice(r.pathname.length)).replace(/@.*$/, "").replace(/\.html?$/, "").replace(/\/index$/, "");
    } catch (e) { return ""; }
  }
  var boxes = document.querySelectorAll("form input[type=text], form input[type=search]");
  for (i = 0; i < boxes.length; i++) {
    var f = boxes[i].form;
    if (f && f.id === "search-block-form") boxes[i].placeholder = "Search all handbooks (titles, offline)";
    else if (f && !boxes[i].placeholder) boxes[i].placeholder = "Find by name (offline)";
  }
  function go(f, e) {
    var t = f.querySelector("input[type=text], input[type=search]");
    if (!t || !root) return;
    e.preventDefault(); e.stopPropagation();
    var s = f.id === "search-block-form" ? "" : section(f);
    location.href = root + "alx-search.html?q=" + encodeURIComponent(t.value.trim()) + (s ? "&in=" + encodeURIComponent(s) : "");
  }
  document.addEventListener("submit", function (e) { go(e.target, e); }, true);
  // Drupal can also run a search from a button press or Enter without a real submit: catch those first.
  function onButton(e) {
    var b = e.target.closest && e.target.closest("input[type=submit], button");
    if (!b || !b.form || !b.form.querySelector("input[type=text], input[type=search]")) return;
    if (/reset/i.test(b.value || b.textContent || "")) {
      e.preventDefault(); e.stopPropagation();
      var ts = b.form.querySelectorAll("input[type=text], input[type=search]");
      for (var k = 0; k < ts.length; k++) ts[k].value = "";
      return;
    }
    go(b.form, e);
  }
  document.addEventListener("mousedown", onButton, true);
  document.addEventListener("click", onButton, true);
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    if (e.key === "Enter" && t && t.form && /^(text|search)$/i.test(t.type || "")) go(t.form, e);
  }, true);
})();
"""

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Search the PNW handbooks</title>
<style>
:root{--bg:#f6f7f5;--card:#fff;--ink:#1d2a22;--muted:#5d6b62;--line:#d9dfd9;--accent:#2d6a3e}
@media (prefers-color-scheme:dark){:root{--bg:#121714;--card:#1a211c;--ink:#e2e9e3;--muted:#98a69c;--line:#2c362f;--accent:#7cc48f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:860px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:24px;margin:0 0 4px}.sub{color:var(--muted);font-size:14px;margin:0 0 16px}
form{display:flex;gap:8px;flex-wrap:wrap}input[type=search]{flex:1 1 240px;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink)}
button,select{font:inherit;padding:10px 14px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink)}
button{background:var(--accent);border-color:var(--accent);color:#fff;cursor:pointer}
.scope{margin:12px 0 4px;font-size:14px;color:var(--muted)}.scope a{color:var(--accent)}
h2{font-size:17px;margin:22px 0 6px;padding-bottom:4px;border-bottom:2px solid var(--line)}
ol{list-style:none;margin:0;padding:0}li{padding:7px 0;border-bottom:1px solid var(--line)}
li a{color:var(--accent);text-decoration:none;font-weight:600}li a:hover{text-decoration:underline}
.crumb{display:block;color:var(--muted);font-size:13px}.none{color:var(--muted);margin-top:18px}
.home{display:inline-block;margin-bottom:14px;color:var(--accent);text-decoration:none;font-size:14px}
</style></head><body><div class="wrap">
<a class="home" href="index.html">&larr; PNW handbooks home</a>
<h1>Search the PNW handbooks</h1>
<p class="sub">Works offline: finds pages by their title (pest, disease, weed, crop or host names, glossary terms). The live site's full-text search needs the internet.</p>
<form id="f"><input type="search" id="q" name="q" placeholder="e.g. canada thistle, codling moth, apple scab" autofocus>
<select id="in" name="in" aria-label="Where to search"><option value="">All handbooks</option></select><button>Search</button></form>
<div id="out"></div>
</div>
<script>
(function(){
  var P = new URLSearchParams(location.search), q = P.get("q") || "", scope = P.get("in") || "", data = null;
  var qi = document.getElementById("q"), si = document.getElementById("in"), out = document.getElementById("out");
  qi.value = q;
  function norm(s){ return (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, " ").trim(); }
  function esc(s){ return String(s).replace(/[&<>"]/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]; }); }
  function href(p){ return p.split("/").map(encodeURIComponent).join("/"); }
  function run(){
    var words = norm(q).split(" ").filter(Boolean), hits = [], inScope = [];
    if (!words.length){ out.innerHTML = '<p class="none">Type a name and press Search.</p>'; return; }
    for (var i = 0; i < data.pages.length; i++){
      var p = data.pages[i], hay = p[3];
      var ok = true; for (var w = 0; w < words.length; w++) if (hay.indexOf(words[w]) < 0){ ok = false; break; }
      if (!ok) continue;
      hits.push(p); if (scope && (p[1] + "/").indexOf(scope + "/") === 0) inScope.push(p);
    }
    var list = scope ? inScope : hits, html = "";
    if (scope){
      html += '<p class="scope">In <b>' + esc(scope.replace(/\//g, " › ").replace(/-/g, " ")) + "</b>: " + inScope.length + " found. " +
        (hits.length > inScope.length ? '<a href="?q=' + encodeURIComponent(q) + '">Search all handbooks (' + hits.length + ")</a>" : "") + "</p>";
    } else html += '<p class="scope">' + hits.length + " found" + (hits.length > 400 ? " (first 400 shown; add a word to narrow it)" : "") + "</p>";
    var groups = {}, order = [];
    list.slice(0, 400).forEach(function(p){ var g = data.books[p[1].split("/")[0]] || "Glossary and general"; if (!groups[g]){ groups[g] = []; order.push(g); } groups[g].push(p); });
    order.forEach(function(g){
      html += "<h2>" + esc(g) + "</h2><ol>" + groups[g].map(function(p){
        return '<li><a href="' + href(p[2]) + '">' + esc(p[0]) + '</a><span class="crumb">' + esc(p[1].split("/").slice(1).join(" › ").replace(/-/g, " ")) + "</span></li>";
      }).join("") + "</ol>";
    });
    if (!list.length) html += '<p class="none">Nothing with those words in its title. Try fewer words, the common name, or part of the Latin name.</p>';
    out.innerHTML = html;
  }
  fetch("alx-search.json").then(function(r){ return r.json(); }).then(function(d){
    data = d;
    Object.keys(d.books).forEach(function(k){ var o = document.createElement("option"); o.value = k; o.textContent = d.books[k]; si.appendChild(o); });
    if (scope && !d.books[scope]){ var o = document.createElement("option"); o.value = scope; o.textContent = "This section: " + scope.split("/").pop().replace(/-/g, " "); si.appendChild(o); }
    si.value = scope; run();
  }).catch(function(){ out.innerHTML = '<p class="none">The search list (alx-search.json) could not be loaded.</p>'; });
  document.getElementById("f").addEventListener("submit", function(e){
    e.preventDefault(); var u = "?q=" + encodeURIComponent(qi.value.trim()) + (si.value ? "&in=" + encodeURIComponent(si.value) : "");
    history.replaceState(null, "", u); q = qi.value.trim(); scope = si.value; if (data) run();
  });
})();
</script></body></html>
"""


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def title_of(text):
    m = TITLE.search(text)
    t = html.unescape(TAGS.sub("", m.group(1))).strip() if m else ""
    t = re.split(r"\s+\|\s+", t)[0].strip()
    if not t:
        m = H1.search(text)
        t = html.unescape(TAGS.sub("", m.group(1))).strip() if m else ""
    return re.sub(r"\s+", " ", t)


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def main():
    go = "--go" in sys.argv
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    if not os.path.isdir(ROOT):
        sys.exit("STOP: %s is missing" % ROOT)
    t0 = time.time()
    pages, entries, todo = 0, [], []
    for d, dirs, files in os.walk(ROOT):
        if os.path.relpath(d, ROOT) == ".":
            dirs[:] = [x for x in dirs if x not in ("cdn-cgi",)]
        for f in files:
            if not re.search(r"\.html?$", f, re.I) or f.startswith("alx-"):
                continue
            full = os.path.join(d, f)
            rel = os.path.relpath(full, ROOT)
            pages += 1
            text = open(full, "rb").read().decode("utf-8", "surrogateescape")
            if MARK not in text and re.search(r"</body>", text, re.I):
                todo.append(rel)
            # search list: real pages only (no pagination copies, print copies or theme files)
            if "@" in f or rel.startswith(("sites/", "node/", "profiles/", "misc/", "modules/")) or rel.endswith("/print.html"):
                continue
            t = title_of(text)
            if not t or t.lower().startswith(SKIP_TITLES):
                continue
            folder = re.sub(r"\.html?$", "", rel.replace(os.sep, "/"))
            folder = folder.rsplit("/", 1)[0] if "/" in folder else (folder if folder in HANDBOOKS else "")
            path = rel.replace(os.sep, "/")
            entries.append([t, folder or "general", path, norm(t + " " + path.replace("/", " ").replace("-", " ").rsplit(".", 1)[0])])
    entries.sort(key=lambda e: (e[1], e[0].lower()))
    seen, uniq = set(), []
    for e in entries:
        if e[2] not in seen:
            seen.add(e[2])
            uniq.append(e)
    print("== %s" % ("DONE" if go else "PREVIEW (nothing changed; run with --go to do it)"))
    print("  %d saved pages; %d get the offline script; %d pages in the search list" % (pages, len(todo), len(uniq)))
    by = {}
    for e in uniq:
        k = HANDBOOKS.get(e[2].split("/")[0], "Glossary and general")
        by[k] = by.get(k, 0) + 1
    for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
        print("    %-36s %6d" % (k, v))
    if not go:
        return

    changed = []
    for rel in todo:
        full = os.path.join(ROOT, rel)
        text = open(full, "rb").read().decode("utf-8", "surrogateescape")
        depth = rel.replace(os.sep, "/").count("/")
        tag = '<script src="%s%s"></script>\n' % ("../" * depth, MARK)
        i = text.lower().rfind("</body>")
        new = text[:i] + tag + text[i:]
        keep = os.path.join(ORIG, rel)
        if not os.path.exists(keep):
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copy2(full, keep)
        tmp = full + ".alxtmp"
        with open(tmp, "wb") as fh:
            fh.write(new.encode("utf-8", "surrogateescape"))
        shutil.copymode(full, tmp)
        os.replace(tmp, full)
        changed.append(rel.replace(os.sep, "/"))
    books = {k: v for k, v in HANDBOOKS.items() if any(e[2].startswith(k + "/") for e in uniq)}
    new_files = {"alx-offline.js": JS, "alx-search.html": PAGE,
                 "alx-search.json": json.dumps({"books": books, "pages": uniq}, ensure_ascii=False, separators=(",", ":"))}
    for name, body in new_files.items():
        with open(os.path.join(ROOT, name), "w", encoding="utf-8") as fh:
            fh.write(body)
        changed.append(name)

    prefix = MIRROR_REL + "/"
    lines = open(MANIFEST, encoding="utf-8", errors="surrogateescape").read().splitlines()
    want = {prefix + r: sha256(os.path.join(ROOT, r)) for r in changed}
    out, done = [], set()
    for ln in lines:
        key = ln[66:] if len(ln) > 66 and ln[64:66] == "  " else None
        if key in want:
            out.append(want[key] + "  " + key)
            done.add(key)
        else:
            out.append(ln)
    out += [want[k] + "  " + k for k in want if k not in done]
    with open(MANIFEST + ".part", "w", encoding="utf-8", errors="surrogateescape") as fh:
        fh.write("\n".join(out) + "\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    with open(os.path.join(WORK, "offline-topush.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(prefix + c for c in changed) + "\n")
    print("  %d pages got the script; 3 files added (alx-search.html, alx-search.json %.1f MB, alx-offline.js); manifest updated, %.0f min"
          % (len(changed) - 3, os.path.getsize(os.path.join(ROOT, "alx-search.json")) / 1e6, (time.time() - t0) / 60))


if __name__ == "__main__":
    main()
