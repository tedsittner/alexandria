#!/usr/bin/env python3
"""Pull the library's courts out of CourtListener's nationwide bulk files into one small SQLite file.

Keeps the US Supreme Court, the Washington Supreme Court and Court of Appeals (and Washington Territory), the Ninth
Circuit, the Western and Eastern Districts of Washington and the federal courts for Washington before 1905/1912, and
the Washington Attorney General's opinions. Only precedential (published) opinions are kept; for the Supreme Court,
in-chambers opinions too; every Attorney General opinion. Cases CourtListener has blocked
for privacy are left out.

  python3 caselaw_extract.py                 # every stage not yet done
  python3 caselaw_extract.py --redo opinions # run one stage again (courts, dockets, clusters, citations,
                                             #   opinions, citemap)
  python3 caselaw_extract.py --status        # what's done, with counts by court

Reads /mnt/workbench/work/caselaw/raw/*-2026-09-30.csv.bz2 (from caselaw-fetch.sh) and writes
/mnt/workbench/work/caselaw/caselaw.sqlite. The opinions file is 55 GB compressed (about 300 GB of text),
read once from end to end: an hour or two. Install lbzip2 first (sudo apt install lbzip2) so the
decompression uses several cores; plain bzip2 works but is several times slower.
"""
import argparse, csv, io, os, shutil, sqlite3, subprocess, sys, threading, time, zlib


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

SNAP = "2026-09-30"
WORK = os.environ.get("CASELAW_WORK", _ALX_WORKBENCH + "/work/caselaw")
RAW = os.path.join(WORK, "raw")
DB = os.path.join(WORK, "caselaw.sqlite")

COURTS = ["scotus", "wash", "washctapp", "washterr", "ca9", "wawd", "waed",
          "washd", "circtdwa", "circtwdwa", "circtedwa",          # federal courts for Washington before 1905 / 1912
          "washag"]                                               # Attorney General opinions (not court decisions)
KEEP_STATUS = {"Published"}
KEEP_STATUS_BY_COURT = {"scotus": {"Published", "In-chambers"},
                        "washag": None}                           # None: every status (AG opinions aren't graded)
STAGES = ["courts", "dockets", "clusters", "citations", "opinions", "citemap"]
# opinion text, best first: html_with_citations carries CourtListener's citation links
TEXT_FIELDS = ["html_with_citations", "html_columbia", "html_lawbox", "xml_harvard", "html_anon_2020", "html", "plain_text"]

csv.field_size_limit(2 ** 31 - 1)


# ------------------------------------------------------------------------------------------------ reading
def decompressor(threads):
    for name, args in (("lbzip2", ["-dc", "-n", str(threads)]), ("pbzip2", ["-dc", "-p%d" % threads]), ("bzip2", ["-dc"])):
        if shutil.which(name):
            return [name] + args
    sys.exit("STOP: no bzip2 found (sudo apt install lbzip2)")


