import glob, html, json, os
from shell import page
import os as _os, sys as _sys


def _site_settings():
    """catalog/sitecfg.py from this repo (site.local.env)."""
    d = _os.path.dirname(_os.path.abspath(__file__))
    while not _os.path.isfile(_os.path.join(d, "catalog", "sitecfg.py")):
        if _os.path.dirname(d) == d:
            _sys.exit("STOP: the calculator generator reads catalog/sitecfg.py: run it from the Alexandria repo")
        d = _os.path.dirname(d)
    _sys.path.insert(0, _os.path.join(d, "catalog"))
    import sitecfg
    return sitecfg


_S = _site_settings()

HERE = os.path.dirname(os.path.abspath(__file__))
NAVLIB = open(os.path.join(HERE, "navlib.js")).read()

# --- data from calc-data.sh (empty until fetched) ---
TIDES = {}
for hp in sorted(glob.glob(os.path.join(HERE, "data", "tides", "*-harcon.json"))):
    sid = os.path.basename(hp).split("-")[0]
    try:
        hc = json.load(open(hp)).get("HarmonicConstituents") or []
        st = json.load(open(os.path.join(HERE, "data", "tides", sid + "-station.json")))["stations"][0]
        dat = {d["name"]: d["value"] for d in json.load(open(os.path.join(HERE, "data", "tides", sid + "-datums.json")))["datums"]}
    except Exception:
        continue
    if not hc or "MSL" not in dat or "MLLW" not in dat:
        continue
    TIDES[sid] = {"name": st["name"], "lat": st["lat"], "lon": st["lng"], "z0": round(dat["MSL"] - dat["MLLW"], 3),
                  "mhhw": round(dat.get("MHHW", 0) - dat["MLLW"], 2),
                  "cons": [{"name": c["name"], "amplitude": c["amplitude"], "phase_GMT": c["phase_GMT"]} for c in hc if c.get("amplitude")]}
WMM = None
cofs = glob.glob(os.path.join(HERE, "data", "*.COF")) + glob.glob(os.path.join(HERE, "data", "*.cof"))
if cofs:
    WMM = open(cofs[0]).read()

# the place chips: the two places in site.local.env
_POS_A = "%s, %s" % (_S.VALUES["ALX_HOME_A_LAT"], _S.VALUES["ALX_HOME_A_LON"])
_POS_B = "%s, %s" % (_S.VALUES["ALX_HOME_B_LAT"], _S.VALUES["ALX_HOME_B_LON"])
PLACES = ('<div class="chips" id="%s">' +
          "".join('<button type="button" data-v="%s">%s</button>' % (v, html.escape(n)) for v, n in
                  ((_POS_B, _S.HOME_B[0]), (_POS_A, _S.HOME_A[0]))).replace("%", "%%") +
          '</div>')

