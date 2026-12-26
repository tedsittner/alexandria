#!/usr/bin/env python3
"""Replace the damaged Survivor Library PDFs whose copies on survivorlibrary.com are broken too (checked 1 Nov:
byte-for-byte the same as ours).

The twelve American Bee Journal volumes come from the Internet Archive, which holds the same UMass Amherst scans whole.
Each download must match the md5 the Archive lists for it and pass the same checks as pdf-repair.py, and the item's
volume label must match the volume we expect; only then is the damaged copy moved aside and the new one put in its
place, under the same name. The four with no good copy anywhere are moved aside.

Nothing is deleted: damaged copies go to /mnt/workbench/work/pdfsearch/damaged/<same path>.
MANIFEST.sha256 is updated, and the same lists as pdf-repair.py are added to:
    work/pdfsearch/repair/topush.txt        replaced files to push
    work/pdfsearch/repair/remove-on-pi.txt  set-aside files still on the Pi (remove them there after a preview)
    work/pdfsearch/repair/ia-sources.tsv    where each replacement came from

    python3 pdf-refetch-ia.py          PREVIEW: says what it would do, changes nothing
    python3 pdf-refetch-ia.py --go     does it
"""
import hashlib, json, os, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util
_spec = importlib.util.spec_from_file_location("pdf_repair", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf-repair.py"))
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

STAGING, REPAIR, SWEEP = R.STAGING, R.REPAIR, R.SWEEP
SOURCES = os.path.join(REPAIR, "ia-sources.tsv")

# file name -> (Internet Archive item, volume the item must be labeled with)
IA = {
    "american_bee_journal_vol_18_1882.pdf": ("americanbeejourn1882hami", "v.18"),
    "american_bee_journal_vol_26_1890.pdf": ("americanbeejourn2690hami", "v.26"),
    "american_bee_journal_vol_30_1892.pdf": ("americanbeejourn3092hami", "v.30"),
    "american_bee_journal_vol_31_1893.pdf": ("americanbeejourn3193hami", "v.31"),
    "american_bee_journal_vol_32_1893.pdf": ("americanbeejourn3293hami", "v.32"),
    "american_bee_journal_vol_33_1894.pdf": ("americanbeejourn3394hami", "v.33"),
    "american_bee_journal_vol_34_1894.pdf": ("americanbeejourn34hami", "v.34"),
    "american_bee_journal_vol_35_1895.pdf": ("americanbeejourn3595hami", "v.35"),
    "american_bee_journal_vol_36_1896.pdf": ("americanbeejourn3696hami", "v.36"),
    "american_bee_journal_vol_37_1897.pdf": ("americanbeejourn371897hami", "v.37"),
    "american_bee_journal_vol_38_1898.pdf": ("americanbeejourn3898hami", "v.38"),
    "american_bee_journal_vol_39_1899.pdf": ("americanbeejourn3999hami", "v.39"),
}
# No good copy found anywhere: set aside.
NO_SOURCE = {
    "1001_household_hints_1910.pdf": "the file stops at 2 MB of 11.8 MB at the source too",
    "how_to_manage_a_retail_shoe_store_1888.pdf": "broken at the source; no other scan found",
    "hygiene_of_the_boot_and_shoe_industry_in_massachusetts_1912.pdf": "broken at the source; no other scan found",
    "nuclear_war_survival_skills_september_1979.pdf": "broken at the source; the later edition is covered below",
}


def curl(args, timeout=None):
    return subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "3", "--retry-delay", "10", "-A", R.UA] + args,
                          capture_output=True, timeout=timeout)


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ia_pdf(item, want_vol):
    """(url, size, md5, label) for the item's main PDF, or (None, why)."""
    r = curl(["-m", "60", "https://archive.org/metadata/%s" % item])
    if r.returncode:
        return None, "metadata request failed (curl %d)" % r.returncode
    try:
        meta = json.loads(r.stdout)
    except ValueError:
        return None, "metadata is not JSON"
    vol = str((meta.get("metadata") or {}).get("volume", ""))
    if not (vol == want_vol or vol.startswith(want_vol + " ")):
        return None, "the item is labeled %r, not %s" % (vol, want_vol)
    pdfs = [f for f in meta.get("files", []) if f.get("name", "").lower().endswith(".pdf")]
    main = [f for f in pdfs if f["name"] == item + ".pdf"] or [f for f in pdfs if not f["name"].endswith("_bw.pdf")]
    if not main:
        return None, "no PDF in the item"
    f = max(main, key=lambda f: int(f.get("size", 0)))
    return ("https://archive.org/download/%s/%s" % (item, f["name"]), int(f.get("size", 0)), f.get("md5", ""), vol), None


