"""The radio finder: every frequency source in the library in one searchable table, shown at the top of the
Comms & Radio shelf (build.py renders the shelf; assets/radio.js draws the finder from radio/radio.json).

Sources (each optional except the bundled data files):
  data/noaa-nwr-wa.json                   NOAA Weather Radio transmitters and county SAME codes (weather.gov)
  data/channel-plans.json                 fixed channel plans: FRS/GMRS, MURS, marine VHF, ham calling (FCC, USCG, ARRL)
  data/interop-channels.json              national interoperability channels (NIFOG), if present
  data/wa-places.json                     Washington town and peak names -> county and coordinates (library OSM copy)
  <staging>/reference/comms/radioreference-wa-*.json   RadioReference download (rr_fetch.py); newest used
  <staging>/reference/comms/RB-chirp-*.csv             RepeaterBook export in CHIRP format; newest used
"""
import csv, glob, json, math, os, re

import sitecfg as S

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
HOME = {"King": {"same": "053033", "label": "King County", "town": "Seattle", "lat": 47.6062, "lon": -122.3321},     # the two
        "Spokane": {"same": "053063", "label": "Spokane County", "town": "Spokane", "lat": 47.6588, "lon": -117.4260}}   # places it sorts by: use your own
WA_BOX = (45.4, 49.1, -125.0, -116.8)
SOURCES = [("wx", "Weather radio"), ("rr", "Public safety and services"), ("rep", "Ham repeaters"),
           ("ham", "Ham simplex calling"), ("frs", "FRS / GMRS"), ("murs", "MURS"), ("marine", "Marine VHF"),
           ("interop", "Interoperability")]
PLAN_SRC = {"FRS / GMRS": "frs", "MURS": "murs", "Marine VHF": "marine", "Ham simplex calling": "ham",
            "Interoperability": "interop"}
TX = {"n": "No license needed", "g": "GMRS license", "h": "Ham license", "m": "Aboard a boat", "l": "Listen only"}


def _json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, 5) if x else None


def _lk(L, kind, key, field):
    v = (L.get(kind) or {}).get(str(key))
    return (v[0].get(field) or "") if isinstance(v, list) and v and isinstance(v[0], dict) else ""


def band(mhz):
    for lo, hi, name in ((28, 29.7, "10 m"), (50, 54, "6 m"), (144, 148, "2 m"), (219, 225, "1.25 m"),
                         (420, 450, "70 cm"), (902, 928, "33 cm"), (1240, 1300, "23 cm")):
        if lo <= mhz <= hi:
            return name
    return ""


# ---------------------------------------------------------------- places (for repeaters)
KIND_RANK = {"city": 0, "town": 1, "village": 2, "suburb": 3, "hamlet": 4, "locality": 5, "neighbourhood": 6,
             "isolated_dwelling": 7, "peak": 3, "ridge": 5, "hill": 5}


def _norm(s):
    s = s.lower().replace(".", " ")
    s = re.sub(r"\bmtn\b", "mountain", s)
    s = re.sub(r"\bmt\b", "mount", s)
    s = re.sub(r"\bpt\b", "point", s)
    s = re.sub(r"\bst\b", "saint", s)
    return re.sub(r"[^a-z0-9 ]+", " ", re.sub(r"\s+", " ", s)).strip()


# places OpenStreetMap maps as areas rather than points, so the points-only extract misses them
ALIASES = [("Bainbridge Island", "town", 47.6262, -122.5212, "Kitsap"), ("Vashon Island", "island", 47.4473, -122.4598, "King"),
           ("Vashon", "village", 47.4473, -122.4598, "King"), ("Camano Island", "island", 48.1823, -122.4793, "Island"),
           ("Tulalip", "village", 48.0687, -122.2918, "Snohomish"), ("Lopez Island", "island", 48.4826, -122.8818, "San Juan"),
           ("Bryn Mawr-Skyway", "suburb", 47.4943, -122.2404, "King"), ("Camp Murray", "locality", 47.1173, -122.5633, "Pierce"),
           ("Moxee City", "town", 46.5568, -120.3876, "Yakima"), ("Anderson Island", "island", 47.1590, -122.7052, "Pierce")]


