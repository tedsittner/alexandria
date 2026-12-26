#!/usr/bin/env python3
"""Alexandria map search: answers the map page's search box from the place index.

Runs on the Pi as the 'mapsearch' system user (mapsearch.service), on 127.0.0.1:8098 behind nginx at /api/mapsearch/.
Python standard library only; opens the index read-only. The index is built on the workbench by
maps/bigmap/bigmap-build.sh search (search_build.py) and pushed to /srv/library/maps/search/places.sqlite.
Endpoints (GET, JSON):

  /api/mapsearch/info                          entries, build date, sources
  /api/mapsearch/search?q=...&lat=&lon=&n=12   best matches; lat/lon (the map's center) favors what's nearby
"""
import json, math, os, re, sqlite3, threading, time, unicodedata, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("MAPSEARCH_DB", "/srv/library/maps/search/places.sqlite")
PORT = int(os.environ.get("MAPSEARCH_PORT", "8098"))
TIME_LIMIT = 2.5          # seconds per query before it's cut short
TOP = 400                 # most important matches looked at, anywhere
NEAR = 400                # matches near the map's center looked at
E5 = 1e5
_local = threading.local()

# what people type for what the map calls it; each expands to any of these words
ABBR = {
    "st": ["street", "saint"], "str": ["street"], "rd": ["road"], "ave": ["avenue"], "av": ["avenue"],
    "blvd": ["boulevard"], "dr": ["drive"], "ln": ["lane"], "ct": ["court"], "pl": ["place"], "pkwy": ["parkway"],
    "hwy": ["highway"], "fwy": ["freeway"], "cir": ["circle"], "ter": ["terrace"], "trl": ["trail"], "sq": ["square"],
    "mt": ["mount", "mountain"], "mtn": ["mountain"], "ft": ["fort"], "pt": ["point"], "pk": ["peak", "park"],
    "lk": ["lake"], "cr": ["creek"], "ck": ["creek"], "crk": ["creek"], "riv": ["river"], "is": ["island"],
    "natl": ["national"], "nat": ["national"], "np": ["national"], "sr": ["state", "sr"], "us": ["us"],
    "n": ["north"], "s": ["south"], "e": ["east"], "w": ["west"],
    "ne": ["northeast"], "nw": ["northwest"], "se": ["southeast"], "sw": ["southwest"],
    "hosp": ["hospital"], "sch": ["school"], "elem": ["elementary"], "jr": ["junior"], "sta": ["station"],
    "intl": ["international"], "apt": ["airport"], "cg": ["campground"], "fs": ["forest"], "nf": ["national", "nf"],
}
FULL = {}
for _k, _v in ABBR.items():
    for _w in _v:
        FULL.setdefault(_w, set()).add(_k)


def conn():
    c = getattr(_local, "c", None)
    st = os.stat(DB)
    if c is None or _local.stamp != (st.st_mtime, st.st_size):
        if c is not None:
            c.close()
        c = sqlite3.connect("file:%s?mode=ro&immutable=1" % urllib.parse.quote(DB), uri=True, check_same_thread=False)
        c.execute("PRAGMA cache_size=-65536")
        c.execute("PRAGMA mmap_size=268435456")
        _local.c, _local.stamp = c, (st.st_mtime, st.st_size)
    return c


def tokens(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z]{2,})", " ", s)      # i90 -> i 90, us2 -> us 2
    return re.findall(r"[^\W_]+", s)


def q(w, prefix=False):
    return '"%s"%s' % (w.replace('"', ""), "*" if prefix else "")


def build_match(text):
    """FTS5 expression: every word must match (name or place); the last one may be the start of a word"""
    t = tokens(text)
    if not t or (len(t) == 1 and len(t[0]) < 2 and t[0] not in ABBR):
        return None, t
    parts = []
    for i, w in enumerate(t):
        last = i == len(t) - 1
        pre = last and len(w) >= 2 and not w.isdigit()
        alts = [q(w, pre)] + [q(x, last) for x in ABBR.get(w, []) if x != w] + [q(x) for x in FULL.get(w, ())]
        parts.append(alts[0] if len(alts) == 1 else "(" + " OR ".join(alts) + ")")
    return " AND ".join(parts), t


def word_match(qt, name):
    """how well the typed words fit the name alone: 3 all of it, 2 starts with it, 1 has every word, 0 not"""
    nt = tokens(name)
    if not nt:
        return 0

    def fits(w, n, last):
        cands = [w] + ABBR.get(w, []) + list(FULL.get(w, ()))
        return any(n == c or (last and n.startswith(c)) for c in cands)

    if len(qt) == len(nt) and all(fits(w, n, i == len(qt) - 1) for i, (w, n) in enumerate(zip(qt, nt))):
        return 3
    if len(qt) <= len(nt) and all(fits(w, n, i == len(qt) - 1) for i, (w, n) in enumerate(zip(qt, nt))):
        return 2
    if all(any(fits(w, n, i == len(qt) - 1) for n in nt) for i, w in enumerate(qt)):
        return 1
    return 0