def main():
    go = "--go" in sys.argv
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    if not os.path.exists(SWEEP):
        sys.exit("STOP: %s is missing" % SWEEP)
    rels = {}
    for ln in open(SWEEP, encoding="utf-8"):
        p = ln.rstrip("\n").split("\t")
        if len(p) >= 2 and not ln.startswith("problem\t"):
            rels[p[1].rsplit("/", 1)[-1]] = p[1]

    plan = []
    for base in list(IA) + list(NO_SOURCE):
        rel = rels.get(base)
        if not rel:
            plan.append(("skip", base, None, "not in the sweep list"))
        elif not os.path.exists(os.path.join(STAGING, rel)):
            plan.append(("skip", base, rel, "no longer in staging (already handled?)"))
        elif R.healthy(os.path.join(STAGING, rel))[0]:
            plan.append(("skip", base, rel, "reads as a complete PDF now"))
        elif base in IA:
            plan.append(("replace", base, rel, "from archive.org/details/%s" % IA[base][0]))
        else:
            plan.append(("aside", base, rel, NO_SOURCE[base]))

    print("== %s" % ("REPLACING" if go else "PREVIEW (nothing changes; run with --go to do it)"))
    for act, base, rel, why in plan:
        print("  %-8s %s\n           %s" % (act.upper(), rel or base, why))
    nwss = []
    for root, _, files in os.walk(STAGING):
        for n in files:
            if "nuclear" in n.lower() and "survival" in n.lower() and n != "nuclear_war_survival_skills_september_1979.pdf":
                nwss.append(os.path.relpath(os.path.join(root, n), STAGING))
    print("\n  Other copies of Nuclear War Survival Skills in the library:")
    for p in sorted(nwss) or ["  (none found)"]:
        ok, info = R.healthy(os.path.join(STAGING, p)) if p.endswith(".pdf") else (True, "not a PDF")
        print("    %s  (%s)" % (p, info if ok else "BROKEN: " + info))
    if not go:
        print("\n== would download %d volumes from the Internet Archive, 5 seconds apart (about 1.1 GB), and set aside %d"
              % (sum(1 for p in plan if p[0] == "replace"), sum(1 for p in plan if p[0] == "aside")))
        return

    os.makedirs(os.path.join(REPAIR, "tmp"), exist_ok=True)
    changes, pushed, removed, failed, sources = {}, [], [], [], []
    for act, base, rel, why in plan:
        if act == "aside":
            dest = R.aside(rel)
            changes[rel] = None
            removed.append(rel)
            print("  set aside: %s -> %s" % (rel, dest), flush=True)
        elif act == "replace":
            item, vol = IA[base]
            got, err = ia_pdf(item, vol)
            if not got:
                failed.append(rel)
                print("  FAILED:   %s: %s" % (rel, err), flush=True)
                continue
            url, size, want_md5, label = got
            tmp = os.path.join(REPAIR, "tmp", base + ".ia.part")
            r = curl(["-o", tmp, url])
            if r.returncode or not os.path.exists(tmp):
                ok, info = False, "download failed (curl %d)" % r.returncode
            elif want_md5 and md5(tmp) != want_md5:
                ok, info = False, "md5 does not match the Archive's"
            else:
                ok, info = R.healthy(tmp)
            if not ok:
                failed.append(rel)
                print("  FAILED:   %s: %s (the damaged copy is left where it is)" % (rel, info), flush=True)
                if os.path.exists(tmp):
                    shutil.move(tmp, tmp[:-5] + ".bad")
            else:
                R.aside(rel)
                shutil.move(tmp, os.path.join(STAGING, rel))
                changes[rel] = R.sha256(os.path.join(STAGING, rel))
                pushed.append(rel)
                sources.append("%s\t%s\t%s\n" % (rel, url, label))
                print("  replaced: %s (%s, %s)" % (rel, info, label), flush=True)
            time.sleep(5)
    R.manifest_update(changes)
    with open(R.TOPUSH, "a", encoding="utf-8") as f:
        f.writelines(p + "\n" for p in pushed)
    with open(R.REMOVE, "a", encoding="utf-8") as f:
        f.writelines(p + "\n" for p in removed)
    with open(SOURCES, "a", encoding="utf-8") as f:
        f.writelines(sources)
    print("\n== %d replaced, %d set aside, %d failed. Damaged copies are in %s" % (len(pushed), len(removed), len(failed), R.DAMAGED))
    print("== to push: %s   to remove on the Pi (after a preview): %s" % (R.TOPUSH, R.REMOVE))


if __name__ == "__main__":
    main()