def place_index():
    d = _json(os.path.join(DATA, "wa-places.json"), {}) or {}
    d.setdefault("places", [])
    d["places"] = d["places"] + [[n, k, la, lo, c, None] for n, k, la, lo, c in ALIASES] if d["places"] else []
    idx = {}
    for name, kind, lat, lon, county, ele in d.get("places", []):
        for k in {_norm(name), _norm(re.sub(r"^(mount|mt\.?) ", "", name, flags=re.I) + " mountain")
                  if kind == "peak" and re.match(r"(?i)(mount|mt\.?) ", name) else _norm(name)}:
            idx.setdefault(k, []).append((KIND_RANK.get(kind, 8), lat, lon, county, kind))
    for v in idx.values():
        v.sort()
    return idx


def locate(text, idx):
    """'Issaquah, East Tiger Mtn' -> (county, lat, lon): county of the town, coordinates of the site if known."""
    if not idx:
        return None, None, None
    parts = [p.strip() for p in re.split(r"[,/;()]| - ", text) if p.strip()]
    town = site = None
    for i, p in enumerate(parts):
        hit = idx.get(_norm(p)) or idx.get(_norm(re.sub(r"(?i)^(north|south|east|west|n|s|e|w)\.? ", "", p)))
        if hit:
            if i == 0 and town is None:
                town = hit[0]
            elif site is None:
                # a site name can exist in several counties: take the one nearest the town
                site = min(hit, key=lambda h: (h[1] - town[1]) ** 2 + (h[2] - town[2]) ** 2) if town else hit[0]
    best = site or town
    county = (town or site)[3] if (town or site) else None
    return county, (best[1] if best else None), (best[2] if best else None)


# ---------------------------------------------------------------- sources -> rows
# row: [src, counties ([] = everywhere, ["*"] = statewide agency, ["?"] = place unknown), group, sub, out, in,
#       tone, mode, name, descr, service, enc, tx, lat, lon]

def rows_noaa(nwr):
    st = {s["call"]: s for s in nwr["stations"]}
    served = {}
    for c in nwr["counties"]:
        served.setdefault(c["call"], set()).add(c["county"])
    out = []
    for call, cs in sorted(served.items()):
        s = st.get(call, {})
        out.append(["wx", sorted(cs), "NOAA Weather Radio", s.get("wfo", ""), _f(s.get("mhz")), None, "", "FM", call,
                    "%s transmitter%s" % (s.get("site", ""), "" if s.get("status", "NORMAL") == "NORMAL" else
                                          " (%s)" % s.get("status")), "Weather", 0, "l", None, None])
    return out


