#!/usr/bin/env python3
"""Alexandria -- catalog stage.

Builds catalog.db from what acquire landed. The catalog is the contract: the
site generator and the interface read only this, never the files themselves,
so the whole library can be re-rendered in seconds without touching a ZIM.

  catalog.py --staging DIR --out catalog.db [--sources sources.psv]
  catalog.py --out catalog.db --review review.csv      export curation queue
  catalog.py --out catalog.db --apply  review.csv      apply a filled queue

Metadata comes from four layers, best first, so it degrades rather than fails:
  1. a .meta.json sidecar written by acquire
  2. libzim, if installed
  3. the filename, which encodes name, flavour and build date
  4. the id from sources.psv
"""

import argparse
import csv
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id            TEXT PRIMARY KEY,
    kind          TEXT NOT NULL,          -- zim | file
    category      TEXT NOT NULL,
    title         TEXT,
    description   TEXT,
    publisher     TEXT,
    lang          TEXT,
    article_count INTEGER,
    media_count   INTEGER,
    bytes         INTEGER,
    sha256        TEXT,
    path          TEXT,                   -- relative to the library root
    zim_name      TEXT,                   -- kiwix book name, for serve URLs
    flavour       TEXT,
    built_on      TEXT,                   -- ZIM build date, YYYY-MM
    acquired_at   TEXT,
    rank          INTEGER,                -- curation: lower is more prominent
    blurb         TEXT,                   -- curation: "use this when..."
    note          TEXT,                   -- from sources.psv
    meta_source   TEXT                    -- which layer the metadata came from
);
CREATE INDEX IF NOT EXISTS sources_by_category ON sources(category, rank);

