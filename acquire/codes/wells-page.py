#!/usr/bin/env python3
"""Well-log page for the second place in site.local.env (ALX_HOME_B_NAME, marker ALX_MAP_B_*), for the offline library.

Takes every water well within 8 miles of the property from Ecology's well-report database (already downloaded to
<workbench>/work/wells by probe.sh), adds the ground elevation at each well from the USGS 1-arc-second elevation
model (one 50 MB tile, downloaded once), and writes a sortable, filterable page plus a CSV into staging:

    staging/reference/wells/<name>-wells.html  and  .csv   (<name>: ALX_HOME_B_NAME in lower case, e.g. lake-cabin)

Then adds both to MANIFEST.sha256. Needs gdal-bin (ogr2ogr, gdallocationinfo) and curl.
    python3 wells-page.py
"""
import csv, datetime, io, hashlib, html, json, math, os, re, shutil, statistics, subprocess, sys


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env)."""
    d = os.path.dirname(os.path.abspath(__file__))
    while not os.path.isfile(os.path.join(d, "catalog", "sitecfg.py")):
        if os.path.dirname(d) == d:
            sys.exit("STOP: run this from the Alexandria repo (it reads catalog/sitecfg.py)")
        d = os.path.dirname(d)
    sys.path.insert(0, os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()

HOME = (float(_S.VALUES["ALX_MAP_B_LAT"]), float(_S.VALUES["ALX_MAP_B_LON"]))   # the property (lat, lon)
NAME = "%s wells" % _S.HOME_B[0]
RADIUS_MI = 8
STAGING = _S.STAGING
W = os.environ.get("ALX_WELLS", os.path.join(_S.WORKBENCH, "work/wells"))
GDB = os.path.join(W, "WR_GEO_WellReports.gdb")
LAYER = "WR_GEO_WellReports"
# USGS 1-arc-second elevation tiles (1 degree each); the 8-mile circle crosses 120 W, so it needs both
# USGS 1-arc-second tiles are named for their north-west corner: n48w120 covers 47-48 N, 119-120 W.
_dlat = RADIUS_MI / 69.0 + 0.01
_dlon = RADIUS_MI / (69.0 * math.cos(math.radians(HOME[0]))) + 0.01
TILES = sorted({"n%02dw%03d" % (math.floor(la) + 1, math.ceil(-lo))
                for la in (HOME[0] - _dlat, HOME[0] + _dlat) for lo in (HOME[1] - _dlon, HOME[1] + _dlon)})
DEM_URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/current/{0}/USGS_1_{0}.tif"
DEM = os.path.join(W, "elevation.vrt")
OUTDIR = os.path.join(STAGING, "reference", "wells")
BASE = _S.slug(_S.HOME_B[0]) + "-wells"          # lake-cabin-wells for Lake Cabin
FT = 3.28084


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", **kw)
    if r.returncode:
        sys.exit("STOP: %s failed:\n%s" % (cmd[0], (r.stderr or r.stdout)[-800:]))
    return r.stdout


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def bearing(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    d = (math.degrees(math.atan2(y, x)) + 360) % 360
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((d + 22.5) // 45) % 8]


def num(v):
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def elevations(points):
    """Ground elevation in feet at each (lat, lon), from the DEM, via gdallocationinfo."""
    inp = "".join("%f %f\n" % (lo, la) for la, lo in points)
    # gdallocationinfo returns an error code if any point is off the map, but still prints a line for every point
    r = subprocess.run(["gdallocationinfo", "-valonly", "-wgs84", DEM], input=inp, capture_output=True, text=True)
    out = r.stdout.split("\n")
    if len(out) < len(points):
        sys.exit("STOP: gdallocationinfo answered %d of %d points:\n%s" % (len(out), len(points), r.stderr[-600:]))
    vals = []
    for i in range(len(points)):
        v = out[i].strip() if i < len(out) else ""
        try:
            f = float(v)
            vals.append(round(f * FT) if f > -1000 else None)
        except ValueError:
            vals.append(None)
    return vals


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def update_manifest(rels):
    m = os.path.join(STAGING, "MANIFEST.sha256")
    if not os.path.exists(m):
        return
    lines = open(m, encoding="utf-8").read().splitlines()
    tails = {"  " + r: r for r in rels}
    out = [ln for ln in lines if ln[64:] not in tails]
    out += [sha256(os.path.join(STAGING, r)) + "  " + r for r in rels]
    with open(m + ".part", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(m + ".part", m)


def main():
    if not os.path.isfile(os.path.join(os.path.dirname(STAGING), ".alexandria-workbench")) and "ALX_STAGING" not in os.environ:
        sys.exit("STOP: the workbench drive is not mounted")
    for t in ("ogr2ogr", "gdallocationinfo", "gdalbuildvrt", "curl"):
        if not shutil.which(t):
            sys.exit("STOP: %s missing: sudo apt-get install -y gdal-bin curl" % t)
    if not os.path.isdir(GDB):
        sys.exit("STOP: %s is missing; run probe.sh first" % GDB)
    tifs = []
    for t in TILES:
        tif = os.path.join(W, "USGS_1_%s.tif" % t)
        if not os.path.exists(tif):
            print("== downloading USGS elevation tile %s (about 50 MB, once)" % t, flush=True)
            r = subprocess.run(["curl", "-sS", "-L", "--fail", "--progress-bar", "-o", tif + ".part", DEM_URL.format(t)])
            if r.returncode:
                sys.exit("STOP: the elevation tile did not download from %s" % DEM_URL.format(t))
            os.replace(tif + ".part", tif)
        tifs.append(tif)
    run(["gdalbuildvrt", "-overwrite", DEM] + tifs)        # one map over both tiles

    # wells in a box around the property, then cut to the radius
    dlat, dlon = RADIUS_MI / 69.0 + 0.01, RADIUS_MI / (69.0 * math.cos(math.radians(HOME[0]))) + 0.01
    # straight to stdout: no scratch file (GDAL will not overwrite an existing CSV)
    raw = run(["ogr2ogr", "-f", "CSV", "-lco", "GEOMETRY=AS_XY", "-t_srs", "EPSG:4326", "/vsistdout/", GDB, LAYER,
         "-spat_srs", "EPSG:4326",
         "-spat", str(HOME[1] - dlon), str(HOME[0] - dlat), str(HOME[1] + dlon), str(HOME[0] + dlat)])
    rows, skipped = [], 0
    for r in csv.DictReader(io.StringIO(raw)):
        # the point itself (every report has one, at its quarter-quarter section); the lat/lon columns are often blank
        la, lo = num(r.get("Y")) or num(r.get("NAD83LATITUDE_QT")), r.get("X") or r.get("NAD83LONGITUDE_QT")
        try:
            lo = float(lo)
        except (TypeError, ValueError):
            lo = None
        if la is None or lo is None:
            skipped += 1
            continue
        if (r.get("WELL_TYPE_CD") or "").strip().upper() not in ("W", ""):
            continue                                   # resource-protection and decommissioning reports
        d = miles(HOME, (la, lo))
        if d <= RADIUS_MI:
            rows.append((r, la, lo, d))
    if not rows:
        sys.exit("STOP: no wells found within %d miles" % RADIUS_MI)

    pts = [HOME] + [(la, lo) for _, la, lo, _ in rows]
    ev = elevations(pts)
    home_ft = ev[0]
    if home_ft is None:
        sys.exit("STOP: the elevation tile has no value at the property; is it the right tile?")
    data = []
    for (r, la, lo, d), g in zip(rows, ev[1:]):
        depth, stat, gpm = num(r.get("WELL_DEPTH_QT")), num(r.get("WELLLOG_STATIC_LVL_QT")), num(r.get("WELLLOG_GPM_QT"))
        trs = "T%sN R%sE S%s %s%s" % (r.get("TOWNSHIP_NR", ""), r.get("RANGE_NR", ""), r.get("SECTION_NR", ""),
                                     r.get("QTR_QTR_SECTION_CD", "") or "", r.get("QTR_SECTION_CD", "") or "")
        data.append({
            "id": r.get("WELL_LOG_ID", ""), "tag": r.get("WELL_TAG_NR", ""),
            "mi": round(d, 2), "dir": bearing(HOME, (la, lo)), "lat": round(la, 5), "lon": round(lo, 5),
            "ground": g, "delta": (g - home_ft) if g is not None else None,
            "depth": round(depth) if depth else None,
            "bottom": round(g - depth) if g is not None and depth else None,
            "static": round(stat) if stat else None,
            "water": round(g - stat) if g is not None and stat else None,
            "gpm": gpm, "dia": num(r.get("WELL_DIAMETER_QT")),
            "date": (r.get("WELL_COMP_DT") or "")[:10].replace("/", "-"),
            "addr": re.sub(r"\s+", " ", (r.get("WELL_ADDRESS_DS") or "").strip()).title(),
            "trs": trs.strip(), "parcel": r.get("TAX_PARCEL_NR", ""),
        })
    data.sort(key=lambda x: x["mi"])

    os.makedirs(OUTDIR, exist_ok=True)
    keys = ["mi", "dir", "ground", "delta", "depth", "bottom", "static", "water", "gpm", "dia", "date", "addr", "trs",
            "parcel", "id", "tag", "lat", "lon"]
    with open(os.path.join(OUTDIR, BASE + ".csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["miles", "direction", "ground_ft", "vs_property_ft", "depth_ft", "bottom_elev_ft",
                    "static_level_ft_below", "water_elev_ft", "yield_gpm", "diameter_in", "completed", "address",
                    "township_range_section", "tax_parcel", "well_log_id", "well_tag", "lat", "lon"])
        for x in data:
            w.writerow([x[k] if x[k] is not None else "" for k in keys])

    # summary for the terminal and the page: wells within 3 miles and 200 ft of the property's elevation
    near = [x for x in data if x["mi"] <= 3 and x["delta"] is not None and abs(x["delta"]) <= 200 and x["depth"]]
    dep = sorted(x["depth"] for x in near)
    summ = {"home_ft": home_ft, "n": len(data), "near": len(near),
            "median": round(statistics.median(dep)) if dep else None, "min": dep[0] if dep else None,
            "max": dep[-1] if dep else None, "with_level": sum(1 for x in near if x["static"])}
    page = PAGE.replace("@@DATA@@", json.dumps(data, separators=(",", ":"))) \
               .replace("@@SUMM@@", json.dumps(summ)) \
               .replace("@@HOME@@", json.dumps({"lat": HOME[0], "lon": HOME[1], "ft": home_ft})) \
               .replace("@@DATE@@", datetime.date.today().isoformat()) \
               .replace("@@NAME@@", html.escape(NAME)).replace("@@RADIUS@@", str(RADIUS_MI))
    with open(os.path.join(OUTDIR, BASE + ".html"), "w", encoding="utf-8") as f:
        f.write(page)
    update_manifest(["reference/wells/" + BASE + ".html", "reference/wells/" + BASE + ".csv"])

    print("== property: %.5f, %.5f, ground about %s ft" % (HOME[0], HOME[1], "{:,}".format(home_ft)))
    print("== %d water wells within %d miles (%d had no location)" % (len(data), RADIUS_MI, skipped))
    print("== within 3 miles and 200 ft of your elevation: %d wells, depth %s ft (median %s), %d with a water level"
          % (summ["near"], ("%s-%s" % (summ["min"], summ["max"])) if dep else "-", summ["median"], summ["with_level"]))
    for x in sorted(near, key=lambda x: x["mi"])[:12]:
        print("   %4.1f mi %-2s  ground %5s ft (%+4d)  depth %4s ft  water %s  %s  %s" % (
            x["mi"], x["dir"], "{:,}".format(x["ground"]), x["delta"], x["depth"],
            ("%d ft down" % x["static"]) if x["static"] else "-", x["date"][:4], x["addr"][:40]))
    print("== wrote %s/%s.html and .csv, and added them to MANIFEST.sha256" % (OUTDIR, BASE))


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@NAME@@</title>
<link rel="stylesheet" href="/files/reference/maplibre-gl.css">
<style>
:root{--bg:#14161a;--card:#1d2026;--line:#2c3038;--fg:#e8e6e1;--dim:#9a9890;--acc:#d9a441;--good:#7fb069}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1200px;margin:0 auto;padding:18px 16px 40px}h1{font-size:22px;margin:0 0 4px}.sub{color:var(--dim);margin:0 0 16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:0 0 14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}.card b{display:block;font-size:22px;color:var(--acc)}
.card span{color:var(--dim);font-size:13px}
.tools{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:0 0 10px}
.tools label{color:var(--dim);font-size:14px}select{background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 6px;font:inherit}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}.seg button{background:var(--bg);color:var(--dim);border:0;padding:6px 14px;font:inherit;cursor:pointer}
.seg button.on{background:var(--acc);color:#1a1405;font-weight:600}
.scrollbox{max-height:min(65vh,700px);overflow:auto;border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{position:sticky;top:0;background:#23272e;color:var(--dim);font-weight:600;cursor:pointer;user-select:none}th.l,td.l{text-align:left}
td.addr{white-space:normal;min-width:180px;text-align:left}tr.same td{background:rgba(127,176,105,.08)}.pos{color:#e58f6f}.neg{color:#6fb3e5}.dim{color:var(--dim)}
#mapwrap{position:relative;height:min(70vh,720px);border:1px solid var(--line);border-radius:10px;overflow:hidden;background:#1b1d1c}
#map{position:absolute;inset:0}#mapmsg{position:absolute;left:10px;top:10px;z-index:2;background:rgba(20,22,26,.88);padding:6px 10px;border-radius:6px;font-size:13px;color:var(--dim)}
#mapmsg:empty{display:none}
.legend{position:absolute;right:10px;top:10px;z-index:2;background:rgba(20,22,26,.9);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:12px;line-height:1.7}
.legend i{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px;vertical-align:-1px}
.legend .ring{background:transparent;border:2px solid #fff;width:11px;height:11px}
.basebar{position:absolute;left:10px;bottom:34px;z-index:2;background:rgba(20,22,26,.9);border:1px solid var(--line);border-radius:8px;padding:4px 8px;font-size:13px}
.maplibregl-popup-content{background:#1d2026;color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font:13px/1.4 system-ui,sans-serif;max-height:260px;overflow:auto}
.maplibregl-popup-tip{border-top-color:#1d2026!important;border-bottom-color:#1d2026!important}.maplibregl-popup-close-button{color:var(--dim)}
.pw{border-top:1px solid var(--line);padding:5px 0}.pw:first-child{border:0;padding-top:0}.pw b{color:var(--acc)}
.maplibregl-ctrl-scale{background:rgba(20,22,26,.8);color:var(--fg);border-color:var(--fg)}
.notes{color:var(--dim);font-size:13px;margin-top:14px}.notes li{margin:4px 0}
@media print{body{background:#fff;color:#000}.tools,#mapview{display:none}.scrollbox{max-height:none;overflow:visible;border:0}#tableview{display:block!important}th{position:static;background:#eee;color:#000}}
</style></head><body><main>
<h1>@@NAME@@</h1>
<p class="sub">Water wells within @@RADIUS@@ miles of the property, from Ecology's well reports, with ground elevation from the USGS elevation model. Built @@DATE@@.</p>
<div class="cards" id="cards"></div>
<div class="tools">
 <span class="seg"><button id="vt" class="on">Table</button><button id="vm">Map</button></span>
 <label>Within <select id="rad"><option>1</option><option>2</option><option selected>3</option><option>5</option><option>8</option></select> miles</label>
 <label>Elevation <select id="band"><option value="100">within 100 ft of ours</option><option value="200" selected>within 200 ft of ours</option><option value="400">within 400 ft of ours</option><option value="99999">any</option></select></label>
 <label><input type="checkbox" id="lvl"> only wells with a water level</label>
 <span class="dim" id="count"></span>
</div>
<div id="tableview"><div class="scrollbox"><table><thead><tr>
<th data-k="mi">Miles</th><th data-k="dir" class="l">Dir</th><th data-k="ground">Ground ft</th><th data-k="delta">vs ours</th>
<th data-k="depth">Depth ft</th><th data-k="bottom">Bottom elev</th><th data-k="static">Water level<br>ft down</th><th data-k="water">Water elev</th>
<th data-k="gpm">Yield gpm</th><th data-k="date" class="l">Completed</th><th data-k="addr" class="l">Location</th><th data-k="id" class="l">Well log ID</th>
</tr></thead><tbody id="tb"></tbody></table></div></div>
<div id="mapview" hidden><div id="mapwrap"><div id="map"></div><div id="mapmsg"></div>
 <div class="legend"><div><i style="background:#ffd23f;border:2px solid #000"></i>Our property</div>
  <div><i style="background:#7fd1ae"></i>Under 200 ft deep</div><div><i style="background:#5aa9e6"></i>200&ndash;400 ft</div>
  <div><i style="background:#a77ce8"></i>400&ndash;600 ft</div><div><i style="background:#e5687a"></i>Over 600 ft</div>
  <div><i style="background:#8a8a8a"></i>Depth not recorded</div><div><i class="ring"></i>Water level recorded</div></div>
 <div class="basebar"><label><input type="radio" name="base" value="aerial" checked> Aerial</label> &nbsp;<label><input type="radio" name="base" value="streets"> Streets</label></div>
</div><p class="dim" style="font-size:13px;margin:6px 2px 0">Tap a dot for its wells (one dot can be several wells: Ecology places each at the center of its quarter-quarter section). <a id="biglink" href="/map/">Open this spot in the library map</a></p></div>
<ul class="notes">
<li>Ecology places each well at the center of its quarter-quarter section (about a quarter mile across), not at the wellhead, so "Ground ft" is the elevation there. In steep country, the real wellhead can be a hundred feet or more higher or lower. Treat the elevation match as a guide.</li>
<li>"Bottom elev" = ground minus depth: roughly the elevation the driller had to reach. "Water elev" = ground minus the static water level, when the driller recorded one.</li>
<li>Highlighted rows are within 200 ft of our elevation. The original scanned report for any well (with the rock and soil layers the driller logged) is in Ecology's online Well Report Viewer; search by Well log ID.</li>
<li>Property: @@HOMETXT@@. The same rows are in @@BASE@@.csv beside this page.</li>
</ul>
</main>
<script src="/files/reference/maplibre-gl.js"></script>
<script src="/files/reference/pmtiles.js"></script>
<script>
const D=@@DATA@@, S=@@SUMM@@, H=@@HOME@@;
const $=id=>document.getElementById(id), f=n=>n==null?'':n.toLocaleString();
const escH=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
$('cards').innerHTML=[[f(H.ft)+' ft','ground elevation at the property'],[S.near,'wells within 3 mi and 200 ft of our elevation, with a depth'],
 [S.median?f(S.median)+' ft':'-','median depth of those wells'],[S.min?f(S.min)+'–'+f(S.max)+' ft':'-','depth range of those wells'],
 [S.with_level,'of those recorded a water level']].map(c=>'<div class="card"><b>'+c[0]+'</b><span>'+c[1]+'</span></div>').join('');
$('biglink').href='/map/#14/'+H.lat+'/'+H.lon;
let sk='mi', asc=true, rows=[];
function filtered(){
 const r=+$('rad').value, b=+$('band').value, lv=$('lvl').checked;
 return D.filter(x=>x.mi<=r && (b>9999 || (x.delta!=null && Math.abs(x.delta)<=b)) && (!lv || x.static));
}
function draw(){
 rows=filtered();
 rows.sort((a,c)=>{let p=a[sk],q=c[sk];if(p==null)return 1;if(q==null)return -1;return (p<q?-1:p>q?1:0)*(asc?1:-1)});
 $('count').textContent=rows.length+' wells';
 $('tb').innerHTML=rows.map(x=>'<tr class="'+(x.delta!=null&&Math.abs(x.delta)<=200?'same':'')+'"><td>'+x.mi.toFixed(1)+'</td><td class="l">'+x.dir+'</td><td>'+f(x.ground)+
  '</td><td class="'+(x.delta>0?'pos':'neg')+'">'+(x.delta==null?'':(x.delta>0?'+':'')+f(x.delta))+'</td><td>'+f(x.depth)+'</td><td>'+f(x.bottom)+'</td><td>'+f(x.static)+
  '</td><td>'+f(x.water)+'</td><td>'+(x.gpm==null?'':x.gpm)+'</td><td class="l">'+x.date+'</td><td class="addr">'+(x.addr?escH(x.addr):'<span class="dim">'+x.trs+'</span>')+
  '</td><td class="l">'+x.id+'</td></tr>').join('');
 mapData();
}
document.querySelectorAll('th').forEach(th=>th.onclick=()=>{const k=th.dataset.k;asc=(k===sk)?!asc:true;sk=k;draw()});
['rad','band','lvl'].forEach(i=>$(i).onchange=draw);

// ------------------------------------------------------------------ map view
let map=null, mapReady=false, view='table';
try{ view=localStorage.getItem('alx-wells-view')||'table'; }catch(e){}
function show(v){
 view=v; $('vt').classList.toggle('on',v==='table'); $('vm').classList.toggle('on',v==='map');
 $('tableview').hidden=v!=='table'; $('mapview').hidden=v!=='map';
 try{ localStorage.setItem('alx-wells-view',v); }catch(e){}
 if(v==='map'){ if(!map) initMap(); else map.resize(); }
}
$('vt').onclick=()=>show('table'); $('vm').onclick=()=>show('map');
function ring(mi){                                    // the chosen radius as a polygon around the property
 const pts=[], R=3958.8, la=H.lat*Math.PI/180, lo=H.lon*Math.PI/180, d=mi/R;
 for(let i=0;i<=96;i++){ const b=i/96*2*Math.PI;
  const la2=Math.asin(Math.sin(la)*Math.cos(d)+Math.cos(la)*Math.sin(d)*Math.cos(b));
  const lo2=lo+Math.atan2(Math.sin(b)*Math.sin(d)*Math.cos(la),Math.cos(d)-Math.sin(la)*Math.sin(la2));
  pts.push([lo2*180/Math.PI, la2*180/Math.PI]); }
 return {type:'Feature',geometry:{type:'LineString',coordinates:pts},properties:{}};
}
function mapData(){
 if(!mapReady) return;
 map.getSource('wells').setData({type:'FeatureCollection',features:rows.map((x,i)=>({type:'Feature',
  geometry:{type:'Point',coordinates:[x.lon,x.lat]},properties:{i:i,depth:x.depth==null?-1:x.depth,lvl:x.static?1:0}}))});
 map.getSource('ring').setData(ring(+$('rad').value));
 map.fitBounds(bounds(+$('rad').value),{padding:30,duration:0});
}
function bounds(mi){ const dl=mi/69, dg=mi/(69*Math.cos(H.lat*Math.PI/180)); return [[H.lon-dg,H.lat-dl],[H.lon+dg,H.lat+dl]]; }
function initMap(){
 const say=t=>{$('mapmsg').textContent=t};
 if(!window.maplibregl||!window.pmtiles){ say('The map library did not load (it comes from the library at /files/reference/).'); return; }
 const protocol=new pmtiles.Protocol(); maplibregl.addProtocol('pmtiles',protocol.tile);
 try{
  map=new maplibregl.Map({container:'map',attributionControl:false,dragRotate:false,pitchWithRotate:false,maxZoom:19,
   style:{version:8,sources:{},glyphs:location.origin+'/files/maps/fonts/{fontstack}/{range}.pbf',
    sprite:location.origin+'/files/maps/styles/osm-bright/sprite',layers:[{id:'bg',type:'background',paint:{'background-color':'#1b1d1c'}}]},
   bounds:bounds(+$('rad').value),fitBoundsOptions:{padding:30}});
 }catch(e){ say('This browser cannot draw the map (WebGL is off or unsupported).'); map=null; return; }
 map.touchZoomRotate.disableRotation();
 map.on('styleimagemissing',e=>{ if(!map.hasImage(e.id)) map.addImage(e.id,{width:1,height:1,data:new Uint8Array(4)}); });
 map.addControl(new maplibregl.NavigationControl({showCompass:false}),'bottom-right');
 map.addControl(new maplibregl.ScaleControl({unit:'imperial',maxWidth:120}),'bottom-left');
 const AER=[{id:'wa',file:'/files/maps/naip/wa-z16.pmtiles'}];
 const streetIds=[]; let missing=[];
 function addRaster(L){ const url=location.origin+L.file, p=new pmtiles.PMTiles(url); protocol.add(p);
  return p.getHeader().then(h=>tileSize(p,h)).then(ts=>{ map.addSource(L.id,{type:'raster',url:'pmtiles://'+url,tileSize:ts});
   map.addLayer({id:L.id,type:'raster',source:L.id,paint:{'raster-fade-duration':0}}); }).catch(()=>missing.push(L.file.split('/').pop())); }
 function tileSize(p,h){                               // read one real tile rather than assume 256 or 512 (as the library map does)
  const z=h.minZoom, n=Math.pow(2,z), la=h.centerLat*Math.PI/180;
  const x=Math.floor((h.centerLon+180)/360*n), y=Math.floor((1-Math.log(Math.tan(la)+1/Math.cos(la))/Math.PI)/2*n);
  return p.getZxy(z,x,y).then(t=>{ if(!t||!window.createImageBitmap) return 256;
   return createImageBitmap(new Blob([t.data])).then(b=>b.width||256); }).catch(()=>256); }
 function addStreets(){ const url=location.origin+'/files/maps/layers/streets.pmtiles', p=new pmtiles.PMTiles(url); protocol.add(p);
  return p.getHeader().then(()=>fetch('/files/maps/styles/streets.json')).then(r=>{ if(!r.ok) throw 0; return r.json(); }).then(st=>{
   map.addSource('streets',{type:'vector',url:'pmtiles://'+url});
   st.layers.forEach(L=>{ L=Object.assign({},L,{id:'st-'+L.id}); L.layout=Object.assign({},L.layout||{},{visibility:'none'}); map.addLayer(L); streetIds.push(L.id); });
  }).catch(()=>{ document.querySelector('input[name=base][value=streets]').disabled=true; }); }
 function base(){ const st=document.querySelector('input[name=base]:checked').value==='streets';
  AER.forEach(L=>map.getLayer(L.id)&&map.setLayoutProperty(L.id,'visibility',st?'none':'visible'));
  streetIds.forEach(id=>map.setLayoutProperty(id,'visibility',st?'visible':'none'));
  try{ localStorage.setItem('alx-wells-base',st?'streets':'aerial'); }catch(e){} }
 try{ if(localStorage.getItem('alx-wells-base')==='streets') document.querySelector('input[name=base][value=streets]').checked=true; }catch(e){}
 document.querySelectorAll('input[name=base]').forEach(r=>r.onchange=base);
 map.on('load',()=>{
  AER.reduce((c,L)=>c.then(()=>addRaster(L)),Promise.resolve()).then(addStreets).then(()=>{
   map.addSource('ring',{type:'geojson',data:ring(+$('rad').value)});
   map.addLayer({id:'ring',type:'line',source:'ring',paint:{'line-color':'#ffd23f','line-width':1.5,'line-dasharray':[3,2]}});
   map.addSource('wells',{type:'geojson',data:{type:'FeatureCollection',features:[]}});
   map.addLayer({id:'wells',type:'circle',source:'wells',paint:{
    'circle-radius':['interpolate',['linear'],['zoom'],9,4,13,7,16,10],
    'circle-color':['case',['<',['get','depth'],0],'#8a8a8a',['<',['get','depth'],200],'#7fd1ae',['<',['get','depth'],400],'#5aa9e6',['<',['get','depth'],600],'#a77ce8','#e5687a'],
    'circle-stroke-color':['case',['==',['get','lvl'],1],'#ffffff','#111111'],
    'circle-stroke-width':['case',['==',['get','lvl'],1],2.2,0.8],'circle-opacity':0.92}});
   map.addSource('home',{type:'geojson',data:{type:'Feature',geometry:{type:'Point',coordinates:[H.lon,H.lat]},properties:{}}});
   map.addLayer({id:'home',type:'circle',source:'home',paint:{'circle-radius':8,'circle-color':'#ffd23f','circle-stroke-color':'#000','circle-stroke-width':2.5}});
   mapReady=true; base(); mapData();
   if(missing.length) say('Not on the library drive: '+missing.join(', '));
  });
 });
 map.on('mouseenter','wells',()=>map.getCanvas().style.cursor='pointer');
 map.on('mouseleave','wells',()=>map.getCanvas().style.cursor='');
 map.on('click','wells',e=>{
  const p=e.point, hits=map.queryRenderedFeatures([[p.x-6,p.y-6],[p.x+6,p.y+6]],{layers:['wells']});
  const seen=new Set(), ws=[];
  hits.forEach(h=>{ const x=rows[h.properties.i]; if(x&&!seen.has(x.id)){ seen.add(x.id); ws.push(x); } });
  ws.sort((a,b)=>(a.date<b.date)?1:-1);
  const html=ws.slice(0,12).map(x=>'<div class="pw"><b>'+(x.depth?f(x.depth)+' ft deep':'depth not recorded')+'</b>'+
   (x.static?', water '+f(x.static)+' ft down':'')+(x.gpm?', '+x.gpm+' gpm':'')+'<br>'+
   'ground '+f(x.ground)+' ft ('+(x.delta>0?'+':'')+f(x.delta)+' vs ours), '+x.mi.toFixed(1)+' mi '+x.dir+'<br>'+
   (x.date?x.date+' &middot; ':'')+(x.addr?escH(x.addr)+' &middot; ':'')+'ID '+x.id+'</div>').join('')+
   (ws.length>12?'<div class="pw dim">and '+(ws.length-12)+' more here</div>':'');
  new maplibregl.Popup({maxWidth:'320px'}).setLngLat(e.lngLat).setHTML((ws.length>1?'<div class="dim">'+ws.length+' wells at this spot</div>':'')+html).addTo(map);
 });
}
draw(); show(view);
</script></body></html>
"""
PAGE = PAGE.replace("@@HOMETXT@@", "%.6f, %.6f" % HOME).replace("@@BASE@@", BASE)

if __name__ == "__main__":
    main()