def rows_repeaters(staging, idx):
    files = sorted(glob.glob(os.path.join(staging, "reference", "comms", "RB-chirp-*.csv")))
    if not files:
        return [], None, 0
    rows, located = [], 0
    with open(files[-1], encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            out = _f(r.get("Frequency"))
            if not out:
                continue
            dup, off = (r.get("Duplex") or "").strip(), _f(r.get("Offset")) or 0.0
            inp = round(out + off, 5) if dup == "+" else round(out - off, 5) if dup == "-" else off if dup == "split" else None
            t = (r.get("Tone") or "").strip()
            tone = {"Tone": "%s" % r.get("rToneFreq"), "TSQL": "%s TSQL" % r.get("cToneFreq"),
                    "DTCS": "D%s" % r.get("DtcsCode")}.get(t, "")
            mode = {"DIG": "DMR", "DV": "D-STAR", "Auto": "FM / digital"}.get(r.get("Mode") or "", r.get("Mode") or "")
            loc = (r.get("Comment") or "").strip()
            county, lat, lon = locate(loc, idx)
            located += bool(county)
            rows.append(["rep", [county] if county else ["?"], "Ham repeaters", band(out), out, inp, tone, mode,
                         (r.get("Name") or "").strip(), loc, "Amateur", 0, "h", lat, lon])
    return rows, os.path.basename(files[-1]), located


def rows_plans():
    out, notes = [], {}
    for fn in ("channel-plans.json", "interop-channels.json"):
        d = _json(os.path.join(DATA, fn), {}) or {}
        notes.update(d.get("sources") or {})
        for c in d.get("channels", []):
            src = PLAN_SRC.get(c["plan"], "interop")
            out.append([src, [], c["plan"], c.get("group", ""), c["out"], c.get("in"), c.get("tone", ""), c.get("mode", "FM"),
                        c["name"], c["descr"], c.get("service", c["plan"]), 0, c["tx"], None, None])
    return out, notes


def rows_rr(staging):
    files = sorted(glob.glob(os.path.join(staging, "reference", "comms", "radioreference-wa-*.json")))
    if not files:
        return [], [], None
    d = _json(files[-1], {})
    L = d.get("lookups") or {}
    mode = lambda m: _lk(L, "mode", m, "modeName") or ("" if m in (None, "") else str(m))
    tags = lambda ts: ", ".join(x for x in (_lk(L, "tag", t.get("tagId"), "tagDescr")
                                           for t in ts or [] if isinstance(t, dict)) if x)
    counties = [c for c in d.get("counties", []) if (c.get("fips") or "") != "053000"]
    ct = {c["ctid"]: c["countyName"] for c in counties}
    R = []

    def add(cnames, group, cats, agency):
        for c in cats or []:
            for sc in c.get("subcats") or []:
                sub = sc.get("scName") or ""
                if agency and c.get("cName") and c["cName"] != sub:
                    sub = "%s · %s" % (c["cName"], sub)
                lat, lon = _f(sc.get("lat")), _f(sc.get("lon"))
                amateur = "amateur" in ("%s %s %s" % (group or "", c.get("cName") or "", sub)).lower()
                for f in sc.get("freqs") or []:
                    if not _f(f.get("out")):
                        continue
                    tg = tags(f.get("tags"))
                    ham = bool(band(_f(f.get("out")))) and (amateur or "ham" in tg.lower())
                    R.append(["rr", cnames, group if agency else (c.get("cName") or ""), sub, _f(f.get("out")),
                              _f(f.get("in")), (f.get("tone") or "").strip(), mode(f.get("mode")),
                              (f.get("alpha") or "").strip(), (f.get("descr") or "").strip(), tg or ("Amateur" if ham else ""),
                              f.get("enc") or 0, "h" if ham else "l", lat, lon])
    for c in sorted(counties, key=lambda c: c["countyName"]):
        add([c["countyName"]], None, c.get("cats"), False)
    for a in sorted(d.get("agencies", []), key=lambda a: (a.get("ctid") or 0, a.get("agencyName") or "")):
        add([ct[a["ctid"]]] if a.get("ctid") in ct else ["*"], a.get("agencyName") or "", a.get("cats"), True)

    in_county = {}
    for c in counties:
        for s in c.get("trsList") or []:
            in_county.setdefault(s.get("sid"), set()).add(c["ctid"])
    S = []
    for s in d.get("systems", []):
        states = {x.get("stid") for x in s.get("sState") or [] if isinstance(x, dict)}
        multi = bool(states - {53})
        cts = {x.get("ctid") for x in s.get("sCounty") or [] if isinstance(x, dict)} & set(ct)
        cts |= in_county.get(s.get("sid"), set())
        sites = []
        for t in s.get("sites") or []:
            if multi and t.get("siteCtid") not in ct:
                continue
            if t.get("siteCtid") in ct:
                cts.add(t["siteCtid"])
            code = ("NAC %s" % t["nac"]) if t.get("nac") else ("RAN %s" % t["ran"]) if t.get("ran") else ""
            sites.append([t.get("rfss"), t.get("siteNumber"), (t.get("siteDescr") or "").strip(),
                          ct.get(t.get("siteCtid"), ""), code, (t.get("siteModulation") or "").strip(),
                          [[_f(q.get("freq")), 1 if q.get("use") else 0] for q in t.get("siteFreqs") or [] if _f(q.get("freq"))]])
        catname = {c.get("tgCid"): (c.get("tgCname") or "").strip() for c in s.get("tgcats") or []}
        keep = None
        if multi:
            keep = {c.get("tgCid") for c in s.get("tgcats") or []
                    if not c.get("lat") or (WA_BOX[0] <= c["lat"] <= WA_BOX[1] and WA_BOX[2] <= c.get("lon", 0) <= WA_BOX[3])}
        tg = [[t.get("tgDec"), (t.get("tgAlpha") or "").strip(), (t.get("tgDescr") or "").strip(), t.get("tgMode") or "",
               tags(t.get("tags")), t.get("enc") or 0, catname.get(t.get("tgCid"), "")]
              for t in s.get("talkgroups") or [] if keep is None or t.get("tgCid") in keep]
        if not cts or (multi and not sites and not tg):
            continue
        one = lambda v: " ".join(map(str, v)) if isinstance(v, list) else str(v)   # the fetcher lists sysid values
        ids = "; ".join(" ".join(x for x in ("Sysid " + one(i["sysid"]) if i.get("sysid") else "",
                                             "WACN " + one(i["wacn"]) if i.get("wacn") else "") if x)
                        for i in s.get("sysid") or [] if isinstance(i, dict))
        typ = " ".join(x for x in (_lk(L, "type", s.get("sType"), "sTypeDescr"),
                                   _lk(L, "flavor", s.get("sFlavor"), "sFlavorDescr")) if x and x != "Standard")
        S.append({"n": (s.get("sName") or "").strip(), "t": typ, "v": _lk(L, "voice", s.get("sVoice"), "sVoiceDescr"),
                  "city": (s.get("sCity") or "").strip(), "c": sorted(ct[x] for x in cts), "id": ids, "multi": multi,
                  "sites": sites, "tg": tg})
    S.sort(key=lambda s: s["n"].lower())
    return R, S, {"file": os.path.basename(files[-1]), "fetched": d.get("fetched")}


def build(staging):
    """All sources -> (radio.json text, summary dict for the page)."""
    nwr = _json(os.path.join(DATA, "noaa-nwr-wa.json"), {"stations": [], "counties": [], "current": ""})
    idx = place_index()
    rows = rows_noaa(nwr)
    rr, systems, rr_meta = rows_rr(staging)
    rows += rr
    reps, rep_file, located = rows_repeaters(staging, idx)
    rows += reps
    plans, plan_notes = rows_plans()
    rows += plans
    counties = sorted({c["county"] for c in nwr["counties"]} |
                      {c for r in rows for c in r[1] if c not in ("*", "?")})
    same = {c["county"]: c["same"] for c in nwr["counties"]}
    doc = {"counties": counties, "same": same, "home": HOME, "sources": SOURCES, "tx": TX, "rows": rows,
           "systems": systems,
           "credits": {"wx": "NOAA Weather Radio station and county listings, current %s" % nwr.get("current", ""),
                       "rr": ("RadioReference.com database, fetched %s for personal use" % rr_meta["fetched"]) if rr_meta else "",
                       "rep": ("RepeaterBook export %s" % rep_file) if rep_file else "",
                       "plans": plan_notes}}
    summary = {"rows": len(rows), "systems": len(systems), "repeaters": len(reps), "located": located,
               "rr": len(rr), "plans": len(plans)}
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False), summary


