import json, os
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

# monthly solar from NREL PVWatts (calc-data.sh); filled in when the data arrives
SUN = {}
for label in (_S.HOME_A[0], _S.HOME_B[0]):                       # site.local.env: ALX_HOME_A_NAME, ALX_HOME_B_NAME
    site = _S.slug(label)
    p = os.path.join(os.path.dirname(__file__), "data", "sun", "%s-pvwatts.json" % site)
    if os.path.exists(p):
        o = json.load(open(p)).get("outputs", {})
        if o.get("ac_monthly"):
            SUN[label] = {"ac": [round(x, 1) for x in o["ac_monthly"]], "sr": [round(x, 2) for x in o["solrad_monthly"]]}

sections = {
"bat": '''
<h2>Battery runtime</h2>
<p class="sub">How long the bank lasts at a steady load. Defaults are for a 48 V LiFePO4 bank.</p>
<div class="grid">
 <label for="b-v">Bank voltage (nominal)<select id="b-v"><option value="12.8">12.8 V (4 cells)</option><option value="25.6">25.6 V (8 cells)</option><option value="51.2" selected>51.2 V (16 cells, "48 V")</option></select></label>
 <label for="b-n">Batteries in parallel<input id="b-n" type="number" inputmode="numeric" min="1" step="1" value="2"></label>
 <label for="b-ah">Amp-hours each<input id="b-ah" type="number" inputmode="decimal" min="1" step="1" value="100"></label>
 <label for="b-soc">Charge now (%)<input id="b-soc" type="number" inputmode="numeric" min="0" max="100" step="5" value="100"></label>
 <label for="b-min">Stop at (% left)<input id="b-min" type="number" inputmode="numeric" min="0" max="90" step="5" value="10"></label>
 <label for="b-w">Load (watts, AC side)<input id="b-w" type="number" inputmode="decimal" min="0" step="10" value="400"></label>
 <label for="b-eff">Inverter efficiency (%)<input id="b-eff" type="number" inputmode="numeric" min="50" max="100" step="1" value="92"></label>
</div>
<div class="chips" id="b-pre"><button type="button" data-b-w="60">Fridge (average 60 W)</button><button type="button" data-b-w="150">Fridge, lights, Pi, router</button><button type="button" data-b-w="400">Light household</button><button type="button" data-b-w="1000">Well pump running</button><button type="button" data-b-w="1500">Space heater</button></div>
<div class="out" id="b-out"></div>
<h2>Charge from resting voltage (LiFePO4)</h2>
<p class="sub">Rest the bank an hour with no load or charge first. The LiFePO4 curve is flat from about 20% to 90%, so voltage is a rough guide; the SmartShunt's reading is the one to trust.</p>
<div class="grid">
 <label for="v-cells">Cells in series<select id="v-cells"><option value="4">4 (12.8 V)</option><option value="8">8 (25.6 V)</option><option value="16" selected>16 (51.2 V)</option></select></label>
 <label for="v-v">Resting voltage<input id="v-v" type="number" inputmode="decimal" step="0.01" value="52.8"></label>
</div>
<div class="out" id="v-out"></div>
<div class="tbl"><table><thead><tr><th>Charge</th><th>Per cell</th><th>Bank</th></tr></thead><tbody id="v-tbl"></tbody></table></div>
''',
"load": '''
<h2>Load planner</h2>
<p class="sub">List what has to run. Gives daily energy, the inverter size needed for the biggest moment, the battery bank for a number of days without sun, and the solar array to refill it.</p>
<div class="lst" id="ld-list"></div>
<button type="button" class="add" id="ld-add">Add a load</button>
<div class="grid">
 <label for="ld-days">Days without sun to ride out<input id="ld-days" type="number" inputmode="decimal" min="0.5" step="0.5" value="2"></label>
 <label for="ld-dod">Usable share of the bank (%)<input id="ld-dod" type="number" inputmode="numeric" min="10" max="100" step="5" value="80"></label>
 <label for="ld-v">Bank voltage<select id="ld-v"><option value="12.8">12.8 V</option><option value="25.6">25.6 V</option><option value="51.2" selected>51.2 V</option></select></label>
 <label for="ld-site">Sun at<select id="ld-site"></select></label>
</div>
<div class="out" id="ld-out"></div>
''',
"solar": '''
<h2>Solar output by month</h2>
<p class="sub">What an array will make at each property through the year, from NREL's PVWatts model with typical-year weather for that spot: south-facing at a 45° tilt, 14% system losses. Snow and shade not counted.</p>
<div class="grid">
 <label for="s-site">Property<select id="s-site"></select></label>
 <label for="s-kw">Array size (kW of panels)<input id="s-kw" type="number" inputmode="decimal" min="0" step="0.1" value="4"></label>
 <label for="s-use">Daily use to compare (kWh)<input id="s-use" type="number" inputmode="decimal" min="0" step="0.5" value="6"></label>
</div>
<div class="out" id="s-out"></div>
<div class="tbl"><table><thead><tr><th>Month</th><th>Sun hours / day</th><th>kWh / month</th><th>kWh / day</th><th>vs daily use</th></tr></thead><tbody id="s-tbl"></tbody></table></div>
''',
"gen": '''
<h2>Generator fuel</h2>
<p class="sub">Hours on a tank, and fuel for a number of days. Fuel use is taken from the full-load figure in the generator's manual and scaled for the load: generators burn about a third of full-load fuel even at idle.</p>
<div class="grid">
 <label for="g-kw">Generator rated output (watts)<input id="g-kw" type="number" inputmode="decimal" min="100" step="100" value="5000"></label>
 <label for="g-full">Fuel at full load (gallons per hour)<input id="g-full" type="number" inputmode="decimal" min="0" step="0.05" value="0.75"></label>
 <label for="g-load">Average load (watts)<input id="g-load" type="number" inputmode="decimal" min="0" step="100" value="2000"></label>
 <label for="g-tank">Fuel tank (gallons)<input id="g-tank" type="number" inputmode="decimal" min="0" step="0.5" value="5"></label>
 <label for="g-hrs">Hours run per day<input id="g-hrs" type="number" inputmode="decimal" min="0" max="24" step="1" value="6"></label>
 <label for="g-days">Days<input id="g-days" type="number" inputmode="decimal" min="0" step="1" value="7"></label>
</div>
<div class="out" id="g-out"></div>
<h2>Ohm's law and power</h2>
<p class="sub">Fill any two; the rest follow.</p>
<div class="grid">
 <label for="o-v">Volts<input id="o-v" type="number" inputmode="decimal" step="any" value="51.2"></label>
 <label for="o-a">Amps<input id="o-a" type="number" inputmode="decimal" step="any" value=""></label>
 <label for="o-r">Ohms<input id="o-r" type="number" inputmode="decimal" step="any" value=""></label>
 <label for="o-w">Watts<input id="o-w" type="number" inputmode="decimal" step="any" value="2400"></label>
</div>
<div class="out" id="o-out"></div>
''',
}

