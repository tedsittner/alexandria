#!/usr/bin/env python3
"""OCR scanned PDFs in the library: add an invisible text layer so their words become searchable (Advanced search and
the PDF viewer's own find). The page pictures are left exactly as they are.

Runs on the workbench in WSL. Needs: sudo apt-get install -y ocrmypdf tesseract-ocr-eng

    python3 ocr-batch.py --list                       scanned folders, pages and a time estimate (from the survey)
    python3 ocr-batch.py reference/comms/arrl         OCR every scanned PDF in a folder (or give single PDF paths)
    python3 ocr-batch.py survivor/canning survivor/smithing --jobs 8
    python3 ocr-batch.py --batch ocr-batch1.txt --jobs 16    folders listed in a file, done in that order

For each PDF: ocrmypdf writes a new copy (pages that already have text are left alone); the copy is checked (same
page count, text found); then the ORIGINAL is moved to /mnt/workbench/work/pdfsearch/ocr/originals/<same path> and the
new copy takes its place in staging. Nothing is deleted. MANIFEST.sha256 gets the new checksum, and the path is added to
ocr/topush.txt for the next push to the Pi. Safe to stop (Ctrl-C) and re-run: finished PDFs are skipped.
"""
import argparse, collections, hashlib, os, re, shutil, subprocess, sys, time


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
WORKBENCH = _S.WORKBENCH if _S else os.environ.get("ALX_WORKBENCH", "/mnt/workbench")
DELIVERY = _S.DELIVERY if _S else os.environ.get("ALX_DELIVERY", os.path.expanduser("~"))

STAGING = _S.STAGING if _S else os.environ.get("ALX_STAGING", os.path.join(WORKBENCH, "staging"))
WORK = os.environ.get("ALX_PDFWORK", os.path.join(WORKBENCH, "work/pdfsearch"))
OCR = os.path.join(WORK, "ocr")
ORIG = os.path.join(OCR, "originals")
TMP = os.path.join(OCR, "tmp")
DONE = os.path.join(OCR, "done.tsv")
TOPUSH = os.path.join(OCR, "topush.txt")
SURVEY = os.path.join(WORK, "survey.tsv")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")


def survey():
    rows = {}
    for line in open(SURVEY, encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) == 6 and p[0] != "path":
            rows[p[0]] = (p[5], int(p[2] or 0))
    return rows


def done_set():
    out = {}
    if os.path.exists(DONE):
        for line in open(DONE, encoding="utf-8"):
            p = line.rstrip("\n").split("\t")
            if p and p[0] != "path":
                out[p[0]] = p
    return out


def finished(rel, done):
    """Done, unless the last try failed and the file has been replaced since (a repaired download gets another try)."""
    row = done.get(rel)
    if not row:
        return False
    if len(row) >= 7 and row[6] != "ok" and row[4].isdigit():
        try:
            return os.path.getsize(os.path.join(STAGING, rel)) == int(row[4])
        except OSError:
            return True
    return True


def pages_of(path):
    r = subprocess.run(["pdfinfo", path], capture_output=True, timeout=120)
    m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
    return int(m.group(1)) if m else 0