def km(lon1, lat1, lon2, lat2):
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111.32
    return math.hypot(dx, (lat2 - lat1) * 110.57)


def search(p):
    g = lambda k, d="": (p.get(k) or [d])[0]
    text = g("q").strip()[:120]
    expr, qt = build_match(text)
    if not expr:
        return {"results": [], "note": "Type at least two letters."}
    try:
        lat = float(g("lat")); lon = float(g("lon"))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    except ValueError:
        lat = lon = None
    n = max(1, min(int(g("n", "12") or 12), 40))
    c = conn()
    t0 = time.time()
    c.set_progress_handler(lambda: 1 if time.time() - t0 > TIME_LIMIT else 0, 10000)
    ids, partial = [], False
    try:
        ids = [r[0] for r in c.execute("SELECT rowid FROM names WHERE names MATCH ? LIMIT %d" % TOP, (expr,))]
        if lat is not None and len("".join(qt)) >= 4:   # two or three letters match too much to sort by place in time
            dy = 1.0; dx = 1.0 / max(0.2, math.cos(math.radians(lat)))
            ids += [r[0] for r in c.execute(
                "SELECT i.id FROM names JOIN items i ON i.id = names.rowid WHERE names MATCH ? AND i.y BETWEEN ? AND ? "
                "AND i.x BETWEEN ? AND ? LIMIT %d" % NEAR,
                (expr, int((lat - dy) * E5), int((lat + dy) * E5), int((lon - dx) * E5), int((lon + dx) * E5)))]
    except sqlite3.OperationalError as ex:
        if "interrupt" not in str(ex):
            c.set_progress_handler(None, 0)
            return {"error": "The search couldn't be read: %s" % ex}
        partial = True
    c.set_progress_handler(None, 0)
    seen, rows = set(), []
    for i in ids:
        if i in seen:
            continue
        seen.add(i)
        r = c.execute("SELECT id, name, kind, ctx, x, y, w, s, e, n, z, rank FROM items WHERE id=?", (i,)).fetchone()
        if r:
            rows.append(r)
    out = []
    for r in rows:
        x, y = r[4] / E5, r[5] / E5
        score = r[11] + (0, 12, 24, 40)[word_match(qt, r[1])]
        d = None
        if lat is not None:
            d = km(lon, lat, x, y)
            score -= 9 * math.log10(1 + d / 10)
        out.append((score, r, d))
    out.sort(key=lambda t: -t[0])
    res, shown = [], []
    for score, r, d in out:
        if len(res) >= n:
            break
        key = (r[1].lower(), r[2], r[3])
        if any(k == key and abs(r[4] - x) + abs(r[5] - y) < 1500 for k, x, y in shown):
            continue                                 # the same thing twice (a lake drawn as two shapes)
        shown.append((key, r[4], r[5]))
        item = {"n": r[1], "k": r[2], "c": r[3], "lat": r[5] / E5, "lon": r[4] / E5, "z": r[10]}
        if r[6] is not None:
            item["b"] = [r[6] / E5, r[7] / E5, r[8] / E5, r[9] / E5]
        if d is not None:
            item["km"] = round(d, 1)
        res.append(item)
    return {"results": res, "partial": partial, "took": round(time.time() - t0, 3)}


def info():
    c = conn()
    meta = dict(c.execute("SELECT k, v FROM meta").fetchall())
    return {"built": meta.get("built"), "items": int(meta.get("items") or 0), "sources": meta.get("sources"),
            "kinds": json.loads(meta.get("kinds") or "{}")}


class H(BaseHTTPRequestHandler):
    server_version = "alexandria-mapsearch"

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        path = u.path.rstrip("/").rsplit("/", 1)[-1]
        try:
            if not os.path.exists(DB):
                body, code = {"error": "Place search isn't on the library drive yet."}, 503
            elif path == "info":
                body, code = info(), 200
            elif path == "search":
                body, code = search(urllib.parse.parse_qs(u.query)), 200
            else:
                body, code = {"error": "not found"}, 404
        except Exception as ex:                      # one bad request never takes the service down
            body, code = {"error": "Search failed: %s" % type(ex).__name__}, 500
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    print("mapsearch on 127.0.0.1:%d, index %s" % (PORT, DB), flush=True)
    srv.serve_forever()