CSS = """<style>
.finder{display:flex;flex-direction:column;gap:12px;margin-bottom:28px}
.homes{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.home{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 16px;display:flex;flex-wrap:wrap;gap:4px 18px;align-items:baseline}
.home h3{margin:0;font-size:15px;flex-basis:100%} .home .same{color:var(--muted);font:12px var(--mono)} .home .same b{color:var(--accent);font-size:14px}
.home .wx b{font:600 18px var(--mono);color:var(--ink)} .home .wx span{color:var(--ink3);font-size:12px;margin-left:6px}
.rtools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.rtools input[type=search]{flex:1;min-width:220px;height:44px;padding:0 12px;background:var(--panel);border:1px solid var(--line);border-radius:10px;color:var(--ink);font:16px var(--sans)}
.rtools select{height:44px;padding:0 10px;background:var(--panel);border:1px solid var(--line);border-radius:10px;color:var(--ink);font:15px var(--sans);max-width:100%}
.chk{display:flex;gap:8px;align-items:center;color:var(--ink2);font-size:14px;white-space:nowrap} .chk input{width:20px;height:20px;accent-color:var(--accent)}
.seg{display:flex;flex-wrap:wrap;gap:6px} .seg button,.btn{height:40px;padding:0 14px;white-space:nowrap;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--ink2);font:14px var(--sans);cursor:pointer}
.seg button[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}
.srcs{display:flex;flex-wrap:wrap;gap:6px} .srcs label{display:flex;gap:6px;align-items:center;height:36px;padding:0 10px;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--ink2);font-size:13px;cursor:pointer;white-space:nowrap}
.srcs input{accent-color:var(--accent)}
.cinfo{color:var(--ink3);font-size:13px} .cinfo b{color:var(--accent);font-family:var(--mono)}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.scrollbox{max-height:min(60vh,620px);overflow:auto}
#fs.scrollbox{border:1px solid var(--line);border-radius:10px;padding:8px}
a.btn{display:inline-flex;align-items:center;text-decoration:none}
table.fx{border-collapse:collapse;width:100%;font-size:14px} .fx th,.fx td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);white-space:nowrap;vertical-align:top}
.fx th{font:500 11px var(--mono);letter-spacing:1px;color:var(--faint);position:sticky;top:0;background:var(--bg)}
.fx td.mono,.mono{font-family:var(--mono)} .fx td.wr{white-space:normal;min-width:16em} .fx td small{color:var(--dim)}
.fx tr.grp td{background:var(--panel);color:var(--accent);font:500 12px var(--mono);letter-spacing:.5px;padding-top:12px}
.enc{color:#E07A6A;font:11px var(--mono);white-space:nowrap} .tx{font:11px var(--mono);color:var(--ok);white-space:nowrap} .tx.l{color:var(--faint)}
details.sys{border:1px solid var(--line);border-radius:10px;padding:0 14px;margin-bottom:8px;background:var(--panel)}
details.sys summary{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline;padding:12px 0;cursor:pointer} details.sys summary b{color:var(--ink);font-size:15px}
details.sys summary span{color:var(--ink3);font-size:13px} .sysbody{display:flex;flex-direction:column;gap:10px;padding-bottom:14px}
tr.here td{color:var(--accent)}
.refs{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:18px;align-items:start}
.credits{color:var(--faint);font-size:12px}
.printhead{display:none}
@media print{
  body{background:#fff;color:#000} .top,.rtools,.srcs,.homes,.refs,.callout,.noprint,#refs-label{display:none!important}
  .printhead{display:block;font:14px sans-serif;margin-bottom:6px} .tablewrap,.scrollbox{border:0;overflow:visible;max-height:none}
  .fx th{background:#fff;color:#000;position:static} .fx td,.fx th{color:#000;border-color:#bbb;padding:2px 5px;font-size:9.5px;white-space:normal}
  table.fx{width:100%;table-layout:auto} .fx td.mono{white-space:nowrap}
  .fx tr.grp td{background:#eee;color:#000} .tx,.tx.l{color:#000} .fx td.wr{min-width:0} details.sys{border:0;background:#fff}
}
</style>"""


