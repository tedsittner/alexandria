#!/usr/bin/env python3
"""Find damaged PDFs anywhere in staging: zero-filled (the data never got written), cut off (no end marker) or not
a PDF at all (a saved web page). Reads a few small pieces of each file, not the whole thing. Changes nothing.

    python3 pdf-sweep.py       about 20-40 minutes for the whole library; report in the probe folder
"""
import os, sys, time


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
OUT = os.environ.get("ALX_SWEEP_OUT", os.path.join(DELIVERY, "probe", "pdf-sweep.tsv"))
BLOCK = 65536
SKIP = ("lost+found/",)


def check(full, size):
    """Return (problem, detail) or None for a healthy-looking file."""
    if size == 0:
        return "empty", "0 bytes"
    with open(full, "rb") as f:
        head = f.read(BLOCK)
        tail_at = max(0, size - 16384)
        f.seek(tail_at)
        tail = f.read()
        mids = []
        for k in (1, 2, 3, 4):
            at = size * k // 5
            if BLOCK < at < tail_at - BLOCK:
                f.seek(at)
                mids.append((at, f.read(BLOCK)))
    if not head.strip(b"\x00"):
        zero_mid = sum(1 for _, b in mids if not b.strip(b"\x00"))
        return "zero-filled", "starts with %d KB of zeros; %d of %d samples further in are zeros too" % (
            BLOCK // 1024, zero_mid, len(mids))
    if b"%PDF" not in head[:1024]:
        low = head[:4096].lower()
        if b"<html" in low or b"<!doctype" in low:
            return "web page", "an HTML page saved under a .pdf name"
        return "not a PDF", "starts with %r" % head[:12]
    zeros = [at for at, b in mids if not b.strip(b"\x00")]
    if b"%%EOF" not in tail:
        if not tail.strip(b"\x00"):
            return "zero tail", "the end of the file is zeros (data never written)"
        return "cut off", "no end marker in the last 16 KB"
    if zeros:
        return "zero blocks", "%d of %d samples inside are all zeros (at %s)" % (
            len(zeros), len(mids), ", ".join("%.0f%%" % (100.0 * at / size) for at in zeros))
    return None


def main():
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    t0, n, bad = time.time(), 0, []
    for d, dirs, files in os.walk(STAGING):
        rel_d = os.path.relpath(d, STAGING)
        if rel_d.startswith(SKIP):
            continue
        dirs.sort()
        for fn in sorted(files):
            if not fn.lower().endswith(".pdf"):
                continue
            full = os.path.join(d, fn)
            rel = os.path.relpath(full, STAGING)
            try:
                st = os.stat(full)
                r = check(full, st.st_size)
            except OSError as e:
                r = ("unreadable", str(e)[:120])
                st = None
            n += 1
            if r:
                mt = time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)) if st else ""
                bad.append((r[0], rel, st.st_size if st else 0, mt, r[1]))
                print("  %-11s %s (%.1f MB, %s)" % (r[0], rel, (st.st_size if st else 0) / 1e6, mt), flush=True)
            if n % 2000 == 0:
                print("  ... %d PDFs checked, %d damaged, %.0f min" % (n, len(bad), (time.time() - t0) / 60), flush=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("problem\tpath\tbytes\tmodified\tdetail\n")
        for b in bad:
            f.write("\t".join(map(str, b)) + "\n")
    kinds = {}
    for b in bad:
        kinds[b[0]] = kinds.get(b[0], 0) + 1
    folders = {}
    for b in bad:
        k = "/".join(b[1].split("/")[:2])
        folders[k] = folders.get(k, 0) + 1
    print("\n== %d PDFs checked in %.0f min: %d look damaged (%s)" % (
        n, (time.time() - t0) / 60, len(bad), ", ".join("%d %s" % (v, k) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])) or "none"))
    for k, v in sorted(folders.items(), key=lambda kv: -kv[1])[:15]:
        print("   %4d  %s" % (v, k))
    print("== list: %s" % OUT)


if __name__ == "__main__":
    main()
