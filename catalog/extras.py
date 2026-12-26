"""Pages added 2 Nov 2026 (tracker APP-15 to APP-17): the ash and
fallout drift tool, the fallout decay calculator, and the forecast page (saved NWS forecast + barometer forecaster).

build.py writes them with write_all(out, write, stats). Everything works offline:
- /tools/downwind/                    where ash or fallout drifts from a source, for a wind you enter
- /tools/fallout/                     fallout decay (t^-1.2), dose inside and outside, when to come out
- /tools/forecast/                    the last NWS forecast the Pi saved (site/status/forecast.json, written on the Pi
                                      by forecast-fetch.py whenever it has internet) and a barometer forecast from our
                                      own stations (/api/weather/now) or numbers typed in
"""
import json, math

from design import page, crumb, esc
import sitecfg as S

# ---------------------------------------------------------------- places (approximate coordinates)
HOME = [S.HOME_A, S.HOME_B]                      # site.local.env: ALX_HOME_A_* and ALX_HOME_B_*
VOLCANOES = [("Mount Rainier", 46.8528, -121.7604), ("Glacier Peak", 48.1112, -121.1140), ("Mount Baker", 48.7768, -121.8132),
             ("Mount St. Helens", 46.1914, -122.1956), ("Mount Adams", 46.2024, -121.4909)]
MILITARY = [("Naval Station Everett", 47.9871, -122.2241), ("Seattle", 47.6062, -122.3321),
            ("Naval Base Kitsap-Bangor", 47.7262, -122.7142), ("NAS Whidbey Island", 48.3518, -122.6559),
            ("Joint Base Lewis-McChord", 47.1030, -122.5690), ("Fairchild AFB (Spokane)", 47.6151, -117.6558)]
TOWNS = [("Everett", 47.9790, -122.2021), ("Wenatchee", 47.4235, -120.3103), ("Ellensburg", 46.9965, -120.5478), ("Yakima", 46.6021, -120.5059),
         ("Spokane", 47.6588, -117.4260), ("Tacoma", 47.2529, -122.4443), ("Bellingham", 48.7519, -122.4787),
         ("Leavenworth", 47.5962, -120.6615), ("Moses Lake", 47.1301, -119.2781)]
COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def gc(a, b):
    """Great-circle distance (km) and initial bearing (degrees) from a to b, each (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = 2 * 6371.0088 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 +
                                            math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return d, (math.degrees(math.atan2(y, x)) + 360) % 360


def point(b):
    return COMPASS[int((b + 11.25) // 22.5) % 16]


def mi(km):
    return "{:,} mi".format(int(round(km / 1.609344)))


def where(src, place):
    """'75 mi north-northwest' style phrase: how far, and which way, the place is from the source."""
    d, b = gc(src[1:], place[1:])
    return d, b, "%s %s" % (mi(d), point(b))


def li(rows):
    return '<ul class="guide">%s</ul>' % "".join("<li>%s</li>" % r for r in rows)


def table(head, rows, cls="tbl"):
    return ('<div class="tblwrap"><table class="%s"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        cls, "".join("<th>%s</th>" % h for h in head), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows)))


def sources(rows):
    return '<h2>Where this comes from</h2><ul class="guide src">%s</ul>' % "".join("<li>%s</li>" % r for r in rows)


# ---------------------------------------------------------------- APP-15: downwind drift
def _places_js():
    return json.dumps({"sources": [{"n": n, "lat": la, "lon": lo, "k": "volcano"} for n, la, lo in VOLCANOES] +
                                  [{"n": n, "lat": la, "lon": lo, "k": "target"} for n, la, lo in MILITARY],
                       "home": [{"n": n, "lat": la, "lon": lo} for n, la, lo in HOME],
                       "towns": [{"n": n, "lat": la, "lon": lo} for n, la, lo in TOWNS]})


DOWNWIND_JS = r"""
(function(){
var D=window.ALX_PLACES, R=6371.0088, $=function(i){return document.getElementById(i)};
function rad(x){return x*Math.PI/180} function deg(x){return x*180/Math.PI}
function gc(a,b){var p1=rad(a.lat),p2=rad(b.lat),dl=rad(b.lon-a.lon);
  var d=2*R*Math.asin(Math.sqrt(Math.pow(Math.sin((p2-p1)/2),2)+Math.cos(p1)*Math.cos(p2)*Math.pow(Math.sin(dl/2),2)));
  var y=Math.sin(dl)*Math.cos(p2),x=Math.cos(p1)*Math.sin(p2)-Math.sin(p1)*Math.cos(p2)*Math.cos(dl);
  return {km:d,brg:(deg(Math.atan2(y,x))+360)%360}}
var CP=["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"];
function pt(b){return CP[Math.floor((b+11.25)/22.5)%16]}
function adiff(a,b){var d=Math.abs(a-b)%360;return d>180?360-d:d}
var sel=$("src"),q=new URLSearchParams(location.search);
D.sources.forEach(function(s,i){var o=document.createElement("option");o.value=i;o.textContent=s.n+(s.k=="target"?" (possible target)":"");sel.appendChild(o)});
var oc=document.createElement("option");oc.value="c";oc.textContent="Somewhere else (type its position)";sel.appendChild(oc);
if(q.get("src")!==null&&sel.querySelector('option[value="'+q.get("src")+'"]'))sel.value=q.get("src");
var dirs=$("dirs");CP.forEach(function(c,i){var b=document.createElement("button");b.type="button";b.textContent=c;b.dataset.d=i*22.5;
  b.addEventListener("click",function(){$("from").value=b.dataset.d;draw()});dirs.appendChild(b)});
["src","from","mph","spread","range","clat","clon"].forEach(function(i){$(i).addEventListener("input",draw)});
function source(){if(sel.value==="c"){var la=parseFloat($("clat").value),lo=parseFloat($("clon").value);
    if(isNaN(la)||isNaN(lo))return null;return {n:"Your point",lat:la,lon:lo}} return D.sources[+sel.value]}
function draw(){
  $("custom").hidden=sel.value!=="c";
  var s=source(),from=parseFloat($("from").value)||0,mph=Math.max(1,parseFloat($("mph").value)||1),
      spread=Math.max(2,Math.min(60,parseFloat($("spread").value)||15)),rmi=parseFloat($("range").value)||200;
  [].forEach.call(dirs.children,function(b){b.setAttribute("aria-pressed",String(Math.abs(+b.dataset.d-from)<0.01))});
  var to=(from+180)%360;$("toline").textContent="Wind from "+pt(from)+" ("+Math.round(from)+"°), so it carries ash or fallout toward "+pt(to)+" ("+Math.round(to)+"°).";
  if(!s){$("rows").innerHTML="";$("plot").innerHTML="";return}
  var W=520,C=W/2,sc=(C-28)/(rmi*1.609344),svg=[];
  svg.push('<svg viewBox="0 0 '+W+' '+W+'" role="img" aria-label="Drift from '+s.n+'">');
  for(var k=1;k<=4;k++){var rr=(C-28)*k/4;svg.push('<circle cx="'+C+'" cy="'+C+'" r="'+rr+'" class="ring"/><text x="'+(C+4)+'" y="'+(C-rr+14)+'" class="rl">'+Math.round(rmi*k/4)+' mi</text>')}
  ["N","E","S","W"].forEach(function(l,i){var a=rad(i*90),x=C+(C-12)*Math.sin(a),y=C-(C-12)*Math.cos(a);svg.push('<text x="'+x+'" y="'+(y+5)+'" class="cp">'+l+'</text>')});
  var a1=rad(to-spread),a2=rad(to+spread),L=C-28;
  svg.push('<path class="plume" d="M'+C+','+C+' L'+(C+L*Math.sin(a1))+','+(C-L*Math.cos(a1))+' A'+L+','+L+' 0 0 1 '+(C+L*Math.sin(a2))+','+(C-L*Math.cos(a2))+' Z"/>');
  var rows=[],taken=[];
  function plot(p,cls){var g=gc(s,p),r=g.km*sc;if(g.km/1.609344>rmi*1.02&&cls!="home")return g;
    var x=C+Math.min(r,L)*Math.sin(rad(g.brg)),y=C-Math.min(r,L)*Math.cos(rad(g.brg));
    var clash=taken.some(function(t){return x+8<t[0]+t[2]&&x+8+p.n.length*6.5>t[0]&&Math.abs(y-t[1])<13});
    svg.push('<circle cx="'+x+'" cy="'+y+'" r="'+(cls=="home"?6:3.5)+'" class="'+cls+'"/>'+(clash?'':'<text x="'+(x+8)+'" y="'+(y+4)+'" class="'+cls+'t">'+p.n+(g.km/1.609344>rmi?" (off the edge)":"")+'</text>'));
    if(!clash)taken.push([x+8,y,p.n.length*7.5+(g.km/1.609344>rmi?80:0)]);return g}
  var hg=D.home.map(function(p){return plot(p,"home")});
  D.towns.forEach(function(t){plot(t,"town")});
  D.home.concat(D.towns).forEach(function(p,i){var g=i<D.home.length?hg[i]:gc(s,p),m=g.km/1.609344,inn=adiff(g.brg,to)<=spread;
    rows.push({n:p.n,home:i<D.home.length,m:m,brg:g.brg,inn:inn,eta:m/mph})});
  svg.push('<circle cx="'+C+'" cy="'+C+'" r="7" class="src"/></svg>');
  $("plot").innerHTML=svg.join("");
  rows.sort(function(a,b){return (b.home-a.home)||(b.inn-a.inn)||(a.m-b.m)});
  $("rows").innerHTML=rows.map(function(r){return '<tr'+(r.home?' class="hm"':'')+'><td>'+r.n+'</td><td>'+Math.round(r.m)+' mi '+pt(r.brg)+'</td><td>'+
    (r.inn?'<b>In the path</b>':'No')+'</td><td>'+(r.inn?(r.eta<1?Math.round(r.eta*60)+' min':r.eta.toFixed(1)+' h'):'')+'</td></tr>'}).join("");
}
draw();
})();
"""


def render_downwind():
    body = (crumb("../../", [("Tools", "../", False), ("Ash and fallout drift", None, False)]) +
            '<h1>Ash and fallout drift</h1>'
            '<p class="lede">Where ash or fallout would go from a volcano or a blast, for the wind you enter, and roughly when it '
            'would arrive at each place. A rough guide: real plumes curve and spread as the wind changes with height.</p>'
            '<div class="form">'
            '<label>From<select id="src"></select></label>'
            '<div id="custom" hidden class="row2"><label>Latitude<input id="clat" inputmode="decimal" placeholder="47.6"></label>'
            '<label>Longitude<input id="clon" inputmode="decimal" placeholder="-122.3"></label></div>'
            '<div><span class="lab">Wind blowing from</span><div class="chips dirs" id="dirs"></div></div>'
            '<div class="row3"><label>Degrees<input id="from" type="number" min="0" max="359" value="225"></label>'
            '<label>Speed, mph<input id="mph" type="number" min="1" value="40"></label>'
            '<label>Spread, ±degrees<input id="spread" type="number" min="2" max="60" value="15"></label></div>'
            '<label>Show out to<select id="range"><option value="100">100 miles</option><option value="200" selected>200 miles</option>'
            '<option value="300">300 miles</option><option value="400">400 miles</option></select></label>'
            '</div><p class="out" id="toline"></p><div class="plot" id="plot"></div>' +
            '<div class="tblwrap"><table class="tbl"><thead><tr><th>Place</th><th>From the source</th><th>In the path?</th>'
            '<th>Arrives after</th></tr></thead><tbody id="rows"></tbody></table></div>' +
            '<h2>Which wind to use</h2>' + li([
                'Ash and fallout ride the winds a few miles up, which are often stronger than at the ground and can come from a '
                'different direction. Use the winds-aloft forecast if you have one; otherwise watch which way high clouds move.',
                'Winds aloft here blow most often from the southwest to west (that is the starting setting), which carries a '
                'Rainier or Puget Sound plume toward eastern Washington.',
                'Speed sets the arrival times: 30 to 60 mph aloft is common. Spread widens the path for a wind that wanders; '
                'use 25 to 30 degrees if you are unsure.',
                'Arrival time is distance divided by wind speed, from the moment of the eruption or blast.']) +
            '<p class="note">Coordinates are approximate.</p>')
    script = '<script>window.ALX_PLACES=%s;</script>\n<script>%s</script>\n' % (_places_js(), DOWNWIND_JS)
    return page("Ash and fallout drift — Alexandria", body, 2, scripts=script, g="emer", tab="tools")


# ---------------------------------------------------------------- APP-15: fallout decay
FALLOUT_JS = r"""
(function(){
var $=function(i){return document.getElementById(i)};
// dose rate R(t) = R1 * t^-1.2 (t in hours after the blast); dose between t1 and t2 = 5 R1 (t1^-0.2 - t2^-0.2)
var U={"R/h":1,"mR/h":0.001,"mSv/h":0.1,"µSv/h":0.0001};      // to R/h, taking 1 R as about 10 mSv
function fmt(x){if(!isFinite(x))return "—";if(x>=100)return Math.round(x).toLocaleString();if(x>=10)return x.toFixed(1);if(x>=1)return x.toFixed(2);if(x>=0.01)return x.toFixed(3);return x.toExponential(1)}
function pct(x){return x>=10?x.toFixed(0):x>=1?x.toFixed(1):x.toPrecision(2)}
function t(h){if(h<1)return Math.round(h*60)+" min";if(h<48)return (h<10?h.toFixed(1):Math.round(h))+" h";return (h/24<10?(h/24).toFixed(1):Math.round(h/24))+" days"}
["rate","unit","at","pf","from","to","out","outat","goal"].forEach(function(i){$(i).addEventListener("input",calc)});
document.querySelectorAll("[data-pf]").forEach(function(b){b.addEventListener("click",function(){$("pf").value=b.dataset.pf;calc()})});
function calc(){
  var u=$("unit").value,k=U[u],r=parseFloat($("rate").value),at=parseFloat($("at").value),pf=Math.max(1,parseFloat($("pf").value)||1);
  document.querySelectorAll("[data-pf]").forEach(function(b){b.setAttribute("aria-pressed",String(+b.dataset.pf===pf))});
  var ok=r>0&&at>0;
  var R1=ok?r*k*Math.pow(at,1.2):1;          // R/h at 1 hour
  var hs=[1,2,4,7,12,24,49,72,168,336,720,2160];
  $("tbl").innerHTML=hs.map(function(h){var x=R1*Math.pow(h,-1.2);return '<tr><td>'+t(h)+'</td><td>'+(ok?fmt(x/k)+' '+u+'<br><span class="dim">'+fmt(x/k/pf)+' inside</span>':'')+'</td><td>'+pct(100*Math.pow(h,-1.2))+'%</td></tr>'}).join("");
  $("tblhead").textContent=ok?("Your reading of "+r+" "+u+" at "+t(at)+" means about "+fmt(R1/k)+" "+u+" at 1 hour."):"Enter a reading for dose rates; the right-hand column works without one.";
  var f=parseFloat($("from").value),e=parseFloat($("to").value);
  if(ok&&f>0&&e>f){var dose=5*R1*(Math.pow(f,-0.2)-Math.pow(e,-0.2));
    $("dose").innerHTML="From "+t(f)+" to "+t(e)+" after the blast: about <b>"+fmt(dose)+" R</b> outside, <b>"+fmt(dose/pf)+" R</b> in a shelter with protection factor "+pf+"."}
  else $("dose").textContent=ok?"Set a start and an end time, end after start.":"Needs a meter reading.";
  var om=parseFloat($("out").value),oa=parseFloat($("outat").value);
  if(ok&&om>0&&oa>0){var t2=oa+om/60,d=5*R1*(Math.pow(oa,-0.2)-Math.pow(t2,-0.2));$("trip").innerHTML="Going out for "+om+" minutes at "+t(oa)+" adds about <b>"+fmt(d)+" R</b>."}
  else $("trip").textContent="";
  var g=parseFloat($("goal").value);
  if(ok&&g>0){var tg=Math.pow(R1/(g*k),1/1.2);$("when").innerHTML="Outside dose rate falls to "+g+" "+u+" at about <b>"+t(tg)+"</b> after the blast; "+
    "below 10 R/h (the dangerous fallout zone) at "+t(Math.pow(R1/10,1/1.2))+"; below 0.01 R/h (the hot zone edge) at "+t(Math.pow(R1/0.01,1/1.2))+"."}
  else $("when").textContent="";
}
calc();
})();
"""


def render_fallout():
    body = (crumb("../../", [("Tools", "../", False), ("Fallout decay", None, False)]) +
            '<h1>Fallout decay</h1>'
            '<p class="lede">How fast fallout weakens, what dose you would take inside and outside, and when it is safer to come '
            'out. For every 7-fold increase in time after the blast, the dose rate falls about 10 times.</p>'
            '<div class="form">'
            '<div class="row3"><label>Meter reading<input id="rate" type="number" min="0" step="any" placeholder="e.g. 25"></label>'
            '<label>Units<select id="unit"><option>R/h</option><option>mR/h</option><option>mSv/h</option><option>µSv/h</option></select></label>'
            '<label>Hours after the blast<input id="at" type="number" min="0.5" step="any" value="1"></label></div>'
            '<div><span class="lab">Shelter</span><div class="chips">'
            '<button type="button" data-pf="1">Outside</button><button type="button" data-pf="3">Wood house, ground floor (rough)</button>'
            '<button type="button" data-pf="10">Adequate shelter (10 or more)</button></div></div>'
            '<label>Protection factor<input id="pf" type="number" min="1" step="any" value="10"></label>'
            '</div>'
            '<h2>Dose rate over time</h2><p class="note" id="tblhead"></p>'
            '<div class="tblwrap"><table class="tbl"><thead><tr><th>After the blast</th><th>Dose rate</th><th>Of the 1-hour rate</th></tr></thead>'
            '<tbody id="tbl"></tbody></table></div>'
            '<h2>Total dose</h2><div class="form"><div class="row2"><label>From, hours after<input id="from" type="number" step="any" value="1"></label>'
            '<label>To, hours after<input id="to" type="number" step="any" value="24"></label></div></div><p class="out" id="dose"></p>'
            '<h2>A trip outside</h2><div class="form"><div class="row2"><label>Minutes outside<input id="out" type="number" step="any" value="15"></label>'
            '<label>Starting, hours after<input id="outat" type="number" step="any" value="24"></label></div></div><p class="out" id="trip"></p>'
            '<h2>When it falls below</h2><div class="form"><label>Dose rate, same units as your reading<input id="goal" type="number" step="any" value="0.1"></label></div>'
            '<p class="out" id="when"></p>' +
            '<h2>Know the limits</h2>' + li([
                'This needs a real survey meter reading taken after the fallout has stopped falling. The rule assumes one '
                'detonation; more blasts, or fallout still arriving, make it wrong.',
                'The rule holds from about half an hour to six months after the blast.',
                'mSv/h and µSv/h are converted taking 1 R as about 10 mSv. Many cheap counters read only low levels and '
                'max out in heavy fallout.',
                'Protection factor 10 is FEMA\'s mark for adequate shelter (a basement, the middle of a large building). '
                'The wood-house figure is rough: ordinary houses give poor protection.',
                'Officials\' guidance on the radio comes first.']) +
            '<p class="note">From Glasstone and Dolan, The Effects of Nuclear Weapons (1977): dose rate falls as time to the power '
            '-1.2; FEMA, Planning Guidance for Response to a Nuclear Detonation (2022).</p>')
    return page("Fallout decay — Alexandria", body, 2, scripts="<script>%s</script>\n" % FALLOUT_JS, g="emer", tab="tools")


# ---------------------------------------------------------------- APP-16: forecast without the internet
FORECAST_JS = r"""
(function(){
var $=function(i){return document.getElementById(i)};
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function ago(ts){var s=(Date.now()/1000-ts),h=s/3600;if(h<1){var m=Math.max(1,Math.round(s/60));return m+(m==1?" minute ago":" minutes ago")}if(h<48)return Math.round(h)+" hours ago";return Math.round(h/24)+" days ago"}
// ---- saved NWS forecast (written on the Pi by forecast-fetch.py)
fetch("/status/forecast.json",{cache:"no-store"}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(F){
  var old=(Date.now()/1000-F.fetched)/3600;
  $("fage").innerHTML="Saved "+ago(F.fetched)+" ("+new Date(F.fetched*1000).toLocaleString([], {weekday:"short",month:"short",day:"numeric",hour:"numeric",minute:"2-digit"})+")."+
    (old>36?" <b>Older than a day and a half: the later days are guesswork now, and the barometer below is the better guide.</b>":"");
  var tabs=$("ftabs"),body=$("fbody");
  F.places.forEach(function(p,i){var b=document.createElement("button");b.type="button";b.textContent=p.name;b.addEventListener("click",function(){show(i)});tabs.appendChild(b)});
  function show(i){var p=F.places[i];[].forEach.call(tabs.children,function(b,j){b.setAttribute("aria-pressed",String(i===j))});
    var h="";
    if(p.alerts&&p.alerts.length)h+=p.alerts.map(function(a){return '<div class="alert"><b>'+esc(a.event)+'</b> '+esc(a.headline||"")+
      (a.expires?'<br><span class="dim">Until '+new Date(a.expires).toLocaleString([], {weekday:"short",hour:"numeric",minute:"2-digit"})+'</span>':'')+
      (a.instruction?'<p>'+esc(a.instruction)+'</p>':'')+'</div>'}).join("");
    h+='<div class="periods">'+(p.periods||[]).map(function(x){var past=Date.parse(x.endTime)<Date.now();
      return '<div class="per'+(past?' past':'')+'"><div class="pn">'+esc(x.name)+(past?' <span class="dim">(past)</span>':'')+'</div><div class="pt">'+esc(x.temperature)+'°'+esc(x.temperatureUnit||"F")+
      (x.pop!=null?' · '+x.pop+'% rain':'')+'</div><div class="pw">'+esc(x.windDirection||"")+' '+esc(x.windSpeed||"")+'</div><p>'+esc(x.detailedForecast||x.shortForecast)+'</p></div>'}).join("")+'</div>';
    if(p.afd&&p.afd.text)h+='<details class="sec"><summary><span class="t">Forecaster\'s discussion ('+esc(p.office)+')</span><span class="c">'+
      (p.afd.issued?new Date(p.afd.issued).toLocaleString([], {weekday:"short",hour:"numeric",minute:"2-digit"}):'')+'</span></summary><pre class="afd">'+esc(p.afd.text)+'</pre></details>';
    body.innerHTML=h}
  show(0);
}).catch(function(){$("fage").innerHTML="No forecast saved yet. The Pi saves one each hour while it has internet (forecast-fetch on the Pi)."});
// ---- barometer forecast: Zambretti (Negretti & Zambra), as commonly implemented
var WORDS=["Settled fine","Fine weather","Becoming fine","Fine, becoming less settled","Fine, possible showers","Fairly fine, improving",
 "Fairly fine, possible showers early","Fairly fine, showery later","Showery early, improving","Changeable, mending","Fairly fine, showers likely",
 "Rather unsettled, clearing later","Unsettled, probably improving","Showery, bright intervals","Showery, becoming less settled","Changeable, some rain",
 "Unsettled, short fine intervals","Unsettled, rain later","Unsettled, some rain","Mostly very unsettled","Occasional rain, worsening",
 "Rain at times, very unsettled","Rain at frequent intervals","Rain, very unsettled","Stormy, may improve","Stormy, much rain"];
var RISE=[25,25,25,24,24,19,16,12,11,9,8,6,5,2,1,1,0,0,0,0,0,0],STEADY=[25,25,25,25,25,25,23,23,22,18,15,13,10,4,1,1,0,0,0,0,0,0],
    FALL=[25,25,25,25,25,25,25,25,23,23,21,20,17,14,7,3,1,1,1,0,0,0];
var WADJ={N:6,NNE:5,NE:5,ENE:2,E:-0.5,ESE:-2,SE:-5,SSE:-8.5,S:-12,SSW:-10,SW:-6,WSW:-4.5,W:-3,WNW:-0.5,NW:1.5,NNW:3};
var CP=["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"];
function tendency(d){var a=Math.abs(d),w=a<0.1?"steady":a<=1.5?"slowly":a<=3.5?"":a<=6?"quickly":"very rapidly";
  return a<0.1?"Steady":((d>0?"Rising":"Falling")+(w?" "+w:""))}
function zam(hpa,d3,wdir,month){
  var trend=d3>=1.6?1:d3<=-1.6?2:0,range=100,bottom=950,zc=range/22,p=hpa;
  if(wdir!=null&&wdir!==""){var c=CP[Math.floor((+wdir+11.25)/22.5)%16];p+=WADJ[c]/100*range}
  var summer=month>=4&&month<=9;if(summer&&trend==1)p+=7/100*range;if(summer&&trend==2)p-=7/100*range;
  if(p>=1050)p=1049.9;var o=Math.floor((p-bottom)/zc);o=Math.max(0,Math.min(21,o));
  var i=(trend==1?RISE:trend==2?FALL:STEADY)[o];return {text:WORDS[i],letter:"ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i],trend:trend}}
function card(name,hpa,d3,wdir,month,note,bad){
  var z=zam(hpa,d3==null?0:d3,wdir,month);
  return '<div class="zcard"><div class="pn">'+esc(name)+'</div><div class="zt">'+(bad?'No forecast: pressure not set to sea level':z.text)+'</div><div class="dim">'+hpa.toFixed(1)+' hPa ('+(hpa/33.8639).toFixed(2)+' inHg) · '+
    (d3==null?'no 3-hour trend yet, taken as steady':tendency(d3)+' ('+(d3>0?'+':'')+d3.toFixed(1)+' hPa in 3 hours)')+(wdir!=null&&wdir!==""?' · wind from '+CP[Math.floor((+wdir+11.25)/22.5)%16]:'')+
    '</div>'+(note?'<p class="dim">'+note+'</p>':'')+(d3!=null&&d3<=-6?'<p><b>Pressure is falling very fast: strong wind or a storm is likely within hours.</b></p>':'')+'</div>'}
var mo=new Date().getMonth()+1;
fetch("/api/weather/now",{cache:"no-store"}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(W){
  var out=W.stations.filter(function(s){return s.latest&&s.latest.baromrelin}).map(function(s){
    var p=s.latest.baromrelin*33.8639,d3=s.baro_3h_ago?(s.latest.baromrelin-s.baro_3h_ago)*33.8639:null,note="";
    if(s.latest.baromabsin&&Math.abs(s.latest.baromrelin-s.latest.baromabsin)<0.05&&s.latest.baromrelin<29)
      note="This console's relative pressure looks unset (it matches the absolute reading). Set it to sea-level pressure on the console, or this forecast is wrong.";
    var stale=(W.now-(s.ts||0))>1800?" (last report "+ago(s.ts)+")":"";
    return card(s.name+stale,p,d3,s.latest.winddir,mo,note,!!note)});
  $("zst").innerHTML=out.length?out.join(""):'<p class="note">No station has reported pressure yet. Use the boxes below with any barometer.</p>';
}).catch(function(){$("zst").innerHTML='<p class="note">The weather stations service isn\'t answering. Use the boxes below with any barometer.</p>'});
["mp","mu","md","mw"].forEach(function(i){$(i).addEventListener("input",manual)});
function manual(){var v=parseFloat($("mp").value),u=$("mu").value,d=parseFloat($("md").value);
  if(!(v>0)){$("zman").innerHTML="";return}
  var f=u==="inHg"?33.8639:1,hpa=v*f,d3=isNaN(d)?null:d*f;
  if(hpa<900||hpa>1090){$("zman").innerHTML='<p class="note">That pressure is out of range for sea level. Use a sea-level (relative) reading.</p>';return}
  $("zman").innerHTML=card("Your barometer",hpa,d3,$("mw").value,mo,"")}
manual();
})();
"""


def render_forecast():
    comp = "".join('<option value="%g">%s</option>' % (i * 22.5, c) for i, c in enumerate(COMPASS))
    body = (crumb("../../", [("Tools", "../", False), ("Forecast and barometer", None, False)]) +
            '<h1>Forecast and barometer</h1>'
            '<p class="lede">The last National Weather Service forecast the library saved while it had internet, and a forecast '
            'worked out from our own barometers for when that forecast is too old.</p>'
            '<h2>Last saved forecast</h2><p class="note" id="fage">Loading…</p><div class="chips tabsw" id="ftabs"></div><div id="fbody"></div>'
            '<h2>From the barometer</h2>'
            '<p>Pressure and its change over three hours, with the wind direction and the season, give a rough 12-hour outlook '
            '(the Zambretti forecaster). It works best west of the mountains; east of the Cascades and in summer it is a weaker guide.</p>'
            '<div id="zst"><p class="note">Loading our stations…</p></div>'
            '<h3 class="sub">Any barometer</h3><div class="form"><div class="row2">'
            '<label>Pressure, sea level<input id="mp" type="number" step="any" placeholder="30.05"></label>'
            '<label>Units<select id="mu"><option>inHg</option><option>hPa</option></select></label></div><div class="row2">'
            '<label>Change in the last 3 hours (+ rising, − falling)<input id="md" type="number" step="any" placeholder="-0.06"></label>'
            '<label>Wind from<select id="mw"><option value="">Calm or unknown</option>%s</select></label></div></div><div id="zman"></div>' % comp +
            '<h2>Reading the trend</h2>' + table(["3-hour change", "Called", "Usually means"], [
                ["Under 0.1 hPa (0.003 inHg)", "Steady", "No change soon"],
                ["0.1 to 1.5 hPa (to 0.04 inHg)", "Rising or falling slowly", "Slow change"],
                ["1.6 to 3.5 hPa (0.05 to 0.10 inHg)", "Rising or falling", "Change within a day; falling often means rain coming"],
                ["3.6 to 6 hPa (0.11 to 0.18 inHg)", "Quickly", "Wind increasing; a front or low near"],
                ["Over 6 hPa (0.18 inHg)", "Very rapidly", "Gale or storm likely within hours"]]) +
            '<p class="note">Trend terms from the UK Met Office shipping forecast. Zambretti forecaster after Negretti &amp; Zambra (1915). '
            'Our stations: <a href="/weather/">readings and graphs</a>. More on reading the sky and a barometer on the '
            '<a href="/shelf/weather/">Weather shelf</a>.</p>')
    return page("Forecast and barometer — Alexandria", body, 2, scripts="<script>%s</script>\n" % FORECAST_JS, g="home", tab="tools")


def write_all(out, write, stats):
    write(out, "tools/downwind/index.html", render_downwind())
    write(out, "tools/fallout/index.html", render_fallout())
    write(out, "tools/forecast/index.html", render_forecast())
