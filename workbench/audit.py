#!/usr/bin/env python3
"""Read-only audit of the Alexandria staging disk against manifest, verified list and sources."""
import collections, csv, os, re
import sys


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
STG  = os.environ.get("STAGING", _ALX_STAGING)
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "acquire")   # sources.psv lives here
gb = lambda b: f"{b/2**30:,.2f} GB"
rp = os.path.realpath

man = {}
with open(f"{STG}/manifest.tsv") as f:
    for r in csv.DictReader(f, delimiter="\t"): man[r["id"]] = r
man_by_file = {}

ver = {}
if os.path.exists(f"{STG}/verified.tsv"):
    with open(f"{STG}/verified.tsv") as f:
        for r in csv.DictReader(f, delimiter="\t"): ver[rp(os.path.join(STG, r["file"]))] = r["verdict"]

src = []
for line in open(f"{ROOT}/sources.psv"):
    line = line.strip()
    if line and not line.startswith("#"):
        p = [x.strip() for x in line.split("|")]
        if len(p) >= 4: src.append(p)

disk, partial = {}, []
for dp, _, fn in os.walk(STG):
    for n in fn:
        p = os.path.join(dp, n)
        if n.endswith(".aria2"): partial.append(p); continue
        if n.endswith((".meta4", ".out", ".log", ".meta.json")) or n in ("manifest.tsv", "verified.tsv"): continue
        try: disk[rp(p)] = os.path.getsize(p)
        except OSError: pass

by_key = {}
for p_, s_ in disk.items():
    by_key.setdefault((os.path.relpath(p_, rp(STG)).split(os.sep)[0], s_), []).append(p_)
for i, r in man.items():
    top = os.path.relpath(rp(r["file"]), rp(STG)).split(os.sep)[0]
    for hit in by_key.get((top, int(r["bytes"])), []): man_by_file[hit] = i
print(f"== STAGING {STG}: {len(disk)} files, {gb(sum(disk.values()))}")
by_top = collections.defaultdict(lambda: [0, 0])
for p, s in disk.items():
    t = os.path.relpath(p, rp(STG)).split(os.sep)[0]; by_top[t][0] += 1; by_top[t][1] += s
for t, (n, s) in sorted(by_top.items(), key=lambda kv: -kv[1][1]):
    print(f"   {t:<12} {n:>6} files  {gb(s):>12}")

tracked = [p for p in disk if p in man_by_file]
passed  = [p for p in tracked if ver.get(p) == "PASS"]
failed  = [p for p in tracked if ver.get(p) not in (None, "PASS")]
print(f"\n== TRACKED in manifest: {len(tracked)} files, {gb(sum(disk[p] for p in tracked))}")
print(f"   verified PASS: {len(passed)}   not yet verified: {len(tracked)-len(passed)-len(failed)}   FAILED: {len(failed)}")
for p in failed: print(f"   FAILED  {os.path.relpath(p, rp(STG))}  ({ver[p]})")
for p in tracked:
    if p not in ver: print(f"   unverified  {man_by_file[p]:<16} {os.path.relpath(p, rp(STG))}  {gb(disk[p])}")

missing = [(i, r) for i, r in man.items() if i not in set(man_by_file.values())]
print(f"\n== IN MANIFEST BUT MISSING FROM DISK: {len(missing)}")
for i, r in missing: print(f"   {i:<16} {r['file']}")

untracked = [p for p in disk if p not in man_by_file]
groups = collections.defaultdict(list)
for p in untracked: groups[os.path.dirname(os.path.relpath(p, rp(STG)))].append(p)
print(f"\n== ON DISK BUT NOT IN MANIFEST: {len(untracked)} files, {gb(sum(disk[p] for p in untracked))}")
for d, ps in sorted(groups.items(), key=lambda kv: -sum(disk[p] for p in kv[1])):
    print(f"   {d or '.':<28} {len(ps):>5} files {gb(sum(disk[p] for p in ps)):>11}   e.g. {', '.join(os.path.basename(p) for p in ps[:3])}")

have = set(man)
todo = [s for s in src if s[1] != "manual" and s[0] not in have]
print(f"\n== IN sources.psv BUT NOT YET ACQUIRED: {len(todo)}")
for s in todo: print(f"   {s[0]:<16} {s[1]:<6} {s[2][:70]}")
print("   manual (need a human): " + ", ".join(s[0] for s in src if s[1] == "manual"))

print(f"\n== INCOMPLETE DOWNLOADS (.aria2 control files): {len(partial)}")
for p in partial: print(f"   {os.path.relpath(p, rp(STG))}")

books = collections.defaultdict(list)
for p in disk:
    b = os.path.basename(p)
    if b.endswith(".zim"): books[re.sub(r"_\d{4}-\d{2}\.zim$", "", b)].append(b)
dups = {k: v for k, v in books.items() if len(v) > 1}
print(f"\n== SAME ZIM PRESENT IN MORE THAN ONE BUILD: {len(dups)}")
for k, v in dups.items(): print(f"   {k}: {', '.join(sorted(v))}")