CREATE TABLE IF NOT EXISTS build (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

# wikipedia_en_all_nopic_2026-09.zim -> name, flavour, date
ZIM_FILENAME = re.compile(
    r"^(?P<stem>.+?)_(?P<date>\d{4}-\d{2})\.zim$"
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_sources(path):
    """Parse sources.psv. Returns {id: {kind, locator, category, note}}."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.replace("\r", "")
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            parts = [p.strip() for p in raw.split("|")]
            if len(parts) < 4 or not parts[0]:
                continue
            out[parts[0]] = {
                "kind": parts[1],
                "locator": parts[2],
                "category": parts[3] or "uncategorized",
                "note": parts[4] if len(parts) > 4 else "",
            }
    return out


def read_manifest(path):
    """Parse acquire's manifest.tsv. Returns {id: {bytes, file, fetched_at}}."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row.get("id"):
                out[row["id"]] = row
    return out


def from_filename(filepath):
    """Layer 3. The filename alone yields name, flavour, language and date."""
    base = os.path.basename(filepath)
    m = ZIM_FILENAME.match(base)
    stem = m.group("stem") if m else base[:-4] if base.endswith(".zim") else base
    built_on = m.group("date") if m else None

    # stem is like wikipedia_en_all_nopic: book name plus a flavour suffix.
    # The language is the second underscore-separated field by convention.
    bits = stem.split("_")
    lang = bits[1] if len(bits) > 1 and len(bits[1]) <= 3 else None

    known_flavours = ("nopic", "maxi", "mini", "novid")
    flavour = bits[-1] if bits[-1] in known_flavours else None
    zim_name = "_".join(bits[:-1]) if flavour else stem

    return {
        "zim_name": zim_name,
        "flavour": flavour,
        "lang": lang,
        "built_on": built_on,
        "title": zim_name.replace("_", " "),
        "meta_source": "filename",
    }


def locate(filepath):
    """Find the file a manifest row means.

    Early acquire runs recorded the resolved book name plus '.zim', but the
    file Kiwix serves carries a build date too -- 'wikipedia_en_all_nopic.zim'
    on the manifest, 'wikipedia_en_all_nopic_2026-09.zim' on disk. Rather than
    make anyone rebuild a manifest, match the stem and take the newest.
    """
    if os.path.exists(filepath):
        return filepath

    directory, base = os.path.split(filepath)
    if not os.path.isdir(directory):
        return None

    stem, ext = os.path.splitext(base)
    if not ext:
        return None

    # Try the longest prefix first, then truncate at each separator in turn.
    # Three things need absorbing: a build date the manifest never knew
    # about ('..._2026-09.zim'), a flavour word the resolver invented (an
    # unflavoured book is called 'mini' there, though no such word appears
    # in its filename), and a publisher's own substitution -- Geofabrik
    # redirects 'washington-latest.osm.pbf' to 'washington-261020.osm.pbf',
    # where the variable part sits in the middle rather than at the end.
    # Longest-first matters: truncating 'wikipedia_en_all_nopic' too eagerly
    # would happily match a 'maxi' build instead.
    cuts = sorted({len(stem)} | {i for i, ch in enumerate(stem) if ch in "_-"},
                  reverse=True)
    for cut in cuts:
        prefix = stem[:cut]
        if len(prefix) < 4:          # too loose to identify anything
            continue
        hits = [os.path.join(directory, f) for f in os.listdir(directory)
                if f.startswith(prefix) and f.endswith(ext)]
        if hits:
            return max(hits, key=os.path.getmtime)
    return None


def from_sidecar(filepath):
    """Layer 1. A .meta.json written beside the ZIM at acquire time."""
    side = filepath + ".meta.json"
    if not os.path.exists(side):
        return None
    try:
        with open(side, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    d["meta_source"] = "sidecar"
    return d


def from_libzim(filepath):
    """Layer 2. Proper metadata, if libzim happens to be installed."""
    try:
        from libzim.reader import Archive
    except ImportError:
        return None
    try:
        arc = Archive(filepath)

        def meta(key):
            try:
                return bytes(arc.get_metadata(key)).decode("utf-8", "replace")
            except (RuntimeError, KeyError):
                return None

        return {
            "title": meta("Title"),
            "description": meta("Description"),
            "publisher": meta("Publisher"),
            "lang": meta("Language"),
            "article_count": arc.article_count,
            "media_count": arc.media_count,
            "meta_source": "libzim",
        }
    except Exception:
        # A truncated or still-downloading ZIM should not abort the catalog.
        return None


def describe(filepath):
    """Merge the metadata layers, best information winning per field."""
    merged = from_filename(filepath)
    for layer in (from_libzim(filepath), from_sidecar(filepath)):
        if not layer:
            continue
        for k, v in layer.items():
            if v not in (None, ""):
                merged[k] = v
    return merged


SUBJECT_IN_NOTE = re.compile(r"\b([A-Z]{1,2}):\s*([A-Za-z][A-Za-z &']+)")


def disambiguate(conn, sid, title, zim_name):
    """Keep titles distinct.

    Kiwix gives all 39 Gutenberg shelves the same title, 'Project Gutenberg
    Library', which would render as 39 identical rows. Where a title is
    already taken, qualify it with the subject recorded in sources.psv
    ('T: Technology -- ...'), falling back to the book name's own suffix.
    """
    # A note carrying a subject ('T: Technology -- ...') always qualifies the
    # title, not just on collision: qualifying only the clashes would leave
    # whichever shelf happened to be enriched first bare, so the set would
    # read inconsistently.
    note = conn.execute("SELECT note FROM sources WHERE id=?",
                        (sid,)).fetchone()
    m = SUBJECT_IN_NOTE.search((note[0] if note else "") or "")
    if m:
        return f"{title} — {m.group(2).strip()} ({m.group(1)})"

    taken = conn.execute(
        "SELECT 1 FROM sources WHERE title=? AND id<>? LIMIT 1",
        (title, sid)).fetchone()
    if not taken:
        return title

    tail = (zim_name or "").rsplit("_", 1)[-1]
    return f"{title} — {tail}" if tail else title


def enrich(staging, out):
    """Fill in metadata for sources catalogued from their filename alone.

    A download made before acquire wrote sidecars has no real title, only one
    derived from the book name. The Kiwix catalog still has the truth, so ask
    it once and write a sidecar, making this a one-time cost rather than a
    dependency the catalog carries forever.
    """
    resolver = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "kiwix-resolve.py")
    if not os.path.exists(resolver):
        print(f"resolver not found at {resolver}", file=sys.stderr)
        return 3

    import subprocess

    conn = sqlite3.connect(out)
    todo = conn.execute("""
        SELECT id, zim_name, flavour, path FROM sources
        WHERE kind='zim' AND meta_source='filename'
        ORDER BY id""").fetchall()

    if not todo:
        conn.close()
        print("nothing to enrich: every source already has real metadata.")
        return 0

    print(f"enriching {len(todo)} sources from the Kiwix catalog...")
    filled = missed = 0

    for sid, zim_name, flavour_, relpath in todo:
        if not zim_name:
            continue
        spec = f"{zim_name}:{flavour_}" if flavour_ else f"{zim_name}:largest"
        try:
            res = subprocess.run([sys.executable, resolver, spec],
                                 capture_output=True, text=True, timeout=120)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"  {sid}: {exc}", file=sys.stderr)
            missed += 1
            continue

        fields = res.stdout.strip().split("\t")
        if res.returncode != 0 or len(fields) < 4:
            print(f"  {sid}: no catalog metadata "
                  f"({res.stderr.strip().splitlines()[:1] or ['no reason given']})",
                  file=sys.stderr)
            missed += 1
            continue

        try:
            meta = json.loads(fields[3])
        except ValueError:
            missed += 1
            continue

        title = meta.get("title") or None
        if title:
            title = disambiguate(conn, sid, title, zim_name)

        conn.execute("""
            UPDATE sources SET title=COALESCE(?,title),
                description=COALESCE(?,description),
                publisher=COALESCE(?,publisher),
                article_count=COALESCE(?,article_count),
                media_count=COALESCE(?,media_count),
                meta_source='catalog'
            WHERE id=?""",
            (title, meta.get("description") or None,
             meta.get("publisher") or None, meta.get("article_count"),
             meta.get("media_count"), sid))

        # Persist it beside the ZIM so this never has to run again.
        abspath = os.path.join(staging, relpath)
        if os.path.exists(abspath):
            try:
                with open(abspath + ".meta.json", "w", encoding="utf-8") as fh:
                    json.dump(meta, fh)
            except OSError:
                pass

        filled += 1
        # Print what was stored, not what arrived: the two differ wherever a
        # title had to be qualified, and showing the raw one hides that.
        print(f"  {sid}: {title or '(no title)'}")

    conn.commit()
    conn.close()
    print()
    print(f"{filled} enriched, {missed} unchanged")
    if missed:
        print("Unchanged sources keep their filename-derived titles, which "
              "still work; you can edit any of them with: make review")
    return 0


def build(staging, out, sources_path):
    sources = read_sources(sources_path)
    manifest = read_manifest(os.path.join(staging, "manifest.tsv"))

    if not manifest:
        print(f"no manifest.tsv under {staging} -- has acquire run?",
              file=sys.stderr)
        return 3

    conn = sqlite3.connect(out)
    conn.executescript(SCHEMA)

    seen = 0
    missing = 0
    for sid, row in sorted(manifest.items()):
        filepath = locate(row.get("file") or "")
        if not filepath:
            missing += 1
            print(f"  skip {sid}: file not on disk ({row.get('file')})",
                  file=sys.stderr)
            continue

        src = sources.get(sid, {})
        kind = "zim" if filepath.endswith(".zim") else "file"
        meta = describe(filepath) if kind == "zim" else {
            "title": os.path.basename(filepath), "meta_source": "filename"}

        # rank and blurb are curation, not derived: never overwrite a value a
        # human has already set.
        conn.execute("""
            INSERT INTO sources (id, kind, category, title, description,
                publisher, lang, article_count, media_count, bytes, path,
                zim_name, flavour, built_on, acquired_at, note, meta_source)
            VALUES (:id,:kind,:category,:title,:description,:publisher,:lang,
                :article_count,:media_count,:bytes,:path,:zim_name,:flavour,
                :built_on,:acquired_at,:note,:meta_source)
            ON CONFLICT(id) DO UPDATE SET
                category=excluded.category, title=excluded.title,
                description=excluded.description, publisher=excluded.publisher,
                lang=excluded.lang, article_count=excluded.article_count,
                media_count=excluded.media_count, bytes=excluded.bytes,
                path=excluded.path, zim_name=excluded.zim_name,
                flavour=excluded.flavour, built_on=excluded.built_on,
                acquired_at=excluded.acquired_at, note=excluded.note,
                meta_source=excluded.meta_source
        """, {
            "id": sid,
            "kind": kind,
            "category": src.get("category", "uncategorized"),
            "title": meta.get("title"),
            "description": meta.get("description"),
            "publisher": meta.get("publisher"),
            "lang": meta.get("lang"),
            "article_count": meta.get("article_count"),
            "media_count": meta.get("media_count"),
            "bytes": int(row.get("bytes") or 0),
            "path": os.path.relpath(filepath, staging),
            "zim_name": meta.get("zim_name"),
            "flavour": meta.get("flavour"),
            "built_on": meta.get("built_on"),
            "acquired_at": row.get("fetched_at"),
            "note": src.get("note", ""),
            "meta_source": meta.get("meta_source"),
        })
        seen += 1

    # Anything dropped into staging/<category>/ by hand -- field manuals,
    # scanned records, the Hesperian books -- has no manifest row, since
    # acquire never fetched it. Pick those up too, so "put the file there
    # and re-run" is the whole procedure for a manual source.
    known = set()
    for (relpath,) in conn.execute(
            "SELECT path FROM sources WHERE path IS NOT NULL"):
        known.add(os.path.realpath(os.path.join(staging, relpath)))
    adopted = 0
    for root, dirs, files in os.walk(staging):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        rel_root = os.path.relpath(root, staging)
        if rel_root == ".":
            continue
        category = rel_root.split(os.sep)[0]
        for fname in sorted(files):
            if fname.startswith(".") or os.path.splitext(fname)[1].lower() not in (
                    ".pdf", ".epub", ".zim", ".mbtiles", ".obf", ".pbf"):
                continue
            full = os.path.join(root, fname)
            if os.path.realpath(full) in known:
                continue
            sid = "local:" + os.path.relpath(full, staging).replace(os.sep, "/")
            kind = "zim" if fname.endswith(".zim") else "file"
            meta = describe(full) if kind == "zim" else {
                "title": os.path.splitext(fname)[0].replace("_", " "),
                "meta_source": "local-file"}
            conn.execute("""
                INSERT INTO sources (id, kind, category, title, bytes, path,
                    zim_name, flavour, acquired_at, meta_source)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                    category=excluded.category, bytes=excluded.bytes,
                    path=excluded.path, title=excluded.title
            """, (sid, kind, category, meta.get("title"),
                  os.path.getsize(full), os.path.relpath(full, staging),
                  meta.get("zim_name"), meta.get("flavour"),
                  now(), meta.get("meta_source")))
            adopted += 1
            seen += 1

    # Report what the catalogue holds, not what this run happened to touch:
    # on a re-run most rows are already present and would otherwise vanish
    # from the summary.
    held = conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    conn.executemany(
        "INSERT INTO build (key,value) VALUES (?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        [("built_at", now()), ("source_count", str(held)),
         ("staging", os.path.abspath(staging))])
    conn.commit()

    total = conn.execute("SELECT COALESCE(SUM(bytes),0) FROM sources").fetchone()[0]
    rows = conn.execute("""
        SELECT category, COUNT(*), COALESCE(SUM(bytes),0)
        FROM sources GROUP BY category ORDER BY 3 DESC""").fetchall()
    unranked = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE rank IS NULL").fetchone()[0]
    conn.close()

    print(f"catalogued {held} sources, {total/1e9:.1f} GB -> {out}")
    if adopted:
        print(f"  {adopted} picked up from staging that acquire did not fetch")
    if missing:
        print(f"  {missing} manifest entries had no file on disk")
    print()
    for cat, n, b in rows:
        print(f"  {cat:<14} {n:>3} sources  {b/1e9:>7.1f} GB")
    if unranked:
        print(f"\n{unranked} sources have no rank or blurb yet. "
              f"Export the queue with: make review")
    return 0