def text_pages(path, n):
    r = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", path, "-"], capture_output=True, timeout=120 + n)
    return sum(1 for pg in r.stdout.decode("utf-8", "replace").split("\f") if len(re.sub(r"\s", "", pg)) >= 15)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def update_manifest(rel, digest):
    if not os.path.exists(MANIFEST):
        return
    lines = open(MANIFEST, encoding="utf-8").read().splitlines()
    tail = "  " + rel
    out, hit = [], False
    for ln in lines:
        if ln.endswith(tail) and ln[:64].isalnum() and len(ln) == 64 + len(tail):
            out.append(digest + tail)
            hit = True
        else:
            out.append(ln)
    if not hit:
        out.append(digest + tail)
    with open(MANIFEST + ".part", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(MANIFEST + ".part", MANIFEST)


def probe(full):
    """A PDF the survey never saw: scan or partial if fewer than half of its first 4 pages have text."""
    n = pages_of(full)
    k = min(n, 4)
    r = subprocess.run(["pdftotext", "-q", "-l", str(k), "-enc", "UTF-8", full, "-"], capture_output=True, timeout=120)
    t = sum(1 for pg in r.stdout.decode("utf-8", "replace").split("\f")[:k] if len(pg.strip()) >= 200)
    return ("text" if k and t >= max(1, k // 2) else "partial" if t else "scan"), n


def queue(targets, sv):
    """PDFs to OCR, in the order the targets were given (sorted by path inside each folder), so a stopped batch has
    always finished the most important subjects first."""
    q, seen = [], set()
    for t in targets:
        t = t.strip("/")
        if t.lower().endswith(".pdf"):
            found = [t]
        else:
            base = os.path.join(STAGING, t)
            if not os.path.isdir(base):
                print("  not found, skipped: %s" % t, flush=True)
                continue
            found = []
            for d, dirs, files in os.walk(base):
                for f in files:
                    if not f.lower().endswith(".pdf"):
                        continue
                    rel = os.path.relpath(os.path.join(d, f), STAGING)
                    if rel not in sv:
                        sv[rel] = probe(os.path.join(d, f))
                    if sv[rel][0] in ("scan", "partial"):
                        found.append(rel)
        for rel in sorted(found):
            if rel not in seen:
                seen.add(rel)
                q.append(rel)
    return q


def measured_rate(done, jobs):
    """Seconds per page from finished PDFs, or a rough guess before the first one."""
    secs = [(int(r[3]), int(r[1])) for r in done.values() if len(r) >= 7 and r[6] == "ok" and r[1].isdigit()]
    if secs:
        return sum(s for s, _ in secs) / max(1, sum(n for _, n in secs)), True
    return 1.5 / max(1, jobs), False


def read_batch(path):
    """A batch file: one folder or PDF per line, relative to staging; # starts a comment."""
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*", help="folders or PDFs, relative to staging")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--batch", action="append", default=[], metavar="FILE",
                    help="read folders/PDFs from a file, one per line, in priority order")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")):
        sys.exit("STOP: the workbench drive is not mounted")
    if not os.path.exists(SURVEY):
        sys.exit("STOP: %s is missing (run pdf-survey.py first)" % SURVEY)
    for b in a.batch:
        a.targets += read_batch(b)
    sv = survey()
    done = done_set()
    if a.list or not a.targets:
        g = collections.OrderedDict()
        for rel, (kind, n) in sorted(sv.items()):
            if kind not in ("scan", "partial") or finished(rel, done):
                continue
            parts = rel.split("/")
            k = "/".join(parts[:2]) if len(parts) > 2 else parts[0] + "/"
            c = g.setdefault(k, [0, 0])
            c[0] += 1
            c[1] += n
        rate, measured = measured_rate(done, a.jobs)
        print("%-46s %6s %10s %10s" % ("folder", "PDFs", "pages", "est. time"))
        for k, (n, pg) in sorted(g.items(), key=lambda kv: -kv[1][1]):
            print("%-46.46s %6d %10s %9.1fh" % (k, n, "{:,}".format(pg), pg * rate / 3600))
        tot = sum(v[1] for v in g.values())
        print("\n%s scanned pages left in all: about %.0f hours at %.2f s/page (%s)"
              % ("{:,}".format(tot), tot * rate / 3600, rate, "measured" if measured else "a guess until the first batch is timed"))
        print("%d PDFs already done" % len(done))
        return
    for t in ("ocrmypdf", "pdfinfo", "pdftotext"):
        if not shutil.which(t):
            sys.exit("STOP: %s is not installed: sudo apt-get install -y ocrmypdf tesseract-ocr-eng poppler-utils" % t)
    os.makedirs(TMP, exist_ok=True)
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))          # leftovers from an interrupted run
    q = [r for r in queue(a.targets, sv) if not finished(r, done)]
    if not q:
        print("== nothing to do: no unfinished scanned PDFs in %d targets" % len(a.targets))
        return
    total_pages = sum(sv.get(r, ("", 0))[1] for r in q)
    rate, measured = measured_rate(done, a.jobs)
    print("== %d PDFs, %s pages to OCR with %d jobs: about %.1f hours%s" % (
        len(q), "{:,}".format(total_pages), a.jobs, total_pages * rate / 3600, "" if measured else " (a guess)"), flush=True)
    if not os.path.exists(DONE):
        open(DONE, "w").write("path\tpages\ttext_pages\tseconds\told_bytes\tnew_bytes\tresult\n")
    t_all, pages_all = time.time(), 0
    for i, rel in enumerate(q, 1):
        src = os.path.join(STAGING, rel)
        if not os.path.exists(src):
            print("  [%d/%d] missing, skipped: %s" % (i, len(q), rel))
            continue
        tmp = os.path.join(TMP, "ocr-%d.pdf" % os.getpid())
        n = pages_of(src)
        t0 = time.time()
        r = subprocess.run(["ocrmypdf", "--skip-text", "--output-type", "pdf", "--optimize", "0", "-l", "eng",
                            "--jobs", str(a.jobs), "--tesseract-timeout", "300", "--quiet", src, tmp],
                           capture_output=True)
        secs = time.time() - t0
        result = "ok"
        if r.returncode != 0 or not os.path.exists(tmp):
            result = "failed %d: %s" % (r.returncode, (r.stderr.decode("utf-8", "replace").strip().splitlines() or [""])[-1][:120])
        else:
            n2, tp = pages_of(tmp), text_pages(tmp, n)
            if n2 != n:
                result = "page count changed (%d -> %d): kept original" % (n, n2)
            elif tp < max(1, n * 0.2):
                result = "little text found (%d of %d pages): kept original" % (tp, n)
        if result == "ok":
            dest = os.path.join(ORIG, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            old = os.path.getsize(src)
            os.replace(src, dest)                 # original kept, same drive, nothing deleted
            shutil.move(tmp, src)
            update_manifest(rel, sha256(src))
            with open(TOPUSH, "a", encoding="utf-8") as f:
                f.write(rel + "\n")
            new = os.path.getsize(src)
        else:
            tp, old, new = 0, os.path.getsize(src), 0
            if os.path.exists(tmp):
                os.remove(tmp)
        with open(DONE, "a", encoding="utf-8") as f:
            f.write("\t".join(map(str, [rel, n, tp, round(secs), old, new, result])) + "\n")
        pages_all += n
        el = time.time() - t_all
        left = (total_pages - pages_all) * el / max(1, pages_all)
        print("  [%d/%d] %s: %d pages in %.0f s (%.1f s/page), %s; about %.1f h left" % (
            i, len(q), rel.rsplit("/", 1)[-1][:60], n, secs, secs / max(1, n),
            ("text on %d pages, %.0f -> %.0f MB" % (tp, old / 1e6, new / 1e6)) if result == "ok" else result, left / 3600),
            flush=True)
    print("== done. Next: python3 pdfindex.py to add the new text to the search, then push (topush.txt lists the files).")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nstopped; finished PDFs are kept and skipped next time.")
        sys.exit(1)
