import os, re, sys, time, urllib.request, collections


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
D = _ALX_STAGING + "/reference/wsu-extension/historical"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"}
bad = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
items = []
for line in open(sys.argv[1], encoding="utf-8"):
    date, title, urls = (line.rstrip("\n").split("\t") + ["", ""])[:3]
    if not urls: continue
    yr = date[:4] if date[:4].isdigit() and "1880" <= date[:4] <= "2030" else "undated"
    dec = yr[:3] + "0s" if yr != "undated" else yr
    base = bad.sub("", f"{date[:10]} {title}")[:120].rstrip(" .") or "untitled"
    for i, u in enumerate(urls.split()):
        items.append((u, os.path.join(D, dec, base + (f" ({i+1})" if i else ""))))
seen, used = set(), collections.Counter()
ok = skip = fail = dup = 0
for u, stem in items:
    if u in seen: dup += 1; continue
    seen.add(u); used[stem] += 1
    f = stem + (f" [{u.rstrip('/').split('/')[-1][-8:]}]" if used[stem] > 1 else "") + ".pdf"
    if os.path.exists(f): skip += 1; continue
    os.makedirs(os.path.dirname(f), exist_ok=True)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=180) as r, open(f + ".part", "wb") as o:
                head = r.read(4); o.write(head)
                while chunk := r.read(1 << 20): o.write(chunk)
            if head == b"%PDF": os.replace(f + ".part", f); ok += 1
            else: os.remove(f + ".part"); fail += 1; print("NOTPDF", u, flush=True)
            break
        except Exception as e:
            if attempt == 2: fail += 1; print("FAIL", u, e, flush=True)
            time.sleep(10)
    time.sleep(1)
print(f"=== done {time.strftime('%H:%M')}  ok {ok}  skipped {skip}  duplicate-listings {dup}  failed {fail}", flush=True)
