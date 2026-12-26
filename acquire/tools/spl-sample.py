#!/usr/bin/env python3
"""Copy a few real DailyMed labels (SPL XML) to the probe folder for testing dm-dose-index.py. Read-only."""
import os, re, zipfile, io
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
_ALX_DELIVERY = _S.DELIVERY if _S else os.environ.get("ALX_DELIVERY", os.path.expanduser("~"))
_ALX_WIN_HOME = _S.WIN_HOME if _S else os.environ.get("ALX_WIN_HOME", os.path.expanduser("~"))
SRC = _ALX_STAGING + "/medical"; OUT = _ALX_DELIVERY + "/probe/spl"; os.makedirs(OUT, exist_ok=True)
want = {"amoxicillin": "human_rx", "ketamine": "human_rx", "gentamicin": "human_rx", "acetaminophen": "human_otc",
        "ibuprofen": "human_otc", "ivermectin": "animal", "enrofloxacin": "animal", "penicillin g procaine": "animal"}
got = set()
for z in sorted(f for f in os.listdir(SRC) if f.startswith("dm_spl_release_") and f.endswith(".zip")):
    cat = next((c for c in ("human_rx", "human_otc", "animal") if c in z), None)
    if not cat or all(k in got for k, c in want.items() if c == cat):
        continue
    zf = zipfile.ZipFile(os.path.join(SRC, z)); inner = [n for n in zf.namelist() if n.endswith(".zip")]
    for i, n in enumerate(inner[:2500]):
        iz = zipfile.ZipFile(io.BytesIO(zf.read(n))); x = [m for m in iz.namelist() if m.lower().endswith(".xml")]
        if not x:
            continue
        data = iz.read(x[0]); head = data[:60000].decode("utf-8", "replace").lower()
        m = re.search(r"<title>(.*?)</title>", head, re.S); t = re.sub(r"<[^>]+>|\s+", " ", m.group(1)) if m else ""
        hit = next((k for k, c in want.items() if c == cat and k not in got and k in t), None)
        if hit or i < 3:
            open(os.path.join(OUT, "%s_%s_%d.xml" % (cat, (hit or "any").replace(" ", "-"), i)), "wb").write(data)
            if hit:
                got.add(hit); print("found", hit, "in", z, flush=True)
        if all(k in got for k, c in want.items() if c == cat):
            break
print("missing:", [k for k in want if k not in got])
print(len(os.listdir(OUT)), "files in", OUT)