def finder_html(summary):
    return """
<section class="finder" id="finder">
<div class="homes" id="homes"></div>
<div class="rtools">
  <select id="fc" aria-label="County"></select>
  <input id="fq" type="search" placeholder="Agency, town, channel, call sign, frequency or talkgroup" autocomplete="off" aria-label="Search frequencies">
</div>
<div class="srcs" id="fsrc" role="group" aria-label="Sources"></div>
<div class="rtools">
  <div class="seg" id="ftab"><button type="button" data-t="f">Channels</button><button type="button" data-t="s">Trunked systems</button></div>
  <select id="ftx" aria-label="Who can transmit"></select>
  <select id="fsv" aria-label="Service"></select>
  <select id="fmo" aria-label="Mode"></select>
  <select id="fso" aria-label="Sort">
    <option value="g">Sort by group</option><option value="f">Sort by frequency</option>
    <option value="King">Nearest Seattle first</option><option value="Spokane">Nearest Spokane first</option>
  </select>
  <label class="chk"><input type="checkbox" id="fsw" checked> Statewide agencies</label>
</div>
<div class="rtools noprint">
  <p class="cinfo" id="fcount" style="flex:1;margin:0"></p>
  <button type="button" class="btn" id="fchirp">Save for CHIRP</button>
  <button type="button" class="btn" id="fprint">Print this list</button>
  <a class="btn" href="#refs-label">Reference documents &darr;</a>
</div>
<p class="printhead" id="fprinthead"></p>
<div id="ff" class="tablewrap scrollbox"><table class="fx"><thead><tr><th>Frequency</th><th>Transmit</th><th>Tone</th><th>Mode</th><th>Name</th><th>Description</th><th>Place</th><th>Use</th></tr></thead><tbody id="ffbody"></tbody></table></div>
<div id="fs" class="scrollbox" hidden></div>
<p class="credits" id="fcredits"></p>
</section>"""


REDIRECT = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Radio — Alexandria</title>
<meta http-equiv="refresh" content="0; url=/shelf/comms/"><script>location.replace("/shelf/comms/"+location.hash);</script>
</head><body><p><a href="/shelf/comms/">The radio finder is on the Comms &amp; Radio shelf.</a></p></body></html>
"""
