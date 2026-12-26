#!/usr/bin/env python3
"""Check MANIFEST.sha256 against staging after an OCR batch, and fix it if asked.

    python3 manifest-check.py          look only: prints what is wrong, changes nothing
    python3 manifest-check.py --fix    then put it right (a copy of the manifest is kept first)
    python3 manifest-check.py --fix --drop-orphans   also remove the lines for files that are no longer in staging
                                       (only those listed in work/shelves/orphans.txt by the last look)
    python3 manifest-check.py --fix --no-add         correct and de-duplicate only; add no lines for unlisted files

What it checks:
  1. Every PDF the OCR batches replaced (pdfsearch/ocr/topush.txt) has exactly one line, with the checksum of the
     file as it is now. ocr-batch.py rewrites the whole manifest after each PDF, so two overlapping writes can drop a
     line (2 Nov: a_manual_of_modern_surgery_1899.pdf) or leave an old checksum.
  2. Files in staging that have no line at all, counted by top folder (site/, _system/, _transfer/ and lost+found/
     are not in the manifest by design and are skipped). --fix adds lines for them too, after the preview.
  3. Lines for files that are no longer in staging: reported only, never removed (WORKBENCH-ONLY.txt explains some).
  4. Paths listed more than once: --fix keeps one line, with the right checksum.
--fix stops if ocr-batch.py is still running. Nothing in staging is changed or deleted; only the manifest is rewritten.
"""
import collections, hashlib, os, shutil, sys, time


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

STAGING = os.environ.get("ALX_STAGING", _ALX_STAGING)
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")
OCR_LIST = os.environ.get("ALX_OCRLIST", _ALX_WORKBENCH + "/work/pdfsearch/ocr/topush.txt")
WORK = os.environ.get("ALX_SHELFWORK", _ALX_WORKBENCH + "/work/shelves")
SKIP = ("site/", "_system/", "_transfer/", "lost+found/")
SKIP_END = (".part", ".bad", ".failed")


