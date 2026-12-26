#!/usr/bin/env python3
"""Build the full-text search index of the library's PDFs (for the Advanced search page).

Runs on the workbench in WSL, from ~/alexandria/catalog (it uses the catalog's own idea of which file belongs
to which item). Reads the PDFs in staging, writes one SQLite database:

    work copy:  /mnt/workbench/work/pdfsearch/pdf.sqlite        (built and updated here)
    installed:  /mnt/workbench/staging/_system/search/pdf.sqlite (copied there at the end; pushed to the Pi)

One row per PDF page with text, in an FTS5 table (porter stemming, so "chinking" finds "chinked"). Pages are keyed
rowid = doc_id * 2^20 + page. Incremental: a re-run only reads PDFs that are new or changed and drops ones that are
gone, so it can be stopped (Ctrl-C) and started again at any time. PDFs the survey found to be scans (no text) are
listed but not read; OCR adds their text later (text source 'ocr').

    python3 pdfindex.py                  build or update everything
    python3 pdfindex.py --only reference/wsu-extension   just one folder (a quick test)
    python3 pdfindex.py --status         counts only
    python3 pdfindex.py --retry-failed   also read again the PDFs that failed or timed out, with a 30-minute limit each
Needs poppler-utils (pdftotext, pdfinfo).
"""
import argparse, os, re, shutil, sqlite3, subprocess, sys, time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build                     # noqa: E402  the catalog generator: inventory and item model
import config as C               # noqa: E402
import sitecfg as S              # noqa: E402

STAGING = S.STAGING                                   # site.local.env (or exported ALX_STAGING)
WORK = os.environ.get("ALX_PDFWORK", os.path.join(S.WORKBENCH, "work/pdfsearch"))
DB = os.path.join(WORK, "pdf.sqlite")
INSTALL = os.path.join(STAGING, "_system", "search", "pdf.sqlite")
SURVEY = os.path.join(WORK, "survey.tsv")
SHIFT = 1 << 20
MIN_CHARS = 15

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, path TEXT UNIQUE, item TEXT, item_title TEXT, shelf TEXT,
    shelf_name TEXT, title TEXT, year INTEGER, pages INTEGER, text_pages INTEGER, size INTEGER, mtime INTEGER,
    kind TEXT, source TEXT);
