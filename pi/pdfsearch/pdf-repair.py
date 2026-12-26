#!/usr/bin/env python3
"""Repair the damaged PDFs that pdf-sweep.py found.

Survivor Library files are downloaded again from the site (the URL comes from staging/survivor/urls.txt, the list
survivor.sh made) and checked: the new copy must start like a PDF, end with an end marker, not be zero-filled, and
pdfinfo must read its page count. Only then is the damaged copy moved aside and the new one put in its place.
Files that have no good source (the Internet Archive's own copy is broken) are moved aside.

Nothing is deleted: damaged copies go to /mnt/workbench/work/pdfsearch/damaged/<same path>.
MANIFEST.sha256 is updated (new checksums; set-aside files taken out). Lists for the Pi:
    work/pdfsearch/repair/topush.txt        repaired files to push
    work/pdfsearch/repair/remove-on-pi.txt  set-aside files still on the Pi (remove them there after a preview)

    python3 pdf-repair.py          PREVIEW: says what it would do, changes nothing
    python3 pdf-repair.py --go     does it
"""
import hashlib, os, re, shutil, subprocess, sys, time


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
SWEEP = os.environ.get("ALX_SWEEP", os.path.join(DELIVERY, "probe", "pdf-sweep.tsv"))
DAMAGED = os.path.join(WORK, "damaged")
REPAIR = os.path.join(WORK, "repair")
TOPUSH = os.path.join(REPAIR, "topush.txt")
REMOVE = os.path.join(REPAIR, "remove-on-pi.txt")
MANIFEST = os.path.join(STAGING, "MANIFEST.sha256")
URLS = os.path.join(STAGING, "survivor", "urls.txt")
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"

# Set aside, not re-fetched: the source's own file is broken. What the library already has instead.
ALREADY_HAVE = {
    "Fm100-19.pdf": "FM 100-19 Domestic Support Operations (1993) and FM 100-19 Domestic Operations",
    "Fm3-19-17MilitaryWorkingDogs.pdf": "FM 3-19-17 Military Working Dogs (2005)",
    "Fm3-22-68_2006Crew-servedMachineGuns5.56-mmAnd7.62-mm.pdf": "two 2003 editions of FM 3-22.68",
    "Fm3-24Counterinsurgency.pdf": "UsArmyFm3-24CounterInsurgency2006.pdf",
    "Fm3-09.32MultiserviceProceduresForTheJointApplicationOfFirepower.pdf": "nothing (the one real loss)",
}