class Stream:
    """Rows of one bulk file, with a progress line every 30 s. CourtListener exports with
    COPY ... (FORMAT csv, ESCAPE '\\', FORCE_QUOTE *): quotes inside a value are written \\" and backslashes \\\\."""

    def __init__(self, kind, threads):
        self.path = os.path.join(RAW, "%s-%s.csv.bz2" % (kind, SNAP))
        if not os.path.exists(self.path):
            sys.exit("STOP: %s is missing - run caselaw-fetch.sh first" % self.path)
        self.kind, self.size, self.read = kind, os.path.getsize(self.path), 0
        self.proc = subprocess.Popen(decompressor(threads), stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=1 << 20)
        self.feeder = threading.Thread(target=self._feed, daemon=True)
        self.feeder.start()
        text = io.TextIOWrapper(self.proc.stdout, encoding="utf-8", errors="replace", newline="")
        self.reader = csv.reader(text, escapechar="\\", doublequote=False, strict=False)
        self.header = next(self.reader)
        self.col = {name.strip(): i for i, name in enumerate(self.header)}
        self.t0 = self.last = time.time()
        self.rows = self.kept = self.short = 0

    def _feed(self):
        with open(self.path, "rb") as f:
            while True:
                b = f.read(4 << 20)
                if not b:
                    break
                self.read += len(b)
                try:
                    self.proc.stdin.write(b)
                except BrokenPipeError:
                    break
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass

    def need(self, *names):
        missing = [n for n in names if n not in self.col]
        if missing:
            sys.exit("STOP: %s has no column %s. Its columns are: %s" % (os.path.basename(self.path), ", ".join(missing),
                                                                         ", ".join(self.header)))
        return [self.col[n] for n in names]

    def __iter__(self):
        width = len(self.header)
        for row in self.reader:
            self.rows += 1
            if len(row) < width:
                self.short += 1
                if self.short <= 5:
                    print("  (skipped a damaged row %d with %d of %d fields)" % (self.rows, len(row), width), flush=True)
                continue
            yield row
            if self.rows % 20000 == 0 and time.time() - self.last > 30:
                self.progress()

    def progress(self, final=False):
        self.last = time.time()
        el = self.last - self.t0
        frac = self.read / self.size if self.size else 1
        eta = (el / frac - el) / 60 if 0.01 < frac < 1 and not final else 0
        print("  %-17s %6.1f of %.1f GB read (%3.0f%%)  %11s rows  %9s kept  %5.1f min%s" % (
            self.kind, self.read / 1e9, self.size / 1e9, frac * 100, "{:,}".format(self.rows), "{:,}".format(self.kept),
            el / 60, ("  about %.0f min to go" % eta) if eta else ""), flush=True)

    def close(self):
        self.progress(final=True)
        rc = self.proc.wait()
        self.feeder.join()
        if rc != 0:
            sys.exit("STOP: the decompressor failed on %s (exit %d): the file may be damaged - "
                     "delete it and run caselaw-fetch.sh again" % (self.path, rc))
        if self.short:
            print("  %d damaged rows skipped" % self.short)


def truthy(v):
    return (v or "").strip().lower() in ("t", "true", "1")


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------------------------------------ database
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(stage TEXT PRIMARY KEY, done_at TEXT, info TEXT);
CREATE TABLE IF NOT EXISTS courts(id TEXT PRIMARY KEY, short_name TEXT, full_name TEXT, citation_string TEXT,
  jurisdiction TEXT, start_date TEXT, end_date TEXT);
CREATE TABLE IF NOT EXISTS dockets(id INTEGER PRIMARY KEY, court TEXT, docket_number TEXT);
CREATE TABLE IF NOT EXISTS clusters(id INTEGER PRIMARY KEY, docket_id INTEGER, court TEXT, date_filed TEXT,
  case_name TEXT, case_name_short TEXT, case_name_full TEXT, judges TEXT, syllabus TEXT, disposition TEXT,
  status TEXT, citation_count INTEGER, scdb_id TEXT, slug TEXT);
CREATE TABLE IF NOT EXISTS cites(cluster_id INTEGER, volume TEXT, reporter TEXT, page TEXT, type INTEGER);
CREATE TABLE IF NOT EXISTS opinions(id INTEGER PRIMARY KEY, cluster_id INTEGER, type TEXT, author_str TEXT,
  per_curiam INTEGER, joined_by_str TEXT, src TEXT, body BLOB);
