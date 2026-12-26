#!/usr/bin/env python3
"""Survey every PDF in the library before building a full-text search index. Reads only; changes nothing.

For each PDF: page count, and how much text its first pages hold (so scanned picture-only PDFs show up).
Prints a summary per collection and an estimate of the index size; writes the details to
/mnt/workbench/work/pdfsearch/survey.tsv and the summary to C:\\Alexandria\\pdfsearch\\survey.txt.

Needs poppler-utils (pdfinfo, pdftotext): sudo apt-get install -y poppler-utils
"""
import collections, os, re, subprocess, sys, time
from multiprocessing import Pool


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
WORK = os.path.join(WORKBENCH, "work/pdfsearch")
SUMMARY = os.path.join(DELIVERY, "pdfsearch", "survey.txt")
SKIP_TOP = {"site", "_system", "_transfer", "lost+found"}
SAMPLE_PAGES = 4          # pages read per PDF to judge text vs scan
TEXT_PER_PAGE = 200       # characters a page needs to count as having text


def find_pdfs():
    for top in sorted(os.listdir(STAGING)):
        if top in SKIP_TOP or top.startswith("."):
            continue
        base = os.path.join(STAGING, top)
        if os.path.isfile(base):
            continue
        for d, dirs, files in os.walk(base):
            dirs[:] = sorted(x for x in dirs if not x.startswith("."))
            for f in sorted(files):
                if f.lower().endswith(".pdf"):
                    yield os.path.relpath(os.path.join(d, f), STAGING)


def group(rel):
    parts = rel.split("/")
    if len(parts) <= 2:
        return parts[0] + "/ (loose files)"
    return "/".join(parts[:2])


def run(cmd, timeout):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return -1, ""


def probe(rel):
    p = os.path.join(STAGING, rel)
    size = os.path.getsize(p)
    rc, info = run(["pdfinfo", p], 60)
    m = re.search(r"^Pages:\s+(\d+)", info, re.M)
    if rc != 0 or not m:
        return rel, size, 0, 0, 0, "unreadable" if rc != -1 else "timeout"
    pages = int(m.group(1))
    n = min(pages, SAMPLE_PAGES)
    rc, txt = run(["pdftotext", "-q", "-l", str(n), "-enc", "UTF-8", p, "-"], 120)
    chars = len(re.sub(r"\s+", " ", txt).strip())
    with_text = sum(1 for pg in txt.split("\f")[:n] if len(pg.strip()) >= TEXT_PER_PAGE)
    kind = "text" if with_text >= max(1, n // 2) else ("partial" if with_text else "scan")
    return rel, size, pages, n, chars, kind


def main():
    for t in ("pdfinfo", "pdftotext"):
        if subprocess.run(["which", t], capture_output=True).returncode:
            print("STOP: %s is not installed: sudo apt-get install -y poppler-utils" % t)
            return 1
    if not os.path.isfile(os.path.join(WORKBENCH, ".alexandria-workbench")):
        print("STOP: the workbench drive is not mounted")
        return 1
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(os.path.dirname(SUMMARY), exist_ok=True)
    pdfs = list(find_pdfs())
    print("== %d PDFs found; reading the first %d pages of each" % (len(pdfs), SAMPLE_PAGES), flush=True)
    t0 = time.time()
    rows = []
    with Pool(6) as pool:
        for i, r in enumerate(pool.imap_unordered(probe, pdfs, chunksize=8), 1):
            rows.append(r)
            if i % 1000 == 0:
                print("  %d/%d (%.0f min)" % (i, len(pdfs), (time.time() - t0) / 60), flush=True)
    rows.sort()
    with open(os.path.join(WORK, "survey.tsv"), "w", encoding="utf-8") as f:
        f.write("path\tbytes\tpages\tsampled\tchars\tkind\n")
        for r in rows:
            f.write("\t".join(map(str, r)) + "\n")

    G = collections.OrderedDict()
    tot = collections.Counter()
    for rel, size, pages, n, chars, kind in rows:
        g = G.setdefault(group(rel), collections.Counter())
        est = (chars / n * pages) if n and kind != "scan" else 0
        for c in (g, tot):
            c["pdfs"] += 1
            c["pages"] += pages
            c["bytes"] += size
            c[kind] += 1
            c["scan_pages"] += pages if kind == "scan" else 0
            c["est"] += est
    out = []
    w = out.append
    w("PDF survey, %s: %d PDFs, %s pages, %.1f GB of PDF" % (time.strftime("%Y-%m-%d"), tot["pdfs"],
      "{:,}".format(tot["pages"]), tot["bytes"] / 1e9))
    w("")
    w("%-44s %7s %10s %7s %7s %7s %9s" % ("collection", "PDFs", "pages", "text", "partial", "scan", "text MB"))
    for k, g in sorted(G.items(), key=lambda kv: -kv[1]["pages"]):
        w("%-44.44s %7d %10s %7d %7d %7d %9.0f" % (k, g["pdfs"], "{:,}".format(g["pages"]), g["text"], g["partial"],
          g["scan"], g["est"] / 1e6))
    w("")
    w("unreadable or timed out: %d (listed in survey.tsv)" % (tot["unreadable"] + tot["timeout"]))
    w("scanned pages with no text (need OCR to be searchable): %s" % "{:,}".format(tot["scan_pages"]))
    w("estimated text: %.0f MB; estimated index on the Pi: %.1f-%.1f GB (text kept for the result snippets, plus the "
      "word index)" % (tot["est"] / 1e6, tot["est"] * 1.4 / 1e9, tot["est"] * 2.0 / 1e9))
    w("survey took %.0f minutes" % ((time.time() - t0) / 60))
    text = "\n".join(out)
    print(text)
    with open(SUMMARY, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print("== summary saved to the working folder (pdfsearch\\survey.txt)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
