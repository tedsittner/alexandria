#!/usr/bin/env python3
"""Alexandria PDF search service: answers the Advanced search page from the full-text index.

Runs on the Pi as the 'pdfsearch' system user (pdfsearch.service), on 127.0.0.1:8091 behind nginx at /api/pdfsearch/.
Python standard library only; opens the index read-only. Endpoints (all GET, all JSON):

  /api/pdfsearch/info                          counts, build date, shelves and items for the filters
  /api/pdfsearch/search?q=...&how=all|any|phrase&not=...&near=N&shelf=&item=&from=&to=&start=0
"""
import json, os, re, sqlite3, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("PDFSEARCH_DB", "/srv/library/_system/search/pdf.sqlite")
PORT = int(os.environ.get("PDFSEARCH_PORT", "8091"))
SHIFT = 1 << 20
PAGE_DOCS = 20            # documents per result page
MAX_HITS = 4000           # best-ranked pages considered per query
TIME_LIMIT = 12.0         # seconds before a query is stopped
_local = threading.local()
_info = {"t": 0, "v": None}


def conn():
    c = getattr(_local, "c", None)
    st = os.stat(DB)
    if c is None or _local.stamp != (st.st_mtime, st.st_size):
        if c is not None:
            c.close()
        c = sqlite3.connect("file:%s?mode=ro&immutable=1" % urllib.parse.quote(DB), uri=True, check_same_thread=False)
        c.execute("PRAGMA cache_size=-65536")
        _local.c, _local.stamp = c, (st.st_mtime, st.st_size)
    return c


WORD = re.compile(r"[\w'’.-]+\*?", re.UNICODE)


def terms(s):
    out = []
    for w in WORD.findall(s or ""):
        star = w.endswith("*")
        w = w.strip("*.'’-")
        if w:
            out.append('"%s"%s' % (w.replace('"', ""), "*" if star else ""))
    return out


def build_match(q, how, exclude, near):
    t = terms(q)
    if not t:
        return None
    if how == "phrase":
        expr = '"%s"' % " ".join(x.strip('"*') for x in t)
    elif how == "any":
        expr = "(" + " OR ".join(t) + ")"
    elif near and len(t) > 1:
        expr = "NEAR(%s, %d)" % (" ".join(t), max(1, min(int(near), 200)))
    else:
        expr = " AND ".join(t)
    for x in terms(exclude):
        expr += " NOT " + x
    return expr


def info():
    if _info["v"] and time.time() - _info["t"] < 60:
        return _info["v"]
    c = conn()
    meta = dict(c.execute("SELECT k, v FROM meta").fetchall())
    kinds = dict(c.execute("SELECT kind, COUNT(*) FROM docs GROUP BY kind").fetchall())
    tot = c.execute("SELECT COUNT(*), COALESCE(SUM(pages),0), COALESCE(SUM(text_pages),0) FROM docs").fetchone()
    shelves = [dict(id=r[0], name=r[1], docs=r[2], searchable=r[3]) for r in c.execute(
        "SELECT shelf, shelf_name, COUNT(*), SUM(text_pages > 0) FROM docs GROUP BY shelf ORDER BY shelf_name")]
    items = [dict(id=r[0], title=r[1], shelf=r[2], docs=r[3], searchable=r[4], scans=r[5]) for r in c.execute(
        "SELECT item, item_title, shelf, COUNT(*), SUM(text_pages > 0), SUM(kind='scan') FROM docs GROUP BY item ORDER BY item_title")]
    years = c.execute("SELECT MIN(year), MAX(year) FROM docs WHERE year IS NOT NULL").fetchone()
    v = dict(built=meta.get("built"), docs=tot[0], pages=tot[1], text_pages=tot[2], kinds=kinds, shelves=shelves,
             items=items, years=list(years))
    _info.update(t=time.time(), v=v)
    return v


def search(p):
    g = lambda k, d="": (p.get(k) or [d])[0]
    expr = build_match(g("q"), g("how", "all"), g("not"), g("near"))
    if not expr:
        return {"error": "Type at least one word."}
    where, args = [], [expr]
    if g("shelf"):
        where.append("shelf = ?"); args.append(g("shelf"))
    if g("item"):
        where.append("item = ?"); args.append(g("item"))
    if g("from").isdigit():
        where.append("year >= ?"); args.append(int(g("from")))
    if g("to").isdigit():
        where.append("year <= ?"); args.append(int(g("to")))
    filt = (" AND (rowid >> 20) IN (SELECT id FROM docs WHERE %s)" % " AND ".join(where)) if where else ""
    c = conn()
    t0 = time.time()
    c.set_progress_handler(lambda: 1 if time.time() - t0 > TIME_LIMIT else 0, 20000)
    try:
        rows = c.execute("SELECT rowid, rank FROM pages WHERE pages MATCH ?%s ORDER BY rank LIMIT %d" % (filt, MAX_HITS),
                         args).fetchall()
    except sqlite3.OperationalError as ex:
        c.set_progress_handler(None, 0)
        if "interrupt" in str(ex):
            return {"error": "That search matches too much to rank in time. Add another word or narrow it to a shelf."}
        return {"error": "The search couldn't be read: %s" % ex}
    c.set_progress_handler(None, 0)
    docs, order = {}, []
    for rowid, rank in rows:
        d = rowid >> 20
        if d not in docs:
            docs[d] = []
            order.append(d)
        if len(docs[d]) < 4:
            docs[d].append(rowid)
    start = int(g("start", "0") or 0)
    sel = order[start:start + PAGE_DOCS]
    out = []
    for d in sel:
        meta = c.execute("SELECT path, title, item, item_title, shelf_name, year, pages, source FROM docs WHERE id=?",
                         (d,)).fetchone()
        if not meta:
            continue
        hits = []
        for rowid in docs[d]:
            r = c.execute("SELECT snippet(pages, 0, char(2), char(3), ' … ', 18) FROM pages WHERE pages MATCH ? AND rowid = ?",
                          (expr, rowid)).fetchone()
            hits.append({"page": rowid & (SHIFT - 1), "snippet": r[0] if r else ""})
        out.append(dict(path=meta[0], title=meta[1], item=meta[2], item_title=meta[3], shelf=meta[4], year=meta[5],
                        pages=meta[6], source=meta[7], hits=hits))
    return {"docs": len(order), "pages": len(rows), "capped": len(rows) >= MAX_HITS, "start": start,
            "results": out, "took": round(time.time() - t0, 2), "match": expr}


class H(BaseHTTPRequestHandler):
    server_version = "alexandria-pdfsearch"

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        path = u.path.rstrip("/").rsplit("/", 1)[-1]
        try:
            if not os.path.exists(DB):
                body, code = {"error": "The search index is not installed yet."}, 503
            elif path == "info":
                body, code = info(), 200
            elif path == "search":
                body, code = search(urllib.parse.parse_qs(u.query)), 200
            else:
                body, code = {"error": "not found"}, 404
        except Exception as ex:                      # never take the service down over one bad request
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
    print("pdfsearch on 127.0.0.1:%d, index %s" % (PORT, DB), flush=True)
    srv.serve_forever()