def review(out, csv_path):
    """Export the curation queue: the part no script can write."""
    conn = sqlite3.connect(out)
    rows = conn.execute("""
        SELECT id, category, title, rank, blurb, article_count, bytes
        FROM sources ORDER BY category, COALESCE(rank, 9999), id""").fetchall()
    conn.close()

    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "category", "title", "rank", "blurb",
                    "articles", "gb"])
        for sid, cat, title, rank, blurb, arts, b in rows:
            w.writerow([sid, cat, title or "", rank if rank is not None else "",
                        blurb or "", arts or "", f"{(b or 0)/1e9:.2f}"])

    print(f"wrote {len(rows)} rows -> {csv_path}")
    print()
    print("Fill in 'rank' and 'blurb' for the ones worth featuring:")
    print("  rank   1-5 to pin it to the top of its category page; blank otherwise")
    print("  blurb  one line answering 'use this when...'")
    print("  category  change it freely; this column is authoritative on apply")
    print()
    print("Then: make curate")
    return 0


def apply(out, csv_path):
    """Apply a filled queue. Only ever touches the curation columns."""
    if not os.path.exists(csv_path):
        print(f"no such file: {csv_path}", file=sys.stderr)
        return 3

    conn = sqlite3.connect(out)
    known = {r[0] for r in conn.execute("SELECT id FROM sources")}
    changed = unknown = 0

    with open(csv_path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            sid = (row.get("id") or "").strip()
            if not sid:
                continue
            if sid not in known:
                unknown += 1
                print(f"  unknown id, skipped: {sid}", file=sys.stderr)
                continue

            rank_raw = (row.get("rank") or "").strip()
            try:
                rank = int(rank_raw) if rank_raw else None
            except ValueError:
                print(f"  {sid}: rank '{rank_raw}' is not a number, left unset",
                      file=sys.stderr)
                rank = None

            conn.execute(
                "UPDATE sources SET rank=?, blurb=?, category=COALESCE(?,category) "
                "WHERE id=?",
                (rank, (row.get("blurb") or "").strip() or None,
                 (row.get("category") or "").strip() or None, sid))
            changed += 1

    conn.commit()
    ranked = conn.execute(
        "SELECT COUNT(*) FROM sources WHERE rank IS NOT NULL").fetchone()[0]
    conn.close()

    print(f"applied {changed} rows; {ranked} sources now ranked")
    if unknown:
        print(f"  {unknown} rows had ids not in the catalog")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staging", help="acquire's staging directory")
    ap.add_argument("--sources", default="sources.psv")
    ap.add_argument("--out", required=True, help="catalog.db to write")
    ap.add_argument("--review", metavar="CSV", help="export the curation queue")
    ap.add_argument("--apply", metavar="CSV", help="apply a filled queue")
    ap.add_argument("--enrich", action="store_true",
                    help="fill filename-only metadata from the Kiwix catalog")
    args = ap.parse_args()

    if args.review:
        return review(args.out, args.review)
    if args.apply:
        return apply(args.out, args.apply)
    if args.enrich:
        if not args.staging:
            ap.error("--staging is required with --enrich")
        return enrich(args.staging, args.out)
    if not args.staging:
        ap.error("--staging is required when building the catalog")
    return build(args.staging, args.out, args.sources)


if __name__ == "__main__":
    sys.exit(main())