sections = {
"coord": '''
<h2>Coordinates</h2>
<p class="sub">Type a position in any common form: decimal degrees (46.8528, -121.7604), degrees and minutes (46 51.168 N 121 45.624 W), degrees-minutes-seconds, UTM (10T 594499 5189552) or MGRS (10T ES 94499 89552). Map datum WGS84, the same as GPS, OsmAnd and the library map.</p>
''' + (PLACES % "c-pre") + '''
<div class="grid"><label for="c-in">Position<input id="c-in" type="text" autocomplete="off" spellcheck="false" value="@@POS_B@@" style="font-family:var(--f-num)"></label></div>
<div class="out" id="c-out"></div>
<h2>Distance and bearing</h2>
<p class="sub">From the position above to a second one. Magnetic bearings use the compass tab's model for today.</p>
''' + (PLACES % "c2-pre") + '''
<div class="grid"><label for="c-in2">Second position<input id="c-in2" type="text" autocomplete="off" spellcheck="false" value="@@POS_A@@" style="font-family:var(--f-num)"></label></div>
<div class="out" id="c2-out"></div>
<h2>Go a distance on a bearing</h2>
<div class="grid">
 <label for="c-brg">Bearing (degrees true)<input id="c-brg" type="number" inputmode="decimal" min="0" max="360" step="1" value="90"></label>
 <label for="c-dist">Distance (miles)<input id="c-dist" type="number" inputmode="decimal" min="0" step="0.1" value="1"></label>
</div>
<div class="out" id="c3-out"></div>
''',
"sun": '''
<h2>Sun and moon</h2>
''' + (PLACES % "s-pre") + '''
<div class="grid">
 <label for="s-in">Position<input id="s-in" type="text" autocomplete="off" spellcheck="false" value="@@POS_B@@" style="font-family:var(--f-num)"></label>
 <label for="s-date">Date<input id="s-date" type="date"></label>
</div>
<div class="out" id="s-out"></div>
<div class="tbl"><table><thead><tr><th>Day</th><th>Sunrise</th><th>Sunset</th><th>Daylight</th><th>Moon</th><th>Lit</th></tr></thead><tbody id="s-tbl"></tbody></table></div>
<p class="note">Times are Pacific (daylight time in summer). Sunrise and sunset to within a minute or two over a flat horizon; hills and ridges delay sunrise and bring sunset early.</p>
''',
"compass": '''
<h2>Compass declination</h2>
<p class="sub">How far magnetic north is from true north, from the World Magnetic Model 2025 (good to 2030). In Washington the compass points east of true north.</p>
''' + (PLACES % "m-pre") + '''
<div class="grid">
 <label for="m-in">Position<input id="m-in" type="text" autocomplete="off" spellcheck="false" value="@@POS_B@@" style="font-family:var(--f-num)"></label>
 <label for="m-date">Date<input id="m-date" type="date"></label>
 <label for="m-alt">Elevation (feet)<input id="m-alt" type="number" inputmode="numeric" step="100" value="1000"></label>
</div>
<div class="out" id="m-out"></div>
<h2>True and magnetic bearings</h2>
<div class="grid">
 <label for="m-brg">Bearing (degrees)<input id="m-brg" type="number" inputmode="decimal" min="0" max="360" step="1" value="45"></label>
 <label for="m-dir">It is<select id="m-dir"><option value="t2m">true (from a map), want magnetic</option><option value="m2t">magnetic (from a compass), want true</option></select></label>
</div>
<div class="out" id="m2-out"></div>
''',
"tide": '''
<h2>Tides</h2>
<p class="sub">Predicted from NOAA's harmonic constants for each station, worked out here without a connection. Heights in feet above mean lower low water, the zero of the charts and tide tables.</p>
<div class="grid">
 <label for="t-st">Station<select id="t-st"></select></label>
 <label for="t-date">From<input id="t-date" type="date"></label>
 <label for="t-days">Days<select id="t-days"><option>1</option><option selected>3</option><option>7</option><option>14</option></select></label>
</div>
<div class="out" id="t-out"></div>
<canvas id="t-cv" height="220" aria-label="Tide curve"></canvas>
<div class="tbl"><table><thead><tr><th>Day</th><th>Time</th><th></th><th>Height</th></tr></thead><tbody id="t-tbl"></tbody></table></div>
<p class="note">Wind, river flow and air pressure move the real water by a foot or more. Not for navigation: the official tables are the authority. Shellfish areas also need WDFW's season and the Department of Health's biotoxin closures.</p>
''',
"slope": '''
<h2>Slope and grade</h2>
<div class="grid">
 <label for="g-rise">Rise (feet)<input id="g-rise" type="number" inputmode="decimal" step="any" value="10"></label>
 <label for="g-run">Over a level distance of (feet)<input id="g-run" type="number" inputmode="decimal" min="0" step="any" value="100"></label>
</div>
<div class="out" id="g-out"></div>
<h2>Map scale</h2>
<div class="grid">
 <label for="ms-scale">Map scale 1 :<select id="ms-scale"><option value="24000" selected>24,000 (USGS 7.5-minute topo)</option><option value="25000">25,000</option><option value="50000">50,000</option><option value="62500">62,500 (15-minute)</option><option value="100000">100,000</option><option value="250000">250,000</option></select></label>
 <label for="ms-in">Distance on the map (inches)<input id="ms-in" type="number" inputmode="decimal" min="0" step="0.1" value="2"></label>
</div>
<div class="out" id="ms-out"></div>
<h2>Pace count</h2>
<div class="grid">
 <label for="pc-n">Your paces (one per left foot) in 100 metres<input id="pc-n" type="number" inputmode="numeric" min="30" step="1" value="64"></label>
 <label for="pc-d">Distance to walk<input id="pc-d" type="number" inputmode="decimal" min="0" step="0.1" value="1"></label>
 <label for="pc-u">Unit<select id="pc-u"><option value="mi" selected>miles</option><option value="km">kilometres</option><option value="m">metres</option></select></label>
</div>
<div class="out" id="pc-out"></div>
<p class="note">Count your paces over a measured 100 m on the kind of ground you'll walk: uphill, brush and snow shorten the pace.</p>
''',
}

