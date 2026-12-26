import json
from shell import page
from otc import OTC

HOSES = '<option value="24">1½-inch</option><option value="15.5" selected>1¾-inch</option><option value="8">2-inch</option><option value="2">2½-inch</option><option value="0.8">3-inch</option><option value="0.2">4-inch</option><option value="0.08">5-inch</option>'
TIPS = "".join('<option value="%s"%s>%s-inch tip</option>' % (v, " selected" if v == "0.9375" else "", t) for v, t in
               [("0.875", "⅞"), ("0.9375", "15/16"), ("1", "1"), ("1.125", "1⅛"), ("1.25", "1¼"), ("1.375", "1⅜"), ("1.5", "1½"), ("1.75", "1¾"), ("2", "2")])

sections = {

"otc": '''
<h2>Over-the-counter medicines: what the label says</h2>
<p class="sub">Each product's dosing exactly as its label states, checked against the label in DailyMed on 1 November 2026. Store brands of the same strength usually carry the same chart, but <b>read the label on the bottle in your hand</b>: strengths differ, and infant drops are stronger than children's liquid.</p>
<div class="grid">
 <label for="ot-p">Product<select id="ot-p"></select></label>
 <label for="ot-w">Weight (leave blank if unknown)<input id="ot-w" type="number" inputmode="decimal" min="0" step="0.5" value=""></label>
 <label for="ot-wu">Unit<select id="ot-wu"><option value="lb" selected>lb</option><option value="kg">kg</option></select></label>
 <label for="ot-y">Age: years<input id="ot-y" type="number" inputmode="numeric" min="0" step="1" value=""></label>
 <label for="ot-m">and months<input id="ot-m" type="number" inputmode="numeric" min="0" max="11" step="1" value=""></label>
</div>
<div class="out" id="ot-out"></div>
<div class="tbl"><table><thead><tr><th>On the label</th><th>Dose</th></tr></thead><tbody id="ot-tbl"></tbody></table></div>
<div id="ot-more"></div>
''',
"pump": '''
<h2>Pump discharge pressure</h2>
<p class="sub">For one attack line made of up to three hose sizes. Fog nozzles: enter the flow. Smooth bore: pick the tip and the flow is worked out.</p>
<div class="chips" id="pd-type"><button type="button" data-k="fog" aria-pressed="true">Fog nozzle</button><button type="button" data-k="sb">Smooth bore</button></div>
<div class="grid">
 <label for="pd-np" id="l-pd-np">Nozzle pressure<select id="pd-np"><option value="100" selected>100 psi · standard fog</option><option value="75">75 psi · low-pressure fog</option><option value="50">50 psi · low-pressure fog</option></select></label>
 <label for="pd-gpm" id="l-pd-gpm">Flow (gpm)<input id="pd-gpm" type="number" inputmode="numeric" min="0" step="5" value="150"></label>
 <label for="pd-tip" id="l-pd-tip" hidden>Smooth-bore tip<select id="pd-tip">''' + TIPS + '''</select></label>
 <label for="pd-sbnp" id="l-pd-sbnp" hidden>Nozzle pressure<select id="pd-sbnp"><option value="50" selected>50 psi · handline</option><option value="80">80 psi · master stream</option></select></label>
</div>
<div class="grid">
 <label for="pd-h1">Hose 1<select id="pd-h1">''' + HOSES + '''</select></label><label for="pd-l1">Length (ft)<input id="pd-l1" type="number" inputmode="numeric" min="0" step="50" value="200"></label>
 <label for="pd-h2">Hose 2<select id="pd-h2">''' + HOSES.replace(' selected', '').replace('value="2">', 'value="2" selected>') + '''</select></label><label for="pd-l2">Length (ft)<input id="pd-l2" type="number" inputmode="numeric" min="0" step="50" value="0"></label>
 <label for="pd-h3">Hose 3<select id="pd-h3">''' + HOSES.replace(' selected', '').replace('value="0.8">', 'value="0.8" selected>') + '''</select></label><label for="pd-l3">Length (ft)<input id="pd-l3" type="number" inputmode="numeric" min="0" step="50" value="0"></label>
 <label for="pd-el">Elevation (feet, + uphill)<input id="pd-el" type="number" inputmode="numeric" step="5" value="0"></label>
 <label for="pd-fl">or floors above the pump<input id="pd-fl" type="number" inputmode="numeric" step="1" value="0"></label>
 <label for="pd-app">Appliances<select id="pd-app"><option value="0" selected>none</option><option value="10">wye or siamese (10 psi)</option><option value="25">standpipe system (25 psi)</option><option value="25">master stream device (25 psi)</option></select></label>
</div>
<div class="out" id="pd-out"></div>
<h2>Nozzle flow and reaction</h2>
<div class="grid">
 <label for="nz-tip">Smooth-bore tip<select id="nz-tip">''' + TIPS + '''</select></label>
 <label for="nz-np">Nozzle pressure (psi)<input id="nz-np" type="number" inputmode="numeric" min="0" step="5" value="50"></label>
 <label for="nz-fog">Fog nozzle flow (gpm)<input id="nz-fog" type="number" inputmode="numeric" min="0" step="5" value="150"></label>
 <label for="nz-fnp">Fog nozzle pressure (psi)<input id="nz-fnp" type="number" inputmode="numeric" min="0" step="5" value="100"></label>
</div>
<div class="out" id="nz-out"></div>
''',
"water": '''
<h2>Needed fire flow</h2>
<p class="sub">The National Fire Academy quick formula: area ÷ 3 for a fully involved floor, scaled by how much is burning, plus a quarter for each exposure.</p>
<div class="grid">
 <label for="ff-l">Length (feet)<input id="ff-l" type="number" inputmode="numeric" min="0" step="5" value="50"></label>
 <label for="ff-w">Width (feet)<input id="ff-w" type="number" inputmode="numeric" min="0" step="5" value="30"></label>
 <label for="ff-pct">Involvement (%)<select id="ff-pct"><option>25</option><option selected>50</option><option>75</option><option>100</option></select></label>
 <label for="ff-fl">Floors involved<input id="ff-fl" type="number" inputmode="numeric" min="1" step="1" value="1"></label>
 <label for="ff-ex">Exposures threatened<input id="ff-ex" type="number" inputmode="numeric" min="0" max="4" step="1" value="0"></label>
</div>
<div class="out" id="ff-out"></div>
<h2>Water on hand and tender shuttle</h2>
<p class="sub">How long the water lasts, and how much a shuttle of water tenders can keep flowing (ISO's travel-time formula: 0.65 + 1.7 × one-way miles, in minutes, for the round trip).</p>
<div class="grid">
 <label for="ws-tank">Water on scene (gallons)<input id="ws-tank" type="number" inputmode="numeric" min="0" step="100" value="1000"></label>
 <label for="ws-flow">Flow being used (gpm)<input id="ws-flow" type="number" inputmode="numeric" min="0" step="10" value="150"></label>
 <label for="ws-cap">Tender capacity (gallons)<input id="ws-cap" type="number" inputmode="numeric" min="0" step="100" value="2000"></label>
 <label for="ws-n">Tenders in the shuttle<input id="ws-n" type="number" inputmode="numeric" min="0" step="1" value="2"></label>
 <label for="ws-mi">Distance to the fill site (miles, one way)<input id="ws-mi" type="number" inputmode="decimal" min="0" step="0.5" value="3"></label>
 <label for="ws-fill">Fill rate (gpm)<input id="ws-fill" type="number" inputmode="numeric" min="1" step="50" value="500"></label>
 <label for="ws-dump">Dump rate (gpm)<input id="ws-dump" type="number" inputmode="numeric" min="1" step="50" value="1000"></label>
 <label for="ws-hand">Handling at each end (minutes)<input id="ws-hand" type="number" inputmode="decimal" min="0" step="0.5" value="2"></label>
</div>
<div class="out" id="ws-out"></div>
''',
"burn": '''
<h2>Burn size and fluids</h2>
<p class="sub">Count partial- and full-thickness burns only, not reddened skin. Lund-Browder chart, which corrects for the larger head and smaller legs of children. A quick check: the patient's palm with fingers is about 1%.</p>
<div class="grid">
 <label for="bu-age">Age<select id="bu-age"><option value="0">under 1 year</option><option value="1">1 to 4</option><option value="2">5 to 9</option><option value="3">10 to 14</option><option value="4">15</option><option value="5" selected>adult</option></select></label>
 <label for="bu-kg">Weight<input id="bu-kg" type="number" inputmode="decimal" min="0" step="1" value="80"></label>
 <label for="bu-u">Unit<select id="bu-u"><option value="kg" selected>kg</option><option value="lb">lb</option></select></label>
 <label for="bu-f">Fluid formula<select id="bu-f"><option value="2">2 mL · adult (ABA / ATLS 10th ed)</option><option value="3">3 mL · child (ABA / ATLS)</option><option value="4">4 mL · Parkland, or electrical injury</option></select></label>
 <label for="bu-hrs">Hours since the burn<input id="bu-hrs" type="number" inputmode="decimal" min="0" step="0.5" value="0"></label>
</div>
<div class="tbl"><table><thead><tr><th>Area</th><th>Area's share</th><th>How much of it is burned</th></tr></thead><tbody id="bu-tbl"></tbody></table></div>
<div class="out" id="bu-out"></div>
''',
"meds": '''
<h2>Drug dose arithmetic</h2>
<p class="sub">This does the arithmetic only. Take the dose per kilogram and the maximum from your protocol or the drug's label (DailyMed, on the Medical shelf), and the concentration from the bottle or vial in your hand. To read a label's own dosing and tap a dose into the arithmetic, use the <a href="druglabel.html">drug label dose helper</a>.</p>
<div class="chips" id="dr-mode"><button type="button" data-m="dose" aria-pressed="true">Single dose</button><button type="button" data-m="inf">Infusion</button></div>
<div class="grid">
 <label for="dr-w">Weight<input id="dr-w" type="number" inputmode="decimal" min="0" step="0.5" value="20"></label>
 <label for="dr-wu">Unit<select id="dr-wu"><option value="kg" selected>kg</option><option value="lb">lb</option></select></label>
 <label for="dr-d" id="l-dr-d">Dose from the protocol (mg per kg)<input id="dr-d" type="number" inputmode="decimal" min="0" step="0.01" value=""></label>
 <label for="dr-max" id="l-dr-max">Maximum single dose (mg, if stated)<input id="dr-max" type="number" inputmode="decimal" min="0" step="1" value=""></label>
 <label for="dr-i" id="l-dr-i" hidden>Infusion from the protocol (mcg per kg per minute)<input id="dr-i" type="number" inputmode="decimal" min="0" step="0.1" value=""></label>
 <label for="dr-mg">Concentration: mg …<input id="dr-mg" type="number" inputmode="decimal" min="0" step="any" value=""></label>
 <label for="dr-ml">… in mL<input id="dr-ml" type="number" inputmode="decimal" min="0" step="any" value=""></label>
</div>
<div class="out" id="dr-out"></div>
<h2>IV drip rate</h2>
<div class="grid">
 <label for="iv-ml">Volume (mL)<input id="iv-ml" type="number" inputmode="numeric" min="0" step="50" value="1000"></label>
 <label for="iv-h">Over (hours)<input id="iv-h" type="number" inputmode="decimal" min="0" step="0.25" value="8"></label>
 <label for="iv-df">Drip set<select id="iv-df"><option value="10" selected>10 drops/mL (macro)</option><option value="15">15 drops/mL</option><option value="20">20 drops/mL</option><option value="60">60 drops/mL (micro)</option></select></label>
</div>
<div class="out" id="iv-out"></div>
<h2>Oral rehydration solution</h2>
<p class="sub">The WHO and UNICEF home recipe, and the amounts WHO gives for diarrhea. Use the cleanest water available; boil it if you can.</p>
<div class="grid">
 <label for="or-l">Water (litres)<input id="or-l" type="number" inputmode="decimal" min="0" step="0.5" value="1"></label>
 <label for="or-kg">Patient weight (kg, for the dehydration plan)<input id="or-kg" type="number" inputmode="decimal" min="0" step="1" value="12"></label>
</div>
<div class="out" id="or-out"></div>
''',
"assess": '''
<h2>Glasgow Coma Scale</h2>
<div class="chips" id="gc-kind"><button type="button" data-k="adult" aria-pressed="true">Adult and child</button><button type="button" data-k="infant">Infant (preverbal)</button></div>
<div class="grid">
 <label for="gc-e">Eyes<select id="gc-e"></select></label>
 <label for="gc-v">Verbal<select id="gc-v"></select></label>
 <label for="gc-m">Motor<select id="gc-m"></select></label>
</div>
<div class="out" id="gc-out"></div>
<h2>Heat index and wind chill</h2>
<p class="sub">For rehab, work-rest planning and exposure. The National Weather Service formulas.</p>
<div class="grid">
 <label for="hw-t">Air temperature (°F)<input id="hw-t" type="number" inputmode="decimal" step="1" value="92"></label>
 <label for="hw-rh">Relative humidity (%)<input id="hw-rh" type="number" inputmode="numeric" min="0" max="100" step="5" value="50"></label>
 <label for="hw-w">Wind (mph)<input id="hw-w" type="number" inputmode="numeric" min="0" step="5" value="5"></label>
</div>
<div class="out" id="hw-out"></div>
''',
}