CREATE INDEX IF NOT EXISTS docs_item ON docs(item);
CREATE INDEX IF NOT EXISTS docs_shelf ON docs(shelf);
CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(body, tokenize='porter unicode61 remove_diacritics 2');
"""


def clean_page(t):
    t = t.replace("­", "")
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)          # words hyphenated across lines
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    return t.strip()


def extract(job):
    """(doc_id, path, pages[, long]) -> (doc_id, pages, [(page_no, text)], error). long: 30-minute limits (retries)."""
    did, path, npages = job[:3]
    slow = len(job) > 3 and job[3]
    full = os.path.join(STAGING, path)
    if not npages:
        try:
            info = subprocess.run(["pdfinfo", full], capture_output=True, timeout=1800 if slow else 120).stdout.decode("utf-8", "replace")
            m = re.search(r"^Pages:\s+(\d+)", info, re.M)
            npages = int(m.group(1)) if m else 0
        except subprocess.TimeoutExpired:
            return did, 0, [], "pdfinfo timed out"
    try:
        r = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", "-eol", "unix", full, "-"], capture_output=True,
                           timeout=max(1800, 120 + npages * 2) if slow else 120 + npages * 0.6)
    except subprocess.TimeoutExpired:
        return did, npages, [], "pdftotext timed out"
    out = []
    for i, pg in enumerate(r.stdout.decode("utf-8", "replace").split("\f"), 1):
        pg = clean_page(pg)
        if len(re.sub(r"\s", "", pg)) >= MIN_CHARS:
            out.append((i, pg))
    return did, npages or len(out), out, None if (r.returncode == 0 or out) else "pdftotext failed"


def ocr_done():
    """PDFs that ocr-batch.py has given a text layer: read them even if the survey called them scans."""
    out = set()
    path = os.path.join(WORK, "ocr", "done.tsv")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 7 and p[6] == "ok":
                out.add(p[0])
    return out


def survey_kinds():
    """path -> (kind, pages, bytes) from the survey. A file whose size has changed since (a repaired or replaced
    download) is not judged by it: main() checks the bytes and reads the file."""
    kinds = {}
    if os.path.exists(SURVEY):
        for line in open(SURVEY, encoding="utf-8"):
            p = line.rstrip("\n").split("\t")
            if len(p) == 6 and p[0] != "path":
                try:
                    kinds[p[0]] = (p[5], int(p[2] or 0), int(p[1] or -1))
                except ValueError:
                    kinds[p[0]] = (p[5], 0, -1)
    return kinds


def wanted(only):
    """Every PDF that belongs to a live catalog item -> {path: (size, item, shelf, titles...)}."""
    inv = build.read_inventory(STAGING, None)
    live, shelves, _ = build.build_model(inv)
    sname = {s[0]: s[1] for s in C.SHELVES}
    out = {}
    for it in live.values():
        for rel, size in it.files:
            if not rel.lower().endswith(".pdf") or (only and not rel.startswith(only)):
                continue
            title, year = build.file_title(it.id, rel)
            try:
                yr = int(year) if year else None
            except ValueError:
                yr = None
            out[rel] = dict(size=size, item=it.id, item_title=it.title, shelf=it.shelf, shelf_name=sname.get(it.shelf, ""),
                            title=title, year=yr, mtime=int(os.path.getmtime(os.path.join(STAGING, rel))))
    return out


def status(db):
    q = lambda s: db.execute(s).fetchone()
    d = q("SELECT COUNT(*), COALESCE(SUM(pages),0), COALESCE(SUM(text_pages),0) FROM docs")
    k = dict(db.execute("SELECT kind, COUNT(*) FROM docs GROUP BY kind").fetchall())
    print("  %s PDFs, %s pages, %s pages searchable; text %s, partly text %s, scans %s, failed %s"
          % tuple("{:,}".format(x) for x in (d[0], d[1], d[2], k.get("text", 0), k.get("partial", 0), k.get("scan", 0),
                                             k.get("failed", 0))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="index only paths starting with this (a test)")
    ap.add_argument("--skip", action="append", default=[], help="leave out paths starting with this (repeatable); "
                    "already-indexed PDFs there are kept, not dropped")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--rescan", action="store_true", help="also read PDFs the survey called scans")
    ap.add_argument("--no-install", action="store_true", help="don't copy the database into staging at the end")
    ap.add_argument("--retry-failed", action="store_true", help="read again the PDFs that failed or timed out, with long time limits")
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")):
        sys.exit("STOP: the workbench drive is not mounted")
    for t in ("pdftotext", "pdfinfo"):
        if not shutil.which(t):
            sys.exit("STOP: %s is not installed: sudo apt-get install -y poppler-utils" % t)
    os.makedirs(WORK, exist_ok=True)
    db = sqlite3.connect(DB)
    try:
        db.executescript(SCHEMA)
    except sqlite3.OperationalError as ex:
        sys.exit("STOP: this Python's SQLite has no FTS5 (%s)" % ex)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    if a.status:
        status(db)
        return

    t0 = time.time()
    want = wanted(a.only)
    skipped = lambda p: any(p.startswith(x) for x in a.skip)
    want = {p: w for p, w in want.items() if not skipped(p)}
    have = {r[0]: r[1:] for r in db.execute("SELECT path, id, size, mtime, kind, source FROM docs")}
    kinds = {} if a.rescan else survey_kinds()
    ocred = ocr_done()
    for p in ocred:
        kinds.pop(p, None)
    for p in [p for p, k in kinds.items() if p in want and k[2] != want[p]["size"]]:
        kinds.pop(p)                                # changed since the survey: read it
    # gone or changed -> drop
    drop = [p for p in have if (p not in want and not skipped(p) and (not a.only or p.startswith(a.only)))
            or (p in want and (have[p][1] != want[p]["size"] or have[p][2] != want[p]["mtime"]))
            or (a.rescan and have[p][3] == "scan") or (p in ocred and have[p][4] != "ocr")
            or (a.retry_failed and have[p][3] == "failed" and p in want)]
    retry = {p for p in drop if a.retry_failed and have[p][3] == "failed"}
    for p in drop:
        did = have[p][0]
        db.execute("DELETE FROM pages WHERE rowid >= ? AND rowid < ?", (did * SHIFT, (did + 1) * SHIFT))
        db.execute("DELETE FROM docs WHERE id = ?", (did,))
        del have[p]
    db.commit()
    # metadata refresh for unchanged docs (titles or item may have changed in the catalog)
    for p, (did, *_rest) in list(have.items()):
        w = want.get(p)
        if w:
            db.execute("UPDATE docs SET item=?, item_title=?, shelf=?, shelf_name=?, title=?, year=? WHERE id=?",
                       (w["item"], w["item_title"], w["shelf"], w["shelf_name"], w["title"], w["year"], did))
    db.commit()

    todo, scans = [], 0
    for p in sorted(want):
        if p in have:
            continue
        w = want[p]
        kind, npages = kinds.get(p, ("", 0, -1))[:2]
        cur = db.execute("INSERT INTO docs(path,item,item_title,shelf,shelf_name,title,year,pages,text_pages,size,mtime,kind,source)"
                         " VALUES(?,?,?,?,?,?,?,?,0,?,?,?,?)",
                         (p, w["item"], w["item_title"], w["shelf"], w["shelf_name"], w["title"], w["year"], npages,
                          w["size"], w["mtime"], "scan" if kind == "scan" else "pending", "ocr" if p in ocred else "pdf"))
        if kind == "scan":
            scans += 1
        else:
            todo.append((cur.lastrowid, p, npages, p in retry))
    db.commit()
    # anything left 'pending' from an interrupted run
    queued = {t[0] for t in todo}
    for did, p, n in db.execute("SELECT id, path, pages FROM docs WHERE kind='pending'").fetchall():
        if did not in queued and not skipped(p):
            db.execute("DELETE FROM pages WHERE rowid >= ? AND rowid < ?", (did * SHIFT, (did + 1) * SHIFT))
            todo.append((did, p, n))
    db.commit()
    print("== %d PDFs in the catalog; %d already indexed, %d dropped or changed, %d to read, %d scans listed without text%s"
          % (len(want), len(have), len(drop), len(todo), scans, "" if kinds or a.rescan else " (no survey.tsv: every PDF is read)"),
          flush=True)

    done = pages_done = fails = pages_read = 0
    pages_total = sum(t[2] or 0 for t in todo) or 1
    last = time.time()
    todo.sort(key=lambda t: (t[2] or 0))            # small ones first: most of the library becomes searchable early
    try:
        with Pool(a.workers) as pool:
            for did, npages, pgs, err in pool.imap_unordered(extract, todo, chunksize=1):
                db.executemany("INSERT INTO pages(rowid, body) VALUES(?, ?)", [(did * SHIFT + n, t) for n, t in pgs])
                tp = len(pgs)
                kind = "failed" if err and not tp else ("text" if npages and tp >= npages * 0.5 else "partial" if tp else "scan")
                db.execute("UPDATE docs SET pages=?, text_pages=?, kind=? WHERE id=?", (npages, tp, kind, did))
                done += 1
                pages_done += tp
                pages_read += npages or 0
                fails += kind == "failed"
                if time.time() - last > 30 or done == len(todo):
                    db.commit()
                    el = time.time() - t0
                    # estimate from pages, not PDFs: the biggest PDFs go first, so a per-PDF estimate starts far too high
                    print("  %d/%d PDFs, %s of %s pages read (%s with text), %.0f min%s" % (
                        done, len(todo), "{:,}".format(pages_read), "{:,}".format(pages_total), "{:,}".format(pages_done),
                        el / 60, ", about %.0f min left" % (el / max(1, pages_read) * max(0, pages_total - pages_read) / 60)
                        if pages_read > 20000 else ""), flush=True)
                    last = time.time()
        db.commit()
    except KeyboardInterrupt:
        db.commit()
        print("\nstopped; %d PDFs saved. Run again to continue." % done)
        return
    print("== optimizing the index", flush=True)
    db.execute("INSERT INTO pages(pages) VALUES('optimize')")
    db.execute("INSERT OR REPLACE INTO meta VALUES('built', ?)", (time.strftime("%Y-%m-%d %H:%M"),))
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.execute("PRAGMA journal_mode=DELETE")       # one self-contained file, for the read-only copy on the Pi
    status(db)
    db.close()
    if a.no_install or a.only:
        print("== work copy only: %s (%.2f GB)" % (DB, os.path.getsize(DB) / 1e9))
        return
    os.makedirs(os.path.dirname(INSTALL), exist_ok=True)
    shutil.copyfile(DB, INSTALL + ".part")
    os.replace(INSTALL + ".part", INSTALL)
    print("== installed: %s (%.2f GB), %d unreadable PDFs, %.0f min" % (INSTALL, os.path.getsize(INSTALL) / 1e9, fails,
                                                                       (time.time() - t0) / 60))


if __name__ == "__main__":
    main()