script = r'''
const SUN=__SUN__;
/* ---------- battery ---------- */
function runtime(V,n,ah,soc,stop,w,eff){const wh=V*n*ah*Math.max(0,soc-stop)/100,dc=w/(eff/100);return{wh,dc,h:wh/dc,amps:dc/V};}
function drawBat(){const r=runtime(num("b-v"),num("b-n"),num("b-ah"),num("b-soc"),num("b-min"),num("b-w"),num("b-eff"));
  const h=r.h,txt=h>=48?f(h/24,1)+"<small>days</small>":f(h,1)+"<small>hours</small>";
  $("#b-out").innerHTML=`<div class="big">${txt}</div>`+rows([["Usable energy",f(r.wh/1000,2)+" kWh"],["Draw from the battery",f(r.dc,0)+" W at "+f(r.amps,1)+" A"],
   ["Bank size",f(num("b-v")*num("b-n")*num("b-ah")/1000,2)+" kWh"]])+(num("b-w")>2400&&num("b-v")>50?'<p class="note warn">Over 2,400 W the MultiPlus-II 48/3000 is beyond its continuous rating.</p>':'');}
on(["b-v","b-n","b-ah","b-soc","b-min","b-w","b-eff"],drawBat);chips("#b-pre",drawBat);
const LFP=[[100,3.40],[90,3.35],[80,3.32],[70,3.30],[60,3.27],[50,3.26],[40,3.25],[30,3.22],[20,3.20],[10,3.00],[0,2.50]];
function lfpSoc(cellV){if(cellV>=LFP[0][1])return 100;if(cellV<=LFP[LFP.length-1][1])return 0;
  for(let i=0;i<LFP.length-1;i++){const[a,va]=LFP[i],[b,vb]=LFP[i+1];if(cellV<=va&&cellV>=vb)return b+(a-b)*(cellV-vb)/(va-vb);}return NaN;}
function drawSoc(){const c=num("v-cells"),v=num("v-v"),soc=lfpSoc(v/c);
  $("#v-out").innerHTML=big("about "+f(Math.round(soc/5)*5,0)+"%","charged")+rows([["Per cell",f(v/c,3)+" V"]]);
  $("#v-tbl").innerHTML=LFP.map(([p,cv])=>`<tr${Math.abs(p-soc)<5?' class="pick"':''}><td>${p}%</td><td class="n">${cv.toFixed(2)} V</td><td class="n">${(cv*c).toFixed(1)} V</td></tr>`).join("");}
on(["v-cells","v-v"],drawSoc);

/* ---------- loads ---------- */
const LOADS=[["Refrigerator (Energy Star)",150,24,1,0.4,5],["Chest freezer",100,24,1,0.35,5],["LED lights",10,5,6,1,1],["Well pump (½ hp, 240 V)",1000,1,1,1,3],
 ["Raspberry Pi library + router",15,24,1,1,1],["Laptop",60,4,1,1,1],["Phone and tablet charging",20,3,3,1,1],["TV",100,3,1,1,1],["Microwave",1200,0.25,1,1,1.5],["Furnace blower",500,4,1,1,3]];
// [name, watts, hours/day, qty, duty (share of the hours it actually draws), surge multiple]
let LD;try{LD=S.loads||null}catch(e){}if(!LD)LD=LOADS.slice(0,6).map(r=>r.slice());
const site=$("#ld-site"),ssite=$("#s-site");
Object.keys(SUN).forEach(k=>{[site,ssite].forEach(sel=>{const o=document.createElement("option");o.textContent=k;sel.appendChild(o);});});
if(!Object.keys(SUN).length){[site,ssite].forEach(sel=>{const o=document.createElement("option");o.textContent="(sun data not on the library)";o.value="";sel.appendChild(o);});}
if(Object.keys(SUN).includes(@@SITE_B@@))site.value=ssite.value=@@SITE_B@@;
function ldRender(){const box=$("#ld-list");box.innerHTML='<div class="lrow" style="font-size:.75rem;color:var(--muted)"><span>Load</span><span>Watts</span><span>Hours/day</span><span>How many</span><span></span></div>';
  LD.forEach((r,i)=>{const d=document.createElement("div");d.className="lrow";
    d.innerHTML=`<input aria-label="Load" value="${esc(r[0])}"><input type="number" inputmode="decimal" min="0" step="1" aria-label="Watts" value="${r[1]}"><input type="number" inputmode="decimal" min="0" max="24" step="0.25" aria-label="Hours per day" value="${r[2]}"><input type="number" inputmode="numeric" min="0" step="1" aria-label="How many" value="${r[3]}"><button type="button">Remove</button>`;
    const ins=d.querySelectorAll("input");ins.forEach((x,j)=>x.addEventListener("input",()=>{r[j]=j?parseFloat(x.value)||0:x.value;drawLoad();}));
    d.querySelector("button").onclick=()=>{LD.splice(i,1);ldRender();drawLoad();};box.appendChild(d);});}
$("#ld-add").onclick=()=>{LD.push(["New load",100,1,1,1,1]);ldRender();drawLoad();};
function plan(loads,days,dod,V,sunH){let wh=0,peak=0,surge=0;loads.forEach(r=>{const[n,w,h,q,duty,sm]=[r[0],+r[1]||0,+r[2]||0,+r[3]||0,r[4]==null?1:+r[4],r[5]==null?1:+r[5]];
    wh+=w*h*q*duty;peak+=w*q;surge=Math.max(surge,w*((sm||1)-1));});
  const bankWh=wh*days/(dod/100)/0.92,ah=bankWh/V,arrayKw=sunH?wh/0.92/(sunH*0.77)/1000:NaN;return{wh,peak,surgeW:peak+surge,bankWh,ah,arrayKw};}
function worstSun(k){const s=SUN[k];if(!s)return NaN;return Math.min(...s.ac)/30.4;} // kWh/day per kW in the worst month
function drawLoad(){S.loads=LD;save();const k=site.value,s=SUN[k];
  const worst=s?Math.min(...s.ac.map((x,i)=>x/[31,28,31,30,31,30,31,31,30,31,30,31][i])):NaN; // kWh/kW/day
  const p=plan(LD,num("ld-days"),num("ld-dod"),num("ld-v"),0);
  const best=s?Math.max(...s.ac.map((x,i)=>x/[31,28,31,30,31,30,31,31,30,31,30,31][i])):NaN;
  const arrWorst=p.wh/0.92/1000/worst,arrBest=p.wh/0.92/1000/best;
  $("#ld-out").innerHTML=big(f(p.wh/1000,2),"kWh a day")+rows([["Running at once (all on)",f(p.peak,0)+" W"],["Biggest start-up moment",f(p.surgeW,0)+" W"],
   ["Battery for "+f(num("ld-days"),1)+" days",f(p.bankWh/1000,1)+" kWh = "+f(p.ah,0)+" Ah at "+num("ld-v")+" V"],
   ["… in 100 Ah batteries",f(Math.ceil(p.ah/100),0)],
   ["Array to cover the worst month",isFinite(arrWorst)?f(arrWorst,1)+" kW of panels":"needs the sun data"],
   ["Array for summer only",isFinite(arrBest)?f(arrBest,1)+" kW":"—"]])+
   (p.peak>2400?'<p class="note warn">More than 2,400 W at once is beyond one MultiPlus-II 48/3000: stagger the big loads.</p>':'')+
   '<p class="note">Fridges and freezers cycle: they count at about 40% of their running watts over a day. Pumps and motors take 3 to 5 times their running watts for a second at start-up.</p>';}
on(["ld-days","ld-dod","ld-v","ld-site"],drawLoad);

/* ---------- solar ---------- */
const MON=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],DAYS=[31,28,31,30,31,30,31,31,30,31,30,31];
function drawSolar(){const s=SUN[ssite.value],kw=num("s-kw"),use=num("s-use");
  if(!s){$("#s-out").innerHTML='<p class="note">The PVWatts data for the properties is not on the library yet.</p>';$("#s-tbl").innerHTML="";return;}
  const yr=s.ac.reduce((a,b)=>a+b,0)*kw;
  $("#s-tbl").innerHTML=MON.map((m,i)=>{const mo=s.ac[i]*kw,d=mo/DAYS[i],ok=d>=use;return `<tr><td>${m}</td><td class="n">${f(s.sr[i],1)}</td><td class="n">${f(mo,0)}</td><td class="n">${f(d,1)}</td><td class="n ${ok?"okc":"warn"}">${use?f(100*d/use,0)+"%":""}</td></tr>`;}).join("");
  const worst=Math.min(...s.ac.map((x,i)=>x*kw/DAYS[i])),wi=s.ac.map((x,i)=>x/DAYS[i]).indexOf(Math.min(...s.ac.map((x,i)=>x/DAYS[i])));
  $("#s-out").innerHTML=big(f(yr,0),"kWh a year")+rows([["Worst month",MON[wi]+": "+f(worst,1)+" kWh a day"],["Best day of a month, averaged",f(Math.max(...s.ac.map((x,i)=>x*kw/DAYS[i])),1)+" kWh"],
   ["Array for "+f(use,1)+" kWh a day in "+MON[wi],f(use*kw/worst,1)+" kW"]]);}
on(["s-site","s-kw","s-use"],drawSolar);

/* ---------- generator & Ohm ---------- */
function genFuel(rated,full,load){const frac=Math.min(1,Math.max(0,load/rated));return full*(0.33+0.67*frac);}
function drawGen(){const gph=genFuel(num("g-kw"),num("g-full"),num("g-load")),tank=num("g-tank"),hrs=num("g-hrs"),days=num("g-days");
  $("#g-out").innerHTML=big(f(tank/gph,1),"hours on a tank")+rows([["Fuel per hour at this load",f(gph,2)+" gal"],["Fuel per day ("+f(hrs,0)+" h)",f(gph*hrs,1)+" gal"],
   ["Fuel for "+f(days,0)+" days",f(gph*hrs*days,0)+" gal"],["Load",f(100*num("g-load")/num("g-kw"),0)+"% of rated"]])+
   '<p class="note">Running a generator to charge the battery bank at full charger current, then shutting it off, uses far less fuel than running it all day at light load.</p>';}
on(["g-kw","g-full","g-load","g-tank","g-hrs","g-days"],drawGen);
let ohmOrder=[];["o-v","o-a","o-r","o-w"].forEach(id=>$("#"+id).addEventListener("input",()=>{ohmOrder=ohmOrder.filter(x=>x!==id);if($("#"+id).value!=="")ohmOrder.push(id);drawOhm();}));
function ohm(k){let{V,I,R,P}=k;
  if(V!=null&&I!=null){R=V/I;P=V*I;}else if(V!=null&&R!=null){I=V/R;P=V*I;}else if(V!=null&&P!=null){I=P/V;R=V/I;}
  else if(I!=null&&R!=null){V=I*R;P=V*I;}else if(I!=null&&P!=null){V=P/I;R=V/I;}else if(R!=null&&P!=null){V=Math.sqrt(P*R);I=V/R;}return{V,I,R,P};}
function drawOhm(){const ids=ohmOrder.length>=2?ohmOrder.slice(-2):["o-v","o-w"].filter(id=>$("#"+id).value!=="");
  const k={};const map={"o-v":"V","o-a":"I","o-r":"R","o-w":"P"};ids.forEach(id=>{const v=num(id);if(isFinite(v))k[map[id]]=v;});
  if(Object.keys(k).length<2){$("#o-out").innerHTML='<p class="note">Fill in two of the four.</p>';return;}
  const r=ohm(k);$("#o-out").innerHTML=rows([["Volts",f(r.V,3)],["Amps",f(r.I,3)],["Ohms",f(r.R,4)],["Watts",f(r.P,2)]]);}
ldRender();drawBat();drawSoc();drawLoad();drawSolar();drawGen();drawOhm();
window.__alx={runtime,lfpSoc,plan,genFuel,ohm};
'''.replace("__SUN__", json.dumps(SUN))

footer = '''<p>Battery runtime counts inverter losses; DC loads on the battery directly skip them. The LiFePO4 voltage table is a typical resting curve (Manufacturers publish near-identical ones). Solar output: NREL PVWatts v8, typical meteorological year, 14% losses (wiring, soiling, inverter, temperature). These are planning figures: the Cerbo GX's history is the real record of what the system does.</p>
<p>The solar and battery manuals are on the Power shelf.</p>'''

script = script.replace("@@SITE_B@@", json.dumps(_S.HOME_B[0]))     # the second place is chosen first
page("pages/power.html", "Power calculators",
     "Battery runtime and charge, planning loads against battery and solar, solar output at each property, generator fuel and Ohm's law.",
     [("bat", "Battery"), ("load", "Load planner"), ("solar", "Solar by month"), ("gen", "Generator & Ohm")],
     sections, script, footer, "alx-power")
print("power ok", list(SUN))
