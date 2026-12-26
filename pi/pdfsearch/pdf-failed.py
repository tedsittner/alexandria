#!/usr/bin/env python3
"""Why couldn't the search index read these PDFs? Looks at every PDF the index marked as failed and says what is
wrong with it. Reads only: nothing is changed, moved or deleted.

    python3 pdf-failed.py        report on screen and in C:\\Alexandria\\probe\\failed-pdfs.txt
"""
import os, re, sqlite3, subprocess, sys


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
DB = os.environ.get("ALX_PDFDB", os.path.join(WORKBENCH, "work/pdfsearch/pdf.sqlite"))
OUT = os.path.join(DELIVERY, "probe", "failed-pdfs.txt")


def run(cmd, t):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=t)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        return None, "", "timed out after %d s" % t


def check(path):
    full = os.path.join(STAGING, path)
    if not os.path.exists(full):
        return "missing", "file is not in staging any more", {}
    size = os.path.getsize(full)
    with open(full, "rb") as f:
        head = f.read(2048)
        f.seek(max(0, size - 2048))
        tail = f.read()
    info = {"size": size}
    low = head.lower()
    if size == 0:
        return "empty", "0 bytes", info
    if not head.startswith(b"%PDF"):
        if b"<html" in low or b"<!doctype" in low:
            t = re.search(rb"<title>(.*?)</title>", head, re.I | re.S)
            return "not a PDF", "a saved web page%s" % (": " + t.group(1).decode("utf-8", "replace").strip()[:80] if t else ""), info
        i = head.find(b"%PDF")
        if 0 < i < 1024:
            info["junk"] = i
        else:
            return "not a PDF", "starts with %r" % head[:16], info
    if b"%%EOF" not in tail:
        info["truncated"] = True
    rc, out, err = run(["pdfinfo", full], 90)
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    info["pages"] = int(m.group(1)) if m else 0
    if re.search(r"^Encrypted:\s+yes", out, re.M):
        info["encrypted"] = re.search(r"^Encrypted:\s+(.*)$", out, re.M).group(1)
    info["pdfinfo"] = (err.strip().splitlines() or [""])[-1][:140] if rc != 0 or not m else ""
    rc2, txt, err2 = run(["pdftotext", "-q", "-l", "3", "-enc", "UTF-8", full, "-"], 240)
    chars = len(re.sub(r"\s", "", txt))
    info["text3"] = chars
    if rc2 is None:
        info["pdftotext"] = "timed out on the first 3 pages"
    elif rc2 != 0:
        info["pdftotext"] = (err2.strip().splitlines() or ["exit %d" % rc2])[-1][:140]
    # verdict
    if info.get("truncated") and not info["pages"]:
        return "truncated", "the download was cut off (no end marker) and the page list can't be read", info
    if info.get("encrypted") and not chars:
        return "locked", "encrypted: " + info["encrypted"][:100], info
    if not info["pages"]:
        return "damaged", "pdfinfo can't read it: " + (info["pdfinfo"] or "no page count"), info
    if chars >= 15:
        return "reads now", "text comes out now: probably a time-out during the index run", info
    if info.get("pdftotext"):
        return "damaged", "pages listed, but text extraction fails: " + info["pdftotext"], info
    return "scan", "readable, but the first pages have no text: a scan, for OCR", info


def main():
    if not os.path.exists(DB):
        sys.exit("STOP: %s is missing" % DB)
    db = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    rows = db.execute("SELECT path, pages, size, item_title FROM docs WHERE kind='failed' ORDER BY path").fetchall()
    lines = ["%d PDFs the search index could not read\n" % len(rows)]
    counts = {}
    for path, pages, size, item in rows:
        verdict, why, info = check(path)
        counts[verdict] = counts.get(verdict, 0) + 1
        extra = []
        if info.get("pages"):
            extra.append("%d pages" % info["pages"])
        if info.get("size") is not None:
            extra.append("%.1f MB" % (info["size"] / 1e6))
        if info.get("truncated"):
            extra.append("no end marker")
        if info.get("junk"):
            extra.append("%d junk bytes before %%PDF" % info["junk"])
        line = "%-10s %s\n           %s (%s)%s" % (verdict.upper(), path, why, ", ".join(extra),
                                                  ("  [" + item + "]") if item else "")
        print(line, flush=True)
        lines.append(line)
    summ = "\n== " + ", ".join("%d %s" % (v, k) for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
    print(summ)
    lines.append(summ)
    try:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("== report: %s" % OUT)
    except OSError as e:
        print("(could not write the report file: %s)" % e)


if __name__ == "__main__":
    main()
