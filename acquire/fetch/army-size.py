#!/usr/bin/env python3
"""Size the PDFs in a list of Internet Archive items, without downloading them."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
items = [l.strip() for l in open(sys.argv[1]) if l.strip()]
def one(i):
    try:
        d = json.loads(subprocess.run(["ia", "metadata", i], capture_output=True, text=True, timeout=120).stdout)
    except Exception:
        return (0, 0, 0)
    pdf = [f for f in d.get("files", []) if f["name"].lower().endswith(".pdf")]
    orig = [f for f in pdf if f.get("source") == "original"]
    return (len(pdf), sum(int(f.get("size", 0)) for f in pdf), sum(int(f.get("size", 0)) for f in orig))
with ThreadPoolExecutor(12) as ex:
    r = list(ex.map(one, items))
print(f"{len(items)} items | {sum(x[0] for x in r)} PDFs | all PDFs {sum(x[1] for x in r)/2**30:.1f} GB"
      f" | original uploads only {sum(x[2] for x in r)/2**30:.1f} GB")