OTCJS = r'''
/* ---------- OTC labels ---------- */
const OTC=__OTCDATA__;
const op=$("#ot-p");OTC.forEach((p,i)=>{const o=document.createElement("option");o.value=i;o.textContent=p.name+" · "+p.strength;op.appendChild(o);});
function otcRow(p,lb,months){
  const byAge=months==null?-1:p.rows.findIndex(r=>months>=r[2]&&(r[3]==null||months<=r[3]));
  const ageStop=byAge>=0&&p.rows[byAge][5]==null;                 // an "ask a doctor" or "do not use" row for this age always applies
  const hasW=p.rows.some(r=>r[0]!=null);
  if(lb!=null&&hasW&&!ageStop){const i=p.rows.findIndex(r=>r[0]!=null&&lb>=r[0]&&lb<=r[1]);return{i,by:"weight",ageRow:byAge};}
  if(byAge>=0)return{i:byAge,by:"age",ageRow:byAge};
  return{i:-1,by:lb!=null&&hasW?"weight":months!=null?"age":"none",ageRow:byAge};}
function drawOtc(){const p=OTC[+op.value],wv=num("ot-w"),lb=isFinite(wv)?wv*($("#ot-wu").value==="kg"?2.20462:1):null;
  const y=num("ot-y"),m=num("ot-m"),months=isFinite(y)||isFinite(m)?(isFinite(y)?y:0)*12+(isFinite(m)?m:0):null,r=otcRow(p,lb,months);
  $("#ot-tbl").innerHTML=p.rows.map((row,i)=>`<tr${i===r.i?' class="pick"':''}><td>${p.rowLabels[i]}</td><td>${esc(row[4])}</td></tr>`).join("");
  let main,extra=[];
  if(r.by==="none")main='<p class="note">Enter a weight or an age to find the row on the label.</p>';
  else if(r.i<0)main=big("Not on this label","")+'<p class="note warn">This '+(r.by==="weight"?"weight":"age")+' is outside the label’s chart. Ask a doctor or pharmacist, or look for the product whose label covers it.</p>';
  else{const row=p.rows[r.i],dose=row[4];main=big(esc(dose),"")+'<p class="note">'+esc(p.rowLabels[r.i])+' (chosen by '+r.by+(r.by==="weight"?", as the label prefers":"")+')</p>';
    if(row[5]!=null&&p.mgPerMl)extra.push(["That is",f(row[5]*p.mgPerMl,1)+" mg"+(p.id.startsWith("cet")&&r.i===1?" (first dose)":"")]);
    if(row[5]!=null&&p.mgPerUnit)extra.push(["That is",f(row[5]*p.mgPerUnit,0)+" mg"]);
    if(r.by==="weight"&&r.ageRow>=0&&r.ageRow!==r.i)extra.push(["By age instead",p.rowLabels[r.ageRow]+": "+p.rows[r.ageRow][4]]);}
  $("#ot-out").innerHTML=main+rows([["Strength",p.strength]].concat(extra))+'<p class="note"><b>Label directions:</b> '+esc(p.how)+(p.device?" "+esc(p.device):"")+'</p>';
  $("#ot-more").innerHTML='<div class="out" style="background:transparent;border-color:var(--line)">'+p.warn.map(w=>'<p class="note">'+esc(w)+'</p>').join("")+
   '<p class="note">Label: '+esc(p.label)+'. <a href="/kiwix/search?books.name=dailymed_en_all_2026-10&pattern='+encodeURIComponent(p.search)+'">Find the full label in the library’s DailyMed</a>.</p></div>';}
on(["ot-p","ot-w","ot-wu","ot-y","ot-m"],drawOtc);
'''.replace('__OTCDATA__', json.dumps(OTC))