script = NAVLIB + r'''
const TIDES=__TIDES__, WMMTXT=__WMM__, MODEL=WMMTXT?NAV.wmmLoad(WMMTXT):null, TZ="America/Los_Angeles";
const tfmt=d=>d?d.toLocaleTimeString("en-US",{timeZone:TZ,hour:"numeric",minute:"2-digit"}):"—";
const dfmt=d=>d.toLocaleDateString("en-US",{timeZone:TZ,weekday:"short",month:"short",day:"numeric"});
const today=new Date(),isoDay=d=>new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);
["s-date","m-date","t-date"].forEach(id=>$("#"+id).value=isoDay(today));
function placeChips(sel,target,cb){document.querySelectorAll(sel+" button").forEach(b=>b.onclick=()=>{$("#"+target).value=b.dataset.v;cb();});}
function decYear(d){const y=d.getUTCFullYear(),s=Date.UTC(y,0,1),e=Date.UTC(y+1,0,1);return y+(d.getTime()-s)/(e-s);}
function declination(lat,lon,ft,date){if(!MODEL)return null;return NAV.wmm(MODEL,lat,lon,(ft||0)*0.0003048,decYear(date)).dec;}
function decTxt(d){return d==null?"—":f(Math.abs(d),1)+"° "+(d>=0?"east":"west");}

/* ---------- coordinates ---------- */
function drawC(){const p=NAV.parse($("#c-in").value);if(!p){$("#c-out").innerHTML='<p class="warn">Not a position I can read.</p>';return;}
  const u=NAV.toUTM(p.lat,p.lon),m=NAV.toMGRS(p.lat,p.lon);
  $("#c-out").innerHTML=big(f(p.lat,6)+", "+f(p.lon,6),"decimal degrees")+rows([["Degrees and minutes",NAV.dms(p.lat,"N","S")+"  "+NAV.dms(p.lon,"E","W")],
   ["Degrees, minutes, seconds",NAV.dms(p.lat,"N","S",1)+"  "+NAV.dms(p.lon,"E","W",1)],["UTM",u.zone+u.band+" "+f(u.e,0).replace(/,/g,"")+" E  "+f(u.n,0).replace(/,/g,"")+" N"],
   ["MGRS",m.text],["Read as",p.kind]]);drawC2();drawC3();}
function drawC2(){const a=NAV.parse($("#c-in").value),b=NAV.parse($("#c-in2").value);if(!a||!b){$("#c2-out").innerHTML="";return;}
  const r=NAV.inverse(a.lat,a.lon,b.lat,b.lon),dec=declination(a.lat,a.lon,0,today);
  $("#c2-out").innerHTML=big(f(r.m/1609.344,2),"miles")+rows([["Kilometres",f(r.m/1000,2)],["Bearing (true)",f(r.brg,1)+"°"],["Bearing (magnetic)",dec==null?"needs the magnetic model":f((r.brg-dec+360)%360,1)+"°"],["Nautical miles",f(r.m/1852,2)]]);}
function drawC3(){const a=NAV.parse($("#c-in").value);if(!a)return;const d=NAV.destination(a.lat,a.lon,num("c-brg"),num("c-dist")*1609.344);
  $("#c3-out").innerHTML=rows([["Arrive at",f(d.lat,6)+", "+f(d.lon,6)],["MGRS",NAV.toMGRS(d.lat,d.lon).text]]);}
on(["c-in"],drawC);on(["c-in2"],drawC2);on(["c-brg","c-dist"],drawC3);placeChips("#c-pre","c-in",drawC);placeChips("#c2-pre","c-in2",drawC2);

/* ---------- sun & moon ---------- */
function localMidnight(dateStr){ // midnight Pacific for the given calendar day
  const guess=new Date(dateStr+"T08:00:00Z"),off=new Date(guess.toLocaleString("en-US",{timeZone:TZ}))-new Date(guess.toLocaleString("en-US",{timeZone:"UTC"}));
  return new Date(new Date(dateStr+"T00:00:00Z").getTime()-off);}
function dur(ms){const m=Math.round(ms/60000);return Math.floor(m/60)+" h "+(m%60)+" min";}
function drawSun(){const p=NAV.parse($("#s-in").value),ds=$("#s-date").value;if(!p||!ds)return;const d0=localMidnight(ds),t=NAV.sunTimes(d0,p.lat,p.lon),mt=NAV.moonTimes(d0,p.lat,p.lon),ph=NAV.moonPhase(new Date(d0.getTime()+12*3600e3));
  $("#s-out").innerHTML=big(tfmt(t.rise)+" – "+tfmt(t.set),"sunrise to sunset")+rows([["Daylight",t.rise&&t.set?dur(t.set-t.rise):"—"],["First light (civil dawn)",tfmt(t.civilDawn)],["Last light (civil dusk)",tfmt(t.civilDusk)],
   ["Nautical dawn and dusk",tfmt(t.nautDawn)+" and "+tfmt(t.nautDusk)],["Sun highest",tfmt(t.noon)+" at "+f(t.noonAlt,1)+"°"],["Moonrise",tfmt(mt.rise)],["Moonset",tfmt(mt.set)],["Moon",ph.name+", "+f(ph.frac*100,0)+"% lit, "+f(ph.age,1)+" days old"]]);
  let h="";for(let i=0;i<14;i++){const di=new Date(d0.getTime()+i*864e5+3600e3),dd=localMidnight(isoDay(di)),ti=NAV.sunTimes(dd,p.lat,p.lon),pi=NAV.moonPhase(new Date(dd.getTime()+12*3600e3));
    h+=`<tr><td>${dfmt(new Date(dd.getTime()+12*3600e3))}</td><td>${tfmt(ti.rise)}</td><td>${tfmt(ti.set)}</td><td>${ti.rise&&ti.set?dur(ti.set-ti.rise):"—"}</td><td>${pi.name}</td><td class="n">${f(pi.frac*100,0)}%</td></tr>`;}
  $("#s-tbl").innerHTML=h;}
on(["s-in","s-date"],drawSun);placeChips("#s-pre","s-in",drawSun);

/* ---------- compass ---------- */
function drawMag(){const p=NAV.parse($("#m-in").value),ds=$("#m-date").value;if(!p||!ds)return;
  if(!MODEL){$("#m-out").innerHTML='<p class="note">The World Magnetic Model file is not on the library yet.</p>';$("#m2-out").innerHTML="";return;}
  const r=NAV.wmm(MODEL,p.lat,p.lon,(num("m-alt")||0)*0.0003048,decYear(new Date(ds+"T12:00:00Z"))),r2=NAV.wmm(MODEL,p.lat,p.lon,(num("m-alt")||0)*0.0003048,decYear(new Date(ds+"T12:00:00Z"))+1);
  $("#m-out").innerHTML=big(decTxt(r.dec),"declination")+rows([["Changing by",f((r2.dec-r.dec)*60,1)+"′ a year"],["Dip (inclination)",f(r.inc,1)+"°"],["Field strength",f(r.F,0)+" nT"],["Model",MODEL.model||"WMM"]])+
   (decYear(new Date(ds))>2030?'<p class="note warn">After 2030 this model is out of date; replace it with the next WMM.</p>':'');drawMag2(r.dec);}
function drawMag2(dec){if(dec==null){const p=NAV.parse($("#m-in").value);if(!p||!MODEL)return;dec=NAV.wmm(MODEL,p.lat,p.lon,0,decYear(new Date())).dec;}
  const b=num("m-brg"),t2m=$("#m-dir").value==="t2m",out=((t2m?b-dec:b+dec)%360+360)%360;
  $("#m2-out").innerHTML=big(f(out,0)+"°",t2m?"magnetic: set this on the compass":"true: plot this on the map")+'<p class="note">East declination: magnetic = true − declination. "Declination east, magnetic least."</p>';}
on(["m-in","m-date","m-alt"],drawMag);on(["m-brg","m-dir"],()=>drawMag2());placeChips("#m-pre","m-in",drawMag);

/* ---------- tides ---------- */
const ts=$("#t-st"),tids=Object.keys(TIDES).sort((a,b)=>TIDES[a].name.localeCompare(TIDES[b].name));
tids.forEach(k=>{const o=document.createElement("option");o.value=k;o.textContent=TIDES[k].name+" ("+k+")";ts.appendChild(o);});
if(!tids.length){const o=document.createElement("option");o.textContent="(tide data not on the library yet)";ts.appendChild(o);}
if(TIDES["9447659"])ts.value="9447659";
let tm=null;
function drawTide(){const k=ts.value,st=TIDES[k];if(!st){$("#t-out").innerHTML='<p class="note">The NOAA tide constants are not on the library yet.</p>';return;}
  if(!tm||tm.k!==k){tm=NAV.tideModel(st.cons,st.z0);tm.k=k;}
  const d0=localMidnight($("#t-date").value),days=+$("#t-days").value,ex=NAV.tideExtremes(tm,d0,days*24),now=new Date();
  const hNow=NAV.tideAt(tm,now),rising=NAV.tideAt(tm,new Date(now.getTime()+600000))>hNow;
  $("#t-out").innerHTML=big(f(hNow,1)+" ft",(rising?"and rising":"and falling")+" now")+rows([["Station",st.name],["Mean higher high water",f(st.mhhw,1)+" ft"]]);
  $("#t-tbl").innerHTML=ex.map(e=>`<tr><td>${dfmt(e.t)}</td><td>${tfmt(e.t)}</td><td>${e.high?"High":"Low"}</td><td class="n ${e.h<0?"warn":""}">${f(e.h,1)} ft</td></tr>`).join("");
  // curve
  const cv=$("#t-cv"),W=cv.clientWidth||700,H=220,dpr=window.devicePixelRatio||1;cv.width=W*dpr;cv.height=H*dpr;const g=cv.getContext("2d");g.scale(dpr,dpr);
  const n=days*96,pts=[];for(let i=0;i<=n;i++){const t=new Date(d0.getTime()+i*900000);pts.push(NAV.tideAt(tm,t));}
  const lo=Math.min(...pts,0)-0.5,hi=Math.max(...pts)+0.5,X=i=>30+(W-40)*i/n,Y=h=>10+(H-30)*(hi-h)/(hi-lo),css=getComputedStyle(document.body);
  g.strokeStyle=css.getPropertyValue("--line");g.fillStyle=css.getPropertyValue("--muted");g.font="11px system-ui";g.lineWidth=1;
  for(let h=Math.ceil(lo);h<=hi;h+=Math.max(1,Math.round((hi-lo)/6))){g.beginPath();g.moveTo(30,Y(h));g.lineTo(W-10,Y(h));g.stroke();g.fillText(h+"",4,Y(h)+4);}
  for(let dd=0;dd<=days;dd++){const x=X(dd*96);g.beginPath();g.moveTo(x,10);g.lineTo(x,H-20);g.stroke();}
  g.strokeStyle=css.getPropertyValue("--tape")||"#e3b21f";g.lineWidth=2;g.beginPath();pts.forEach((h,i)=>i?g.lineTo(X(i),Y(h)):g.moveTo(X(i),Y(h)));g.stroke();
  if(now>d0&&now<new Date(d0.getTime()+days*864e5)){const i=(now-d0)/900000;g.fillStyle=css.getPropertyValue("--warn");g.beginPath();g.arc(X(i),Y(hNow),4,0,7);g.fill();}}
on(["t-st","t-date","t-days"],drawTide);window.addEventListener("resize",()=>{if(!$("#p-tide").hidden)drawTide();});

/* ---------- slope, scale, pace ---------- */
function slope(rise,run){return{pct:100*rise/run,deg:Math.atan2(rise,run)*180/Math.PI,ratio:run/rise};}
function drawG(){const s=slope(num("g-rise"),num("g-run"));$("#g-out").innerHTML=big(f(s.pct,1)+"%","grade")+rows([["Angle",f(s.deg,1)+"°"],["Ratio","1 in "+f(Math.abs(s.ratio),1)],["Pitch",f(12*num("g-rise")/num("g-run"),2)+" in per 12"]]);}
on(["g-rise","g-run"],drawG);
function drawMs(){const sc=num("ms-scale"),inch=num("ms-in"),ft=inch*sc/12;$("#ms-out").innerHTML=big(f(ft/5280,2),"miles on the ground")+rows([["Feet",f(ft,0)],["Kilometres",f(ft*0.0003048,2)],["One inch on this map",f(sc/12/5280,3)+" mi = "+f(sc/12,0)+" ft"],
  ["On a 1:24,000 topo","1 km grid square = 1.64 in"]]);}
on(["ms-scale","ms-in"],drawMs);
function drawPc(){const per=num("pc-n"),u=$("#pc-u").value,m=num("pc-d")*(u==="mi"?1609.344:u==="km"?1000:1),p=m/100*per;
  $("#pc-out").innerHTML=big(f(p,0),"paces")+rows([["Every 100 m",f(per,0)+" paces"],["Pace length",f(100/per,2)+" m"]]);}
on(["pc-n","pc-d","pc-u"],drawPc);

window.__onTab=t=>{if(t==="tide")drawTide();};
drawC();drawSun();drawMag();drawG();drawMs();drawPc();
window.__alx=Object.assign({slope,declination},NAV);
'''.replace("__TIDES__", json.dumps(TIDES)).replace("__WMM__", json.dumps(WMM))

footer = '''<p>Sources: UTM and MGRS on the WGS84 ellipsoid (Snyder, USGS Professional Paper 1395); sun after NOAA's solar calculator (Meeus); moon after Meeus, lower precision; NOAA/NCEI World Magnetic Model 2025; tides by harmonic prediction from NOAA CO-OPS station constants with Schureman's astronomical arguments and nodal factors, checked against NOAA's own predictions.</p>
<p>The USGS topo quads and the library map are on the Maps & Navigation shelf.</p>'''

sections = {k: v.replace("@@POS_A@@", _POS_A).replace("@@POS_B@@", _POS_B) for k, v in sections.items()}
page("pages/nav.html", "Navigation calculators",
     "Coordinates in every common form, distance and bearing, sun and moon, compass declination, tides, slope and map scale.",
     [("coord", "Coordinates"), ("sun", "Sun & moon"), ("compass", "Compass"), ("tide", "Tides"), ("slope", "Slope & scale")],
     sections, script, footer, "alx-nav")
print("nav ok: %d tide stations, WMM %s" % (len(TIDES), "yes" if WMM else "no"))