def healthy(path):
    """(ok, why) for a downloaded or existing PDF."""
    size = os.path.getsize(path)
    if size < 1024:
        return False, "only %d bytes" % size
    with open(path, "rb") as f:
        head = f.read(65536)
        f.seek(max(0, size - 16384))
        tail = f.read()
    if not head.strip(b"\x00"):
        return False, "zero-filled"
    if b"%PDF" not in head[:1024]:
        return False, "not a PDF (starts %r)" % head[:12]
    if b"%%EOF" not in tail:
        return False, "no end marker (cut off)"
    r = subprocess.run(["pdfinfo", path], capture_output=True, timeout=120)
    m = re.search(rb"^Pages:\s+(\d+)", r.stdout, re.M)
    if not m or int(m.group(1)) == 0:
        return False, "pdfinfo can't read it"
    return True, "%s pages, %.1f MB" % (m.group(1).decode(), size / 1e6)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def manifest_update(changes):
    """changes: {rel: new_digest or None (drop the line)}"""
    if not os.path.exists(MANIFEST) or not changes:
        return
    out, seen = [], set()
    for ln in open(MANIFEST, encoding="utf-8").read().splitlines():
        rel = ln[66:] if len(ln) > 66 and ln[64:66] == "  " else None
        if rel in changes:
            seen.add(rel)
            if changes[rel]:
                out.append(changes[rel] + "  " + rel)
            continue
        out.append(ln)
    for rel, d in changes.items():
        if d and rel not in seen:
            out.append(d + "  " + rel)
    with open(MANIFEST + ".part", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(MANIFEST + ".part", MANIFEST)


def aside(rel):
    dest = os.path.join(DAMAGED, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    k = 1
    while os.path.exists(dest):
        k += 1
        dest = os.path.join(DAMAGED, rel + ".%d" % k)
    shutil.move(os.path.join(STAGING, rel), dest)
    return dest


def main():
    go = "--go" in sys.argv
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    if not os.path.exists(SWEEP):
        sys.exit("STOP: %s is missing (run pdf-sweep.py first)" % SWEEP)
    rows = [ln.rstrip("\n").split("\t") for ln in open(SWEEP, encoding="utf-8") if not ln.startswith("problem\t")]
    urls = {}
    if os.path.exists(URLS):
        for u in open(URLS, encoding="utf-8"):
            u = u.strip()
            if u:
                urls.setdefault(u.rsplit("/", 1)[-1], u)
    plan = []
    for r in rows:
        if len(r) < 2:
            continue
        problem, rel = r[0], r[1]
        if not os.path.exists(os.path.join(STAGING, rel)):
            plan.append(("gone", rel, "no longer in staging"))
            continue
        ok, _ = healthy(os.path.join(STAGING, rel))
        if ok:
            plan.append(("fine", rel, "reads as a complete PDF now"))
        elif rel.startswith("survivor/") and rel.rsplit("/", 1)[-1] in urls:
            plan.append(("refetch", rel, urls[rel.rsplit("/", 1)[-1]]))
        else:
            base = rel.rsplit("/", 1)[-1]
            plan.append(("aside", rel, "%s; the library already has %s" % (problem, ALREADY_HAVE[base]) if base in ALREADY_HAVE
                         else "%s; no source to fetch again" % problem))
    print("== %s: %d files" % ("REPAIRING" if go else "PREVIEW (nothing changes; run with --go to do it)", len(plan)))
    for act, rel, why in plan:
        print("  %-8s %s\n           %s" % (act.upper(), rel, why))
    if not go:
        n = sum(1 for p in plan if p[0] == "refetch")
        print("\n== would download %d files from survivorlibrary.com, 5 seconds apart, and set aside %d"
              % (n, sum(1 for p in plan if p[0] == "aside")))
        return
    os.makedirs(os.path.join(REPAIR, "tmp"), exist_ok=True)
    changes, pushed, removed, failed = {}, [], [], []
    for act, rel, why in plan:
        if act == "aside":
            dest = aside(rel)
            changes[rel] = None
            removed.append(rel)
            print("  set aside: %s -> %s" % (rel, dest), flush=True)
        elif act == "refetch":
            tmp = os.path.join(REPAIR, "tmp", rel.rsplit("/", 1)[-1] + ".part")
            r = subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "3", "--retry-delay", "10",
                                "-A", UA, "-o", tmp, why])
            ok, info = (healthy(tmp) if r.returncode == 0 and os.path.exists(tmp) else (False, "download failed (curl %d)" % r.returncode))
            if not ok:
                failed.append(rel)
                print("  FAILED:   %s: %s (the damaged copy is left where it is)" % (rel, info), flush=True)
                if os.path.exists(tmp):
                    shutil.move(tmp, tmp[:-5] + ".bad")
            else:
                aside(rel)
                shutil.move(tmp, os.path.join(STAGING, rel))
                changes[rel] = sha256(os.path.join(STAGING, rel))
                pushed.append(rel)
                print("  repaired: %s (%s)" % (rel, info), flush=True)
            time.sleep(5)
    manifest_update(changes)
    with open(TOPUSH, "a", encoding="utf-8") as f:
        f.writelines(p + "\n" for p in pushed)
    with open(REMOVE, "a", encoding="utf-8") as f:
        f.writelines(p + "\n" for p in removed)
    print("\n== %d repaired, %d set aside, %d failed. Damaged copies are in %s" % (len(pushed), len(removed), len(failed), DAMAGED))
    print("== to push: %s   to remove on the Pi (after a preview): %s" % (TOPUSH, REMOVE))


if __name__ == "__main__":
    main()