script = r'''
/* ---------- pump ---------- */
const FLC=s=>parseFloat(s);
function sbFlow(d,np){return 29.7*d*d*Math.sqrt(np);}
function sbNR(d,np){return 1.57*d*d*np;}
function fogNR(q,np){return 0.0505*q*Math.sqrt(np);}
function frictionLoss(C,gpm,ft){const q=gpm/100;return C*q*q*ft/100;}
let pdk="fog";
document.querySelectorAll("#pd-type button").forEach(b=>b.onclick=()=>{pdk=b.dataset.k;document.querySelectorAll("#pd-type button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));
  $("#l-pd-np").hidden=$("#l-pd-gpm").hidden=pdk!=="fog";$("#l-pd-tip").hidden=$("#l-pd-sbnp").hidden=pdk!=="sb";drawPdp();});
function drawPdp(){const np=pdk==="fog"?num("pd-np"):num("pd-sbnp"),gpm=pdk==="fog"?num("pd-gpm"):sbFlow(num("pd-tip"),np);
  let fl=0,parts=[];[1,2,3].forEach(i=>{const L=num("pd-l"+i)||0;if(L>0){const x=frictionLoss(num("pd-h"+i),gpm,L);fl+=x;parts.push([$("#pd-h"+i).selectedOptions[0].textContent+", "+f(L,0)+" ft",f(x,0)+" psi"]);}});
  const ep=(num("pd-el")||0)*0.5+(num("pd-fl")||0)*5,ap=num("pd-app")||0,pdp=np+fl+ep+ap;
  $("#pd-out").innerHTML=big(f(pdp,0),"psi at the pump")+rows([["Flow",f(gpm,0)+" gpm"],["Nozzle pressure",f(np,0)+" psi"]].concat(parts.map(p=>["Friction: "+p[0],p[1]]),[["Elevation",(ep>=0?"+":"")+f(ep,0)+" psi"],["Appliances",f(ap,0)+" psi"]]))+
   (pdp>250?'<p class="note warn">Over 250 psi: beyond most pumps and the test pressure of attack hose. Shorten the lay or use bigger hose.</p>':'');}
on(["pd-np","pd-gpm","pd-tip","pd-sbnp","pd-h1","pd-l1","pd-h2","pd-l2","pd-h3","pd-l3","pd-el","pd-fl","pd-app"],drawPdp);
function drawNz(){const d=num("nz-tip"),np=num("nz-np"),q=num("nz-fog"),fnp=num("nz-fnp");
  $("#nz-out").innerHTML=rows([["Smooth bore flow",f(sbFlow(d,np),0)+" gpm"],["Smooth bore reaction",f(sbNR(d,np),0)+" lb"],["Fog nozzle reaction",f(fogNR(q,fnp),0)+" lb"]])+
   '<p class="note">One firefighter can hold roughly 60 to 70 lb of reaction for long; above that, add people or brace the line.</p>';}
on(["nz-tip","nz-np","nz-fog","nz-fnp"],drawNz);

/* ---------- water ---------- */
function nff(L,W,pct,floors,ex){const base=L*W/3*pct/100*Math.max(1,floors);return base*(1+0.25*ex);}
function drawFf(){const q=nff(num("ff-l"),num("ff-w"),num("ff-pct"),num("ff-fl"),num("ff-ex")||0);
  const lines=q<=160?"one 1¾-inch line":q<=300?"two 1¾-inch lines or one 2½-inch":q<=600?"two to three 2½-inch lines":"master streams";
  $("#ff-out").innerHTML=big(f(q,0),"gpm needed")+rows([["Fully involved, per floor",f(num("ff-l")*num("ff-w")/3,0)+" gpm"],["Roughly",lines]]);}
on(["ff-l","ff-w","ff-pct","ff-fl","ff-ex"],drawFf);
function shuttle(cap,n,mi,fill,dump,hand){const travel=0.65+1.7*mi,cycle=cap/fill+cap/dump+travel+2*hand;return{cycle,gpm:n*cap*0.9/cycle};}
function drawWs(){const tank=num("ws-tank"),flow=num("ws-flow"),s=shuttle(num("ws-cap"),num("ws-n"),num("ws-mi"),num("ws-fill"),num("ws-dump"),num("ws-hand")||0);
  $("#ws-out").innerHTML=big(f(tank/flow,1),"minutes of water on scene")+rows([["Shuttle can deliver",f(s.gpm,0)+" gpm, sustained"],["Each tender's round trip",f(s.cycle,1)+" min"],
   [s.gpm>=flow?"Shuttle keeps up with "+f(flow,0)+" gpm":"Short by",s.gpm>=flow?"yes":f(flow-s.gpm,0)+" gpm: add a tender or cut the flow"]])+
   '<p class="note">Usable water counted at 90% of tender capacity.</p>';}
on(["ws-tank","ws-flow","ws-cap","ws-n","ws-mi","ws-fill","ws-dump","ws-hand"],drawWs);

/* ---------- burns ---------- */
// Lund-Browder: % of body surface by age band [<1, 1-4, 5-9, 10-14, 15, adult]
const LB=[["Head",[19,17,13,11,9,7]],["Neck",[2,2,2,2,2,2]],["Chest and belly",[13,13,13,13,13,13]],["Back",[13,13,13,13,13,13]],
 ["Right buttock",[2.5,2.5,2.5,2.5,2.5,2.5]],["Left buttock",[2.5,2.5,2.5,2.5,2.5,2.5]],["Genitals",[1,1,1,1,1,1]],
 ["Right upper arm",[4,4,4,4,4,4]],["Left upper arm",[4,4,4,4,4,4]],["Right forearm",[3,3,3,3,3,3]],["Left forearm",[3,3,3,3,3,3]],
 ["Right hand",[2.5,2.5,2.5,2.5,2.5,2.5]],["Left hand",[2.5,2.5,2.5,2.5,2.5,2.5]],
 ["Right thigh",[5.5,6.5,8,8.5,9,9.5]],["Left thigh",[5.5,6.5,8,8.5,9,9.5]],["Right lower leg",[5,5,5.5,6,6.5,7]],["Left lower leg",[5,5,5.5,6,6.5,7]],
 ["Right foot",[3.5,3.5,3.5,3.5,3.5,3.5]],["Left foot",[3.5,3.5,3.5,3.5,3.5,3.5]]];
const BUR=LB.map(()=>0);
function tbsa(age,parts){return LB.reduce((a,[n,v],i)=>a+v[age]*(parts[i]||0)/100,0);}
function buRender(){const age=num("bu-age");$("#bu-tbl").innerHTML=LB.map(([n,v],i)=>`<tr><td>${n}</td><td class="n">${v[age]}%</td><td><select data-i="${i}" aria-label="${n} burned">${[0,25,50,75,100].map(p=>`<option value="${p}"${BUR[i]===p?" selected":""}>${p?p+"%":"—"}</option>`).join("")}</select></td></tr>`).join("");
  document.querySelectorAll("#bu-tbl select").forEach(s=>s.oninput=()=>{BUR[+s.dataset.i]=+s.value;drawBurn();});}
function fluids(kg,pct,ml,hrsSince){const tot=ml*kg*pct,first=tot/2,leftFirst=Math.max(0.5,8-hrsSince);return{tot,first,rate1:first/leftFirst,rate2:first/16};}
function drawBurn(){const age=num("bu-age"),kg=num("bu-kg")*($("#bu-u").value==="lb"?0.45359237:1),pct=tbsa(age,BUR),fl=fluids(kg,pct,num("bu-f"),num("bu-hrs")||0);
  const big3=age<5?10:20;
  $("#bu-out").innerHTML=big(f(pct,1)+"%","of body surface")+rows([["Lactated Ringer's, first 24 h",f(fl.tot,0)+" mL"],["First half, by hour 8 after the burn",f(fl.first,0)+" mL at "+f(fl.rate1,0)+" mL/h"],
    ["Second half, hours 8 to 24",f(fl.first,0)+" mL at "+f(fl.rate2,0)+" mL/h"],["Urine output to aim for",(kg<30?f(kg*1,0)+" mL/h (1 mL/kg)":f(kg*0.5,0)+"–"+f(kg*1,0)+" mL/h (0.5–1 mL/kg)")]])+
    (pct>=big3?'<p class="note warn">'+(age<5?"10%":"20%")+' or more: formal fluid resuscitation and a burn center.</p>':'<p class="note">Below '+(age<5?"10%":"20%")+' most patients can drink; formula fluids are for larger burns.</p>')+
    '<p class="note">Subtract fluid already given. Children under 30 kg also need maintenance fluid with dextrose on top of this. Adjust to urine output, not the formula.</p>';}
on(["bu-kg","bu-u","bu-f","bu-hrs"],drawBurn);$("#bu-age").addEventListener("input",()=>{buRender();drawBurn();});

/* ---------- meds ---------- */
let drm="dose";
document.querySelectorAll("#dr-mode button").forEach(b=>b.onclick=()=>{drm=b.dataset.m;document.querySelectorAll("#dr-mode button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));
  $("#l-dr-d").hidden=$("#l-dr-max").hidden=drm!=="dose";$("#l-dr-i").hidden=drm!=="inf";drawDr();});
function doseCalc(kg,mgkg,max,mg,ml){let d=kg*mgkg,capped=false;if(max>0&&d>max){d=max;capped=true;}const conc=mg/ml;return{mg:d,ml:d/conc,conc,capped};}
function infCalc(kg,mcgkgmin,mg,ml){const conc=mg*1000/ml;return{mcgmin:kg*mcgkgmin,mlh:kg*mcgkgmin*60/conc,conc};}
function drawDr(){const kg=num("dr-w")*($("#dr-wu").value==="lb"?0.45359237:1),mg=num("dr-mg"),ml=num("dr-ml");
  if(drm==="dose"){const d=num("dr-d");if(!(d>0)||!(mg>0)||!(ml>0)){$("#dr-out").innerHTML=rows([["Weight",f(kg,1)+" kg"]])+'<p class="note">Enter the dose per kg from the protocol and the concentration on the label.</p>';return;}
    const r=doseCalc(kg,d,num("dr-max"),mg,ml);
    $("#dr-out").innerHTML=big(f(r.ml,2),"mL")+rows([["Dose",f(r.mg,1)+" mg"+(r.capped?" (the maximum)":"")],["Working",f(kg,1)+" kg × "+f(d,3)+" mg/kg = "+f(kg*d,1)+" mg"],["Concentration",f(r.conc,3)+" mg per mL"],["mL",f(r.mg,1)+" mg ÷ "+f(r.conc,3)+" mg/mL = "+f(r.ml,2)+" mL"]])+
      (r.capped?'<p class="note warn">The weight-based dose was above the maximum you entered, so the maximum is used.</p>':'')+'<p class="note">Read it back against the label before giving it. Measure with a syringe, not a kitchen spoon.</p>';}
  else{const d=num("dr-i");if(!(d>0)||!(mg>0)||!(ml>0)){$("#dr-out").innerHTML='<p class="note">Enter the infusion rate from the protocol and the bag concentration.</p>';return;}
    const r=infCalc(kg,d,mg,ml);$("#dr-out").innerHTML=big(f(r.mlh,1),"mL per hour")+rows([["Dose",f(r.mcgmin,1)+" mcg per minute"],["Bag",f(r.conc,1)+" mcg per mL"],["Working",f(kg,1)+" kg × "+f(d,2)+" × 60 ÷ "+f(r.conc,1)]]);}}
on(["dr-w","dr-wu","dr-d","dr-max","dr-i","dr-mg","dr-ml"],drawDr);
function drip(ml,h,df){return ml*df/(h*60);}
function drawIv(){const g=drip(num("iv-ml"),num("iv-h"),num("iv-df"));
  $("#iv-out").innerHTML=big(f(g,0),"drops per minute")+rows([["mL per hour",f(num("iv-ml")/num("iv-h"),0)],["One drop every",f(60/g,1)+" seconds"],["Drops in 15 seconds",f(g/4,0)]]);}
on(["iv-ml","iv-h","iv-df"],drawIv);
function drawOrs(){const L=num("or-l"),kg=num("or-kg");
  $("#or-out").innerHTML=rows([["Sugar",f(6*L,1)+" level teaspoons ("+f(25*L,0)+" g)"],["Salt",f(0.5*L,2)+" level teaspoon ("+f(2.6*L,1)+" g)"],["Clean water",f(L,1)+" L"]])+
   '<p class="note"><b>No diarrhea-related dehydration (WHO plan A):</b> after each loose stool give 50–100 mL under age 2, 100–200 mL from 2 to 10, and as much as wanted above that.</p>'+
   (kg>0?'<p class="note"><b>Some dehydration (plan B):</b> about '+f(75*kg,0)+' mL (75 mL/kg) over 4 hours, in small frequent sips.</p>':'')+
   '<p class="note">Too much salt is dangerous: measure level spoons. Severe dehydration (lethargy, cannot drink, very sunken eyes) needs IV fluids.</p>';}
on(["or-l","or-kg"],drawOrs);

/* ---------- assessment ---------- */
const GCS={adult:{e:["Opens spontaneously","Opens to voice","Opens to pain","No eye opening"],v:["Oriented","Confused","Inappropriate words","Incomprehensible sounds","No verbal response"],
  m:["Obeys commands","Localizes pain","Withdraws from pain","Abnormal flexion (decorticate)","Extension (decerebrate)","No motor response"]},
 infant:{e:["Opens spontaneously","Opens to voice","Opens to pain","No eye opening"],v:["Coos and babbles","Irritable cry","Cries to pain","Moans to pain","No response"],
  m:["Moves spontaneously and purposefully","Withdraws to touch","Withdraws to pain","Abnormal flexion","Extension","No motor response"]}};
let gk="adult";
function gcRender(){[["e",4],["v",5],["m",6]].forEach(([k,n])=>{const s=$("#gc-"+k),cur=s.value;s.innerHTML=GCS[gk][k].map((t,i)=>`<option value="${n-i}">${n-i} · ${t}</option>`).join("");if(cur)s.value=cur;});}
document.querySelectorAll("#gc-kind button").forEach(b=>b.onclick=()=>{gk=b.dataset.k;document.querySelectorAll("#gc-kind button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));gcRender();drawGcs();});
function drawGcs(){const e=num("gc-e"),v=num("gc-v"),m=num("gc-m"),t=e+v+m;
  $("#gc-out").innerHTML=big(t,"of 15 (E"+e+" V"+v+" M"+m+")")+rows([["Severity",t>=13?"mild (13–15)":t>=9?"moderate (9–12)":"severe (8 or less)"]])+(t<=8?'<p class="note warn">8 or less: protect the airway.</p>':'');}
on(["gc-e","gc-v","gc-m"],drawGcs);
function heatIndex(T,RH){let hi=0.5*(T+61+(T-68)*1.2+RH*0.094);if((hi+T)/2<80)return hi;
  hi=-42.379+2.04901523*T+10.14333127*RH-0.22475541*T*RH-0.00683783*T*T-0.05481717*RH*RH+0.00122874*T*T*RH+0.00085282*T*RH*RH-0.00000199*T*T*RH*RH;
  if(RH<13&&T>=80&&T<=112)hi-=((13-RH)/4)*Math.sqrt((17-Math.abs(T-95))/17);if(RH>85&&T>=80&&T<=87)hi+=((RH-85)/10)*((87-T)/5);return hi;}
function windChill(T,V){if(T>50||V<3)return T;const v=Math.pow(V,0.16);return 35.74+0.6215*T-35.75*v+0.4275*T*v;}
function drawHw(){const T=num("hw-t"),RH=num("hw-rh"),V=num("hw-w");
  if(T>=80){const hi=heatIndex(T,RH),c=hi>=125?"Extreme danger: heat stroke likely":hi>=103?"Danger: heat exhaustion likely, heat stroke possible":hi>=90?"Extreme caution: heat cramps and exhaustion possible":hi>=80?"Caution: fatigue with exertion":"";
    $("#hw-out").innerHTML=big(f(hi,0)+"°F","heat index")+rows([["Category",c]])+'<p class="note">Full sun adds up to 15°F. Heavy gear adds much more.</p>';}
  else if(T<=50){const wc=windChill(T,V),fb=wc<=-48?"5 minutes":wc<=-32?"10 minutes":wc<=-18?"30 minutes":"over 30 minutes";
    $("#hw-out").innerHTML=big(f(wc,0)+"°F","wind chill")+rows([["Frostbite on exposed skin in",fb]]);}
  else $("#hw-out").innerHTML='<p class="note">Heat index applies from 80°F; wind chill at 50°F and below.</p>';}
on(["hw-t","hw-rh","hw-w"],drawHw);

__OTCJS__
buRender();gcRender();drawOtc();drawPdp();drawNz();drawFf();drawWs();drawBurn();drawDr();drawIv();drawOrs();drawGcs();drawHw();
window.__alx={otcRow,OTC,sbFlow,sbNR,fogNR,frictionLoss,nff,shuttle,tbsa,fluids,doseCalc,infCalc,drip,heatIndex,windChill};
'''.replace('__OTCJS__', OTCJS)

footer = '''<p>Sources: IFSTA hydraulics (friction coefficients, 29.7 d²√NP, nozzle reaction 1.57 d²NP and 0.0505 Q√NP); NFA fire-flow formula; ISO tender-shuttle travel time; Lund-Browder chart; ABA and ATLS 10th edition burn fluids (2 mL/kg/% adults, 3 mL/kg/% children, 4 mL/kg/% electrical); WHO oral rehydration guidance; NWS heat index (Rothfusz with NWS adjustments) and 2001 wind chill.</p>
<p>These support judgment and protocols; they do not replace them. Your local EMS protocols come first. Drug labels are in DailyMed on the Medical shelf.</p>'''

page("pages/fire-ems.html", "Fire & EMS calculators",
     "Pump pressure, nozzles, fire flow and water supply; burns and fluids; drug-dose arithmetic, drip rates and oral rehydration; GCS, heat and cold; and over-the-counter medicine labels.",
     [("pump", "Pump & nozzles"), ("water", "Fire flow & water"), ("burn", "Burns"), ("meds", "Doses & fluids"), ("assess", "GCS, heat & cold"), ("otc", "Medicine labels")],
     sections, script, footer, "alx-fireems")
print("fire ok")