def say(s):
    print(s, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ocr_running():
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if pid.isdigit() and int(pid) != me:
            try:
                cmd = open("/proc/%s/cmdline" % pid, "rb").read().split(b"\0")
            except OSError:
                continue
            if any(a.endswith(b"ocr-batch.py") for a in cmd):
                return True
    return False


def key(p):
    """The same file is written "./a/b" in the older lines and "a/b" in the newer ones."""
    return p[2:] if p.startswith("./") else p


def cached_hasher():
    """Checksums worked out before are reused while a file's size and time are unchanged (WORK/hash-cache.tsv)."""
    path = os.path.join(WORK, "hash-cache.tsv")
    cache = {}
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8", errors="surrogateescape"):
            p = ln.rstrip("\n").split("\t")
            if len(p) == 4:
                cache[p[0]] = (p[1], p[2], p[3])
    def h(rel):
        full = os.path.join(STAGING, rel)
        st = os.stat(full)
        stamp = (str(st.st_size), str(int(st.st_mtime)))
        c = cache.get(rel)
        if c and c[:2] == stamp:
            return c[2]
        d = sha256(full)
        cache[rel] = stamp + (d,)
        return d
    def save():
        os.makedirs(WORK, exist_ok=True)
        with open(path + ".part", "w", encoding="utf-8", errors="surrogateescape") as f:
            for rel, (a, b, d) in cache.items():
                f.write("%s\t%s\t%s\t%s\n" % (rel, a, b, d))
        os.replace(path + ".part", path)
    return h, save


def main():
    fix = "--fix" in sys.argv
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    if fix and ocr_running():
        sys.exit("STOP: ocr-batch.py is still running; run this after it finishes")
    t0 = time.time()
    h, save_cache = cached_hasher()
    lines = []
    by_key = collections.defaultdict(list)
    dotted = 0
    with open(MANIFEST, encoding="utf-8", errors="surrogateescape") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if len(ln) > 66:
                p = ln[66:]
                dotted += p.startswith("./")
                by_key[key(p)].append(len(lines))
            lines.append(ln)
    say("== manifest: %d lines, %d files (%d lines written ./path, the rest path; both mean the same file)" % (
        len(lines), len(by_key), dotted))

    # what each listed-or-staged file's line should be: decided below; index -> keep/drop/replace at the end
    replace, drop, append = {}, set(), []

    # 1. the OCR'd PDFs: exactly one line, with the checksum of the file as it is now
    ocr = []
    if os.path.exists(OCR_LIST):
        seen = set()
        for p in open(OCR_LIST, encoding="utf-8", errors="surrogateescape"):
            p = key(p.rstrip("\n"))
            if p and p not in seen:
                seen.add(p)
                ocr.append(p)
    say("== 1. %d OCR'd PDFs: checking each against its line(s)" % len(ocr))
    n_missing = n_stale = n_double = n_gone = 0
    examples = []
    for i, p in enumerate(ocr, 1):
        if not os.path.isfile(os.path.join(STAGING, p)):
            n_gone += 1
            continue
        d = h(p)
        ks = by_key.get(p, [])
        good = [k for k in ks if lines[k][:64] == d]
        if not ks:
            n_missing += 1
            append.append("%s  %s" % (d, p))
            examples.append("no line: " + p)
        elif len(ks) > 1 or not good:
            if not good:
                n_stale += 1
                examples.append("old checksum: " + p)
                replace[ks[0]] = "%s  %s" % (d, lines[ks[0]][66:])
                drop.update(ks[1:])
            else:
                n_double += 1
                examples.append("listed %d times: %s" % (len(ks), p))
                drop.update(k for k in ks if k != good[0])
        if i % 500 == 0:
            say("   %d of %d checked, %.0f min" % (i, len(ocr), (time.time() - t0) / 60))
    save_cache()
    say("   no line: %d   old checksum: %d   listed twice (old ./ line kept beside the new one): %d   not in staging: %d" % (
        n_missing, n_stale, n_double, n_gone))
    for e in examples[:12]:
        say("     " + e)

    # 2. and 3. staging against the manifest
    say("== 2. files in staging with no line")
    on_disk = set()
    for root, dirs, files in os.walk(STAGING):
        rel_root = os.path.relpath(root, STAGING)
        rel_root = "" if rel_root == "." else rel_root + "/"
        dirs[:] = [d for d in dirs if not (rel_root + d + "/").startswith(SKIP)]
        for n in files:
            if not n.endswith(SKIP_END):
                on_disk.add(rel_root + n)
    unlisted = sorted(p for p in on_disk if "/" in p and p not in by_key and p not in ocr)
    counts = collections.Counter(p.split("/")[0] for p in unlisted)
    for top, n in counts.most_common(20):
        say("   %6d  %s/" % (n, top))
    say("   %d in all; the list is in %s/unlisted.txt" % (len(unlisted), WORK))
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "unlisted.txt"), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("".join(p + "\n" for p in unlisted))
    orphans = sorted(p for p in by_key if p not in on_disk and not p.startswith(SKIP))
    say("== 3. lines for files not in staging: %d (reported only; nothing is removed; list in %s/orphans.txt)" % (len(orphans), WORK))
    with open(os.path.join(WORK, "orphans.txt"), "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("".join(p + "\n" for p in orphans))
    for p in orphans[:10]:
        say("     %s" % p)

    # 4. other files listed more than once
    others = [p for p, ks in by_key.items() if len(ks) > 1 and p not in set(ocr)]
    say("== 4. other files listed more than once: %d" % len(others))
    for p in others:
        ks = by_key[p]
        if len({lines[k][:64] for k in ks}) == 1:
            drop.update(ks[1:])                      # the same checksum twice: keep one
        elif p in on_disk:
            d = h(p)
            good = [k for k in ks if lines[k][:64] == d]
            keep = good[0] if good else ks[0]
            if not good:
                replace[keep] = "%s  %s" % (d, lines[keep][66:])
            drop.update(k for k in ks if k != keep)
    save_cache()

    if not fix:
        say("\nNothing changed. Run it again with --fix to: add lines for the %d unlisted files, correct %d, and remove %d "
            "extra copies of lines (one line is always kept for every file)." % (len(unlisted) + n_missing, len(replace), len(drop)))
        return
    say("\n== fixing")
    if "--no-add" not in sys.argv:
        for p in unlisted:
            append.append("%s  %s" % (h(p), p))
    if "--drop-orphans" in sys.argv:
        gone = set(orphans)
        n0 = len(drop)
        for p in gone:
            drop.update(by_key.get(p, []))
        say("   lines removed for %d files no longer in staging: %d" % (len(gone), len(drop) - n0))
    save_cache()
    backup = os.path.join(WORK, "MANIFEST.sha256.before-check-%d" % time.time())
    shutil.copy2(MANIFEST, backup)
    out = [replace.get(k, ln) for k, ln in enumerate(lines) if k not in drop] + append
    with open(MANIFEST + ".part", "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(out) + "\n")
    os.replace(MANIFEST + ".part", MANIFEST)
    say("   manifest rewritten: %d lines (was %d): %d added, %d corrected, %d extra copies removed. Old copy: %s" % (
        len(out), len(lines), len(append), len(replace), len(drop), backup))
    say("   %.0f min" % ((time.time() - t0) / 60))


if __name__ == "__main__":
    main()