CREATE TABLE IF NOT EXISTS citedby(cited INTEGER, citing INTEGER, depth INTEGER, PRIMARY KEY(cited, citing)) WITHOUT ROWID;
"""
TABLE_OF = {"courts": "courts", "dockets": "dockets", "clusters": "clusters", "citations": "cites",
            "opinions": "opinions", "citemap": "citedby"}


def opendb():
    os.makedirs(WORK, exist_ok=True)
    db = sqlite3.connect(DB)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript(SCHEMA)
    return db


def done(db, stage):
    return db.execute("SELECT 1 FROM meta WHERE stage=?", (stage,)).fetchone() is not None


def mark(db, stage, info):
    db.execute("INSERT OR REPLACE INTO meta VALUES (?, datetime('now'), ?)", (stage, info))
    db.commit()
    print("  done: %s" % info, flush=True)


def start(db, stage):
    db.execute("DELETE FROM meta WHERE stage=?", (stage,))
    db.execute("DELETE FROM %s" % TABLE_OF[stage])
    db.commit()
    print("== %s" % stage, flush=True)


def ids(db, sql):
    return {r[0] for r in db.execute(sql)}


# ------------------------------------------------------------------------------------------------ stages
def st_courts(db, a):
    start(db, "courts")
    s = Stream("courts", a.threads)
    c = s.need("id", "short_name", "full_name", "citation_string", "jurisdiction", "start_date", "end_date")
    allc, kept = {}, []
    for row in s:
        allc[row[c[0]]] = [row[i] for i in c]
    s.close()
    want = COURTS + a.add_court
    for cid in want:
        if cid in allc:
            db.execute("INSERT INTO courts VALUES (?,?,?,?,?,?,?)", allc[cid])
            kept.append(cid)
    print("  keeping: %s" % ", ".join("%s (%s)" % (k, allc[k][2]) for k in kept))
    missing = [k for k in want if k not in allc]
    if missing:
        print("  not in CourtListener: %s" % ", ".join(missing))
    others = [k for k, v in allc.items() if k not in kept and ("washington" in (v[2] or "").lower() or "wash" in (v[3] or "").lower())]
    if others:
        print("  other courts with Washington in the name (not kept; add any with --add-court ID):")
        for k in sorted(others):
            print("    %-14s %s" % (k, allc[k][2]))
    mark(db, "courts", "%d courts" % len(kept))


def st_dockets(db, a):
    start(db, "dockets")
    courts = ids(db, "SELECT id FROM courts")
    s = Stream("dockets", a.threads)
    i_id, i_court, i_num = s.need("id", "court_id", "docket_number")
    batch = []
    for row in s:
        if row[i_court] in courts:
            batch.append((int(row[i_id]), row[i_court], row[i_num]))
            s.kept += 1
            if len(batch) >= 50000:
                db.executemany("INSERT OR IGNORE INTO dockets VALUES (?,?,?)", batch)
                batch = []
    db.executemany("INSERT OR IGNORE INTO dockets VALUES (?,?,?)", batch)
    s.close()
    mark(db, "dockets", "%d dockets" % s.kept)


def st_clusters(db, a):
    start(db, "clusters")
    court_of = dict(db.execute("SELECT id, court FROM dockets"))
    s = Stream("opinion-clusters", a.threads)
    names = ["id", "docket_id", "date_filed", "case_name", "case_name_short", "case_name_full", "judges", "syllabus",
             "disposition", "precedential_status", "citation_count", "scdb_id", "slug", "blocked"]
    c = s.need(*names)
    batch, skipped_status, skipped_blocked = [], 0, 0
    for row in s:
        court = court_of.get(to_int(row[c[1]]))
        if court is None:
            continue
        status = row[c[9]]
        allowed = KEEP_STATUS_BY_COURT.get(court, KEEP_STATUS)
        if allowed is not None and status not in allowed:
            skipped_status += 1
            continue
        if truthy(row[c[13]]):
            skipped_blocked += 1
            continue
        batch.append((int(row[c[0]]), int(row[c[1]]), court, row[c[2]], row[c[3]], row[c[4]], row[c[5]], row[c[6]],
                      row[c[7]], row[c[8]], status, to_int(row[c[10]]) or 0, row[c[11]], row[c[12]]))
        s.kept += 1
        if len(batch) >= 20000:
            db.executemany("INSERT OR IGNORE INTO clusters VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            batch = []
    db.executemany("INSERT OR IGNORE INTO clusters VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
    s.close()
    print("  left out: %d not precedential, %d blocked for privacy" % (skipped_status, skipped_blocked))
    mark(db, "clusters", "%d cases" % s.kept)


def st_citations(db, a):
    start(db, "citations")
    keep = ids(db, "SELECT id FROM clusters")
    s = Stream("citations", a.threads)
    c = s.need("cluster_id", "volume", "reporter", "page", "type")
    batch = []
    for row in s:
        cl = to_int(row[c[0]])
        if cl in keep:
            batch.append((cl, row[c[1]], row[c[2]], row[c[3]], to_int(row[c[4]]) or 0))
            s.kept += 1
    db.executemany("INSERT INTO cites VALUES (?,?,?,?,?)", batch)
    db.execute("CREATE INDEX IF NOT EXISTS cites_cl ON cites(cluster_id)")
    s.close()
    mark(db, "citations", "%d citations" % s.kept)


def st_opinions(db, a):
    start(db, "opinions")
    keep = ids(db, "SELECT id FROM clusters")
    s = Stream("opinions", a.threads)
    i_id, i_cl, i_type, i_auth, i_pc, i_join = s.need("id", "cluster_id", "type", "author_str", "per_curiam", "joined_by_str")
    tf = [(n, s.col[n]) for n in TEXT_FIELDS if n in s.col]
    if not tf:
        sys.exit("STOP: the opinions file has none of the text columns %s" % ", ".join(TEXT_FIELDS))
    batch, empty, used = [], 0, {}
    for row in s:
        cl = to_int(row[i_cl])
        if cl not in keep:
            continue
        src, body = None, ""
        for name, i in tf:
            if row[i].strip():
                src, body = name, row[i]
                break
        if not src:
            empty += 1
            continue
        used[src] = used.get(src, 0) + 1
        batch.append((int(row[i_id]), cl, row[i_type], row[i_auth], 1 if truthy(row[i_pc]) else 0, row[i_join], src,
                      zlib.compress(body.encode("utf-8"), 6)))
        s.kept += 1
        if len(batch) >= 2000:
            db.executemany("INSERT OR REPLACE INTO opinions VALUES (?,?,?,?,?,?,?,?)", batch)
            db.commit()
            batch = []
    db.executemany("INSERT OR REPLACE INTO opinions VALUES (?,?,?,?,?,?,?,?)", batch)
    db.execute("CREATE INDEX IF NOT EXISTS opinions_cl ON opinions(cluster_id)")
    s.close()
    print("  text taken from: %s; %d opinions had no text" % (", ".join("%s %d" % kv for kv in sorted(used.items(), key=lambda x: -x[1])), empty))
    mark(db, "opinions", "%d opinions" % s.kept)


def st_citemap(db, a):
    start(db, "citemap")
    op_cl = dict(db.execute("SELECT id, cluster_id FROM opinions"))
    s = Stream("citation-map", a.threads)
    i_cited, i_citing, i_depth = s.need("cited_opinion_id", "citing_opinion_id", "depth")
    batch = []
    for row in s:
        a_ = op_cl.get(to_int(row[i_cited]))
        if a_ is None:
            continue
        b_ = op_cl.get(to_int(row[i_citing]))
        if b_ is None or a_ == b_:
            continue
        batch.append((a_, b_, to_int(row[i_depth]) or 1))
        s.kept += 1
        if len(batch) >= 100000:
            db.executemany("INSERT OR IGNORE INTO citedby VALUES (?,?,?)", batch)
            batch = []
    db.executemany("INSERT OR IGNORE INTO citedby VALUES (?,?,?)", batch)
    s.close()
    n = db.execute("SELECT count(*) FROM citedby").fetchone()[0]
    mark(db, "citemap", "%d links between cases in the library" % n)


RUN = {"courts": st_courts, "dockets": st_dockets, "clusters": st_clusters, "citations": st_citations,
       "opinions": st_opinions, "citemap": st_citemap}


def status(db):
    for st in STAGES:
        r = db.execute("SELECT done_at, info FROM meta WHERE stage=?", (st,)).fetchone()
        print("  %-10s %s" % (st, ("done %s: %s" % r) if r else "not done"))
    rows = db.execute("SELECT c.court, count(*), min(substr(c.date_filed,1,4)), max(substr(c.date_filed,1,4)) "
                      "FROM clusters c GROUP BY c.court ORDER BY count(*) DESC").fetchall()
    if rows:
        print("  cases by court:")
        for court, n, y0, y1 in rows:
            print("    %-10s %8s  %s-%s" % (court, "{:,}".format(n), y0, y1))
    print("  %s, %.1f GB" % (DB, os.path.getsize(DB) / 1e9))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--redo", choices=STAGES, action="append", default=[])
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--add-court", action="append", default=[], help="another CourtListener court id to keep")
    ap.add_argument("--threads", type=int, default=6, help="decompression threads (default 6)")
    a = ap.parse_args()
    db = opendb()
    if a.status:
        status(db)
        return
    if a.add_court and "courts" not in a.redo and done(db, "courts"):
        sys.exit("STOP: courts are already chosen - add --redo courts (and every later stage reruns)")
    t0 = time.time()
    redo = set()
    for r in a.redo:                       # redoing a stage that later stages are built from redoes those too
        i = STAGES.index(r)
        redo |= set(STAGES[i:]) if r in ("courts", "dockets", "clusters", "opinions") else {r}
    for st in STAGES:
        if st not in redo and done(db, st):
            print("== %s: already done" % st)
            continue
        RUN[st](db, a)
    print("== all stages done in %.0f min" % ((time.time() - t0) / 60))
    status(db)
    print("Next: python3 caselaw_zim.py build --test   (a small trial book), then python3 caselaw_zim.py build")


if __name__ == "__main__":
    main()
