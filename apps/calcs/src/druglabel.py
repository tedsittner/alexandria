"""Drug label dose helper: find a drug in the DailyMed labels, read the label's own dosing text, tap the line that
applies, and do the weight-based arithmetic. Data from dm-dose-index.py (calcs/dm/)."""
from shell import page

SEC = {
"find": '''
<h2>Drug label dose helper</h2>
<p class="sub">Find the drug, read what its own label says about dosing, and tap the dose that applies: the numbers go into the calculator below the label. It shows the label and does the arithmetic. It does not choose a dose: the indication, route, age, kidney function and the product in your hand decide which line of the label applies.</p>
<div class="two">
 <label for="lb-w">Weight<input id="lb-w" type="number" inputmode="decimal" min="0" step="0.1" value=""></label>
 <div><span class="flabel">Weight in</span><div class="chips" id="lb-wu"><button type="button" data-u="lb" aria-pressed="true">lb</button><button type="button" data-u="kg">kg</button></div></div>
</div>
<label for="lb-q">Drug name (brand or generic)<input id="lb-q" type="search" autocomplete="off" placeholder="e.g. amoxicillin, children's motrin, ketamine, enrofloxacin"></label>
<div class="chips" id="lb-cat"><button type="button" data-c="" aria-pressed="true">All labels</button><button type="button" data-c="R">Prescription</button><button type="button" data-c="O">Over the counter</button><button type="button" data-c="V">Veterinary</button></div>
<label class="chk"><input type="checkbox" id="lb-kg"> Only labels whose dosing mentions a dose per kg</label>
<div id="lb-status" class="note">Loading the drug list…</div>
<div id="lb-res" class="lbres"></div>
<div id="lb-label" hidden>
 <div class="lbhead"><div><h3 id="lb-name"></h3><p class="note" id="lb-meta"></p></div><a class="mini" id="lb-full" target="_blank" rel="noopener">Full label &rarr;</a></div>
 <div id="lb-forms" class="chips"></div>
 <div id="lb-box" class="lbbox" hidden></div>
 <p class="note">Tap a highlighted dose, maximum, interval or concentration to put it in the calculator. <span class="hl kg">per kg</span> <span class="hl max">maximum</span> <span class="hl iv">interval</span> <span class="hl cc">concentration</span></p>
 <div id="lb-da" class="lbtext"></div>
 <details class="ref" id="lb-pedw"><summary>Pediatric use</summary><div id="lb-ped" class="lbtext"></div></details>
</div>
<h2 id="lb-calc-h">Calculator</h2>
<div class="two">
 <label for="lb-d">Dose per kg<input id="lb-d" type="number" inputmode="decimal" min="0" step="any"></label>
 <label for="lb-d2">Top of the range (if the label gives one)<input id="lb-d2" type="number" inputmode="decimal" min="0" step="any"></label>
 <label for="lb-du">Unit<select id="lb-du"><option>mg</option><option>mcg</option><option>g</option><option>units</option><option>mEq</option><option>mmol</option><option>mL</option></select></label>
 <label for="lb-per">The label's dose is<select id="lb-per"><option value="dose">per dose</option><option value="day">per day, divided</option></select></label>
 <label for="lb-n" id="l-lb-n">Doses per day<input id="lb-n" type="number" inputmode="numeric" min="1" step="1" value=""></label>
 <label for="lb-mx">Maximum single dose (if stated)<input id="lb-mx" type="number" inputmode="decimal" min="0" step="any"></label>
 <label for="lb-mxd">Maximum per day (if stated)<input id="lb-mxd" type="number" inputmode="decimal" min="0" step="any"></label>
 <label for="lb-ca">Concentration: amount<input id="lb-ca" type="number" inputmode="decimal" min="0" step="any"></label>
 <label for="lb-cv">… in this many mL<input id="lb-cv" type="number" inputmode="decimal" min="0" step="any"></label>
</div>
<div class="out" id="lb-out"></div>
''',
}

JS = r'''
const CATN={R:"Prescription",O:"Over the counter",V:"Veterinary"};
let IDX=null,ROWS=[],KEYS=[],BOOK="",cur=null,wu="lb",cat="";
async function gz(url){const r=await fetch(url,{cache:"no-cache"});if(!r.ok)throw new Error(url+" "+r.status);
  const b=new Uint8Array(await r.arrayBuffer());
  if(b[0]===0x1f&&b[1]===0x8b){if(!window.DecompressionStream)throw new Error("this browser can't unpack the drug list");
    return JSON.parse(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text());}
  return JSON.parse(new TextDecoder().decode(b));}
const norm=s=>(s||"").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g,"").replace(/[^a-z0-9]+/g," ").trim();
function search(q,c,onlyKg){const w=norm(q).split(" ").filter(Boolean);if(!w.length)return[];const out=[];
  for(let i=0;i<ROWS.length;i++){const r=ROWS[i];if(c&&r[4]!==c)continue;if(onlyKg&&!r[7])continue;const k=KEYS[i];
    let ok=true;for(const x of w)if(k.indexOf(x)<0){ok=false;break;}if(ok)out.push(r);}
  const first=w[0];out.sort((a,b)=>{const sa=norm(a[1]).startsWith(first)||norm(a[2]).startsWith(first),sb=norm(b[1]).startsWith(first)||norm(b[2]).startsWith(first);
    return (sb-sa)||(b[7]-a[7])||a[1].localeCompare(b[1])||(b[6]||"").localeCompare(a[6]||"");});return out;}
function d8(s){return s&&s.length===8?s.slice(0,4)+"-"+s.slice(4,6)+"-"+s.slice(6):"";}
function drawRes(){const q=$("#lb-q").value,hits=IDX?search(q,cat,$("#lb-kg").checked):[];
  if(!IDX)return;if(!norm(q)){$("#lb-res").innerHTML="";$("#lb-status").textContent=IDX.count.toLocaleString()+" labels (DailyMed, built "+IDX.built+"). Type a name.";return;}
  $("#lb-status").textContent=hits.length?hits.length.toLocaleString()+(hits.length===1?" label":" labels")+(hits.length>80?" (first 80; add a word such as the form or maker to narrow it)":""):"No label with those words in its name.";
  $("#lb-res").innerHTML=hits.slice(0,80).map(r=>`<button type="button" class="lbrow" data-id="${r[0]}"><b>${esc(r[1])}</b>${r[2]?' <span class="g">'+esc(r[2])+'</span>':''}<span class="m">${esc(r[5]||"")}</span><span class="m">${esc(r[3])} · ${d8(r[6])} · ${CATN[r[4]]||""}${r[7]?' · <i class="kgb">per-kg dosing</i>':''}</span></button>`).join("");
  document.querySelectorAll(".lbrow").forEach(b=>b.onclick=()=>openLabel(b.dataset.id));}
/* ---- the dose phrases in the label's own text ---- */
const NUM="(\\d+(?:,\\d{3})*(?:\\.\\d+)?|\\.\\d+)",UNIT="(mg|mcg|µg|micrograms?|milligrams?|grams?|g|units?|IU|mEq|mmol|mL)";
const UNC="(?:mg|mcg|µg|micrograms?|milligrams?|grams?|g|units?|IU|mEq|mmol|mL)";
const RX=[
 ["kg",new RegExp(NUM+"(?:\\s*(?:"+UNC+"\\s*(?:\\/|per)\\s*(?:kg|kilogram)\\s*)?(?:to|-|–|or)\\s*"+NUM+")?\\s*"+UNIT+"\\s*(?:\\/|per)\\s*(?:kg|kilogram|m2|m²)(?:\\s*(?:of body weight|body weight|BW))?(?:\\s*(?:\\/|per)\\s*(day|d|24\\s*h(?:ours?)?|dose|min(?:ute)?|h(?:ou)?r|hour))?(?:\\s+(once daily|twice daily|three times daily|four times daily|daily|a day|per day))?","gi")],
 ["lb",new RegExp(NUM+"(?:\\s*(?:to|-|–)\\s*"+NUM+")?\\s*"+UNIT+"\\s*(?:\\/|per|for\\s+each|for\\s+every|each)\\s*(?:"+NUM+"\\s*)?(?:lbs?|pounds?)\\b(?:\\s*(?:of\\s+)?(?:body\\s*weight|BW))?(?:\\s*(?:\\/|per)\\s*(day|dose))?","gi")],
 ["max",new RegExp("(?:not\\s+(?:to\\s+)?exceed|maximum(?:\\s+(?:single|daily|total))?(?:\\s+dose)?(?:\\s+(?:of|is))?|max(?:\\.|imum)?\\s+(?:single\\s+|daily\\s+)?dose(?:\\s+(?:of|is))?|up\\s+to\\s+a\\s+maximum\\s+of)\\s*:?\\s*"+NUM+"\\s*"+UNIT+"(?:\\s*(?:\\/|per|in\\s+(?:any|a)\\s*)\\s*(day|24\\s*h(?:ours?)?|dose))?","gi")],
 ["iv",/every\s+(\d+(?:\.\d+)?)(?:\s*(?:to|-|–)\s*(\d+(?:\.\d+)?))?\s*hours?|\bq\s?(\d+)\s?h\b|\b(once|twice|three times|four times)\s+(?:a\s+)?(?:daily|day)\b/gi],
 ["cc",new RegExp(NUM+"\\s*"+UNIT+"\\s*(?:\\/|per|in)\\s*(?:(\\d+(?:\\.\\d+)?)\\s*)?mL\\b","gi")]];
function unitOf(u){u=(u||"").toLowerCase();if(/^(mcg|µg|microgram)/.test(u))return"mcg";if(/^(mg|milligram)/.test(u))return"mg";if(/^(g|gram)/.test(u))return"g";
  if(/^(units?|iu)$/.test(u))return"units";if(u==="meq")return"mEq";if(u==="mmol")return"mmol";if(u==="ml")return"mL";return u;}
const n2=s=>parseFloat(String(s).replace(/,/g,""));
function hitsIn(text){const found=[];for(const [kind,re] of RX){re.lastIndex=0;let m;while((m=re.exec(text))){found.push({kind,i:m.index,j:m.index+m[0].length,m});}}
  found.sort((a,b)=>a.i-b.i||(b.j-b.i)-(a.j-a.i));const keep=[];let end=-1;for(const h of found){if(h.i>=end){keep.push(h);end=h.j;}}return keep;}
function dataFor(h){const m=h.m;if(h.kind==="kg"){const t=(m[5]||"").toLowerCase(),times={once:1,twice:2,three:3,four:4}[t.split(" ")[0]];
    const per=/day|^d$|24/i.test(m[4]||"")||(!times&&/day|daily/.test(t))?"day":"dose";
    return{lo:n2(m[1]),hi:m[2]?n2(m[2]):"",u:unitOf(m[3]),per,n:times||"",m2:/m2|m²/i.test(m[0]),rate:/^(min|minute|h|hr|hour)$/i.test(m[4]||"")};}
  if(h.kind==="lb"){const k=2.20462262/(m[4]?n2(m[4]):1),r=x=>+(x*k).toPrecision(6);
    return{lo:r(n2(m[1])),hi:m[2]?r(n2(m[2])):"",u:unitOf(m[3]),per:/day/i.test(m[5]||"")?"day":"dose",n:"",m2:false,from:m[0]};}
  if(h.kind==="max")return{v:n2(m[1]),u:unitOf(m[2]),day:/day|24|daily/i.test(m[0])};
  if(h.kind==="iv"){if(m[1])return{n:Math.max(1,Math.round(24/n2(m[2]||m[1])))};if(m[3])return{n:Math.round(24/n2(m[3]))};
    return{n:{once:1,twice:2,"three times":3,"four times":4}[m[4].toLowerCase()]};}
  return{a:n2(m[1]),u:unitOf(m[2]),v:m[3]?n2(m[3]):1};}
function mark(root){const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),nodes=[];let n;while((n=walk.nextNode()))nodes.push(n);
  for(const t of nodes){const hs=hitsIn(t.nodeValue);if(!hs.length)continue;const frag=document.createDocumentFragment();let p=0;
    for(const h of hs){frag.append(t.nodeValue.slice(p,h.i));const b=document.createElement("button");b.type="button";b.className="hl "+h.kind;b.textContent=t.nodeValue.slice(h.i,h.j);
      b.dataset.v=JSON.stringify(dataFor(h));frag.append(b);p=h.j;}
    frag.append(t.nodeValue.slice(p));t.parentNode.replaceChild(frag,t);}
  root.querySelectorAll("button.hl").forEach(b=>b.onclick=()=>use(b));}
function use(b){const d=JSON.parse(b.dataset.v),k=b.classList;
  if(k.contains("kg")||k.contains("lb")){["lb-mx","lb-mxd","lb-n"].forEach(x=>$("#"+x).value="");   // a maximum or interval belongs to its own line of the label
    $("#lb-d").value=d.lo;$("#lb-d2").value=d.hi;$("#lb-du").value=["mg","mcg","g","units","mEq","mmol","mL"].includes(d.u)?d.u:"mg";$("#lb-per").value=d.per;if(d.n)$("#lb-n").value=d.n;
    if(d.m2)$("#lb-out").dataset.m2="1";else delete $("#lb-out").dataset.m2;
    if(d.rate)$("#lb-out").dataset.rate="1";else delete $("#lb-out").dataset.rate;delete $("#lb-out").dataset.mxu;
    if(d.from)$("#lb-out").dataset.from=d.from;else delete $("#lb-out").dataset.from;}
  if(k.contains("max")){const v=conv(d.v,d.u,$("#lb-du").value);$(d.day?"#lb-mxd":"#lb-mx").value=isFinite(v)?+v.toPrecision(6):d.v;
    $("#lb-out").dataset.mxu=isFinite(v)?"":d.u;}
  if(k.contains("iv")&&d.n){$("#lb-n").value=d.n;}
  if(k.contains("cc")){$("#lb-ca").value=d.a;$("#lb-cv").value=d.v;}
  document.querySelectorAll("button.hl.on").forEach(x=>x.classList.remove("on"));b.classList.add("on");calc();
  $("#lb-calc-h").scrollIntoView({behavior:"smooth",block:"start"});}
async function openLabel(id){const r=ROWS.find(x=>x[0]===id);if(!r)return;cur=r;
  $("#lb-label").hidden=false;$("#lb-name").textContent=r[1]+(r[2]?" ("+r[2]+")":"");$("#lb-meta").textContent=r[3]+" · label of "+d8(r[6])+" · "+(CATN[r[4]]||"");
  $("#lb-full").href="/kiwix/viewer#"+BOOK+"/l/"+id+".html";$("#lb-full").hidden=!BOOK;
  $("#lb-forms").innerHTML=(r[5]||"").split("; ").filter(Boolean).map(s=>`<span class="tag">${esc(s)}</span>`).join("");
  mark($("#lb-forms"));   // a strength such as 250 mg/5 mL can be tapped as the concentration
  $("#lb-da").innerHTML='<p class="note">Loading the label…</p>';$("#lb-box").hidden=true;$("#lb-pedw").hidden=true;
  let sec={};try{const sh=await gz("dm/s/"+id.slice(0,2)+".json.gz");sec=sh[id]||{};}catch(e){$("#lb-da").innerHTML='<p class="note warn">'+esc(e.message)+'</p>';return;}
  if(cur!==r)return;
  if(sec.box){$("#lb-box").innerHTML='<b>Boxed warning</b>'+sec.box;$("#lb-box").hidden=false;}
  $("#lb-da").innerHTML=sec.da||'<p class="note">This label has no Dosage and Administration (or Directions) section. Open the full label.</p>';mark($("#lb-da"));
  if(sec.ped){$("#lb-ped").innerHTML=sec.ped;mark($("#lb-ped"));$("#lb-pedw").hidden=false;}
  ["lb-d","lb-d2","lb-n","lb-mx","lb-mxd","lb-ca","lb-cv"].forEach(x=>$("#"+x).value="");delete $("#lb-out").dataset.m2;delete $("#lb-out").dataset.mxu;delete $("#lb-out").dataset.from;delete $("#lb-out").dataset.rate;calc();
  $("#lb-label").scrollIntoView({behavior:"smooth",block:"start"});}
/* ---- arithmetic ---- */
const TOMG={mcg:0.001,mg:1,g:1000};
function conv(v,from,to){if(from===to)return v;if(TOMG[from]&&TOMG[to])return v*TOMG[from]/TOMG[to];return NaN;}
function doseMath(kg,d,d2,per,n,mx,mxd,unit,ca,cv,cu){
  const res=[];for(const x of [d,d2]){if(!(x>0))continue;const day=per==="day"?kg*x:(n>0?kg*x*n:NaN),one=per==="day"?(n>0?kg*x/n:NaN):kg*x;
    let oneC=one,dayC=day,capped=[];if(mx>0&&oneC>mx){oneC=mx;capped.push("single");}if(mxd>0&&isFinite(dayC)&&dayC>mxd){dayC=mxd;if(n>0&&oneC>mxd/n)oneC=mxd/n;capped.push("daily");}
    const conc=ca>0&&cv>0?ca/cv:NaN,ml=isFinite(oneC)&&conc>0?conv(oneC,unit,cu||unit)/conc:NaN;
    res.push({perkg:x,one,day,oneC,dayC,ml,capped});}
  return res;}
function calc(){const w=num("lb-w"),kg=wu==="lb"?w*0.45359237:w,unit=$("#lb-du").value,per=$("#lb-per").value;
  $("#l-lb-n").querySelector("input").placeholder=per==="day"?"required":"for the daily total";
  const r=doseMath(kg,num("lb-d"),num("lb-d2"),per,num("lb-n"),num("lb-mx"),num("lb-mxd"),unit,num("lb-ca"),num("lb-cv"),unit);
  if($("#lb-out").dataset.rate){$("#lb-out").innerHTML='<p class="note warn">The dose you chose is an infusion rate (per kg per minute or per hour), not a dose. Use the IV drip calculator on the Fire and EMS page for rates.</p>';return;}
  if($("#lb-out").dataset.m2){$("#lb-out").innerHTML='<p class="note warn">The dose you chose is per square metre of body surface area (mg/m²), not per kg, so this calculator does not work it out. Body surface area needs height as well as weight.</p>';return;}
  if(!(kg>0)){$("#lb-out").innerHTML='<p class="note">Enter the weight.</p>';return;}
  if(!r.length){$("#lb-out").innerHTML=rows([["Weight",f(kg,1)+" kg = "+f(kg/0.45359237,1)+" lb"]])+'<p class="note">Tap a dose in the label, or type the dose per kg.</p>';return;}
  const a=r[0],b=r[1],rng=(x,y,d)=>b?f(x,d)+" to "+f(y,d):f(x,d),cap=a.capped.length||(b&&b.capped.length);
  let html=big(rng(a.oneC,b?b.oneC:0,unit==="mcg"?0:1),unit+" per dose")+rows([
    ["Weight",f(kg,1)+" kg"],["Label dose",rng(a.perkg,b?b.perkg:0,3)+" "+unit+"/kg "+(per==="day"?"per day":"per dose")],
    ["Doses per day",num("lb-n")>0?f(num("lb-n"),0):(per==="day"?"enter it":"—")],
    ["Per day",isFinite(a.dayC)?rng(a.dayC,b?b.dayC:0,1)+" "+unit:"—"],
    ["Label maximum",[num("lb-mx")>0?f(num("lb-mx"),2)+" "+unit+" per dose":"",num("lb-mxd")>0?f(num("lb-mxd"),2)+" "+unit+" per day":""].filter(Boolean).join(", ")||"none entered"],
    ["Volume per dose",unit==="mL"?rng(a.oneC,b?b.oneC:0,2)+" mL":isFinite(a.ml)?rng(a.ml,b?b.ml:0,2)+" mL":(num("lb-ca")>0&&num("lb-cv")>0?"—":"enter the concentration")]]);
  if(cap)html+='<p class="note warn">The weight-based amount ('+rng(a.one,b?b.one:0,1)+' '+unit+' per dose) is above the maximum entered, so the maximum is shown. The label\'s maximum applies.</p>';
  if($("#lb-out").dataset.mxu)html+='<p class="note warn">The maximum you tapped is in '+esc($("#lb-out").dataset.mxu)+', which does not convert to '+unit+': check it by hand.</p>';
  if($("#lb-out").dataset.from)html+='<p class="note">The label gives this per pound ("'+esc($("#lb-out").dataset.from)+'"); it is shown here converted to per kg.</p>';
  html+='<p class="note">Check it against the label: the right line for the indication and route, the patient\'s age, and the exact product and concentration in your hand. Measure with a syringe or the device that comes with the medicine.</p>';
  $("#lb-out").innerHTML=html;}
chips("#lb-wu",()=>{});document.querySelectorAll("#lb-wu button").forEach(b=>b.addEventListener("click",()=>{wu=b.dataset.u;calc();}));
document.querySelectorAll("#lb-cat button").forEach(b=>b.addEventListener("click",()=>{cat=b.dataset.c;document.querySelectorAll("#lb-cat button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));drawRes();}));
let tq;$("#lb-q").addEventListener("input",()=>{clearTimeout(tq);tq=setTimeout(drawRes,150);});$("#lb-kg").addEventListener("change",drawRes);
on(["lb-w","lb-d","lb-d2","lb-n","lb-mx","lb-mxd","lb-ca","lb-cv"],calc);["lb-du","lb-per"].forEach(x=>$("#"+x).addEventListener("change",calc));
gz("dm/index.json.gz").then(d=>{IDX=d;ROWS=d.rows;BOOK=d.book||"";KEYS=ROWS.map(r=>norm(r[1]+" "+r[2]+" "+r[3]));drawRes();calc();})
  .catch(e=>{$("#lb-status").innerHTML='<span class="warn">The drug list could not be loaded ('+esc(e.message)+'). It is built by dm-dose-index.py on the workbench.</span>';});
calc();
window.__alx={hitsIn,dataFor,doseMath,conv,search:(q,c,k)=>search(q,c,k)};
'''

CSS = """<style>
.lbres{display:grid;gap:6px;margin:8px 0 14px;max-height:420px;overflow:auto}
.lbrow{text-align:left;font:inherit;padding:9px 11px;border:1px solid var(--line);border-radius:6px;background:transparent;color:var(--ink);cursor:pointer;display:grid;gap:2px}
.lbrow .g{color:var(--muted)}.lbrow .m{font-size:.82rem;color:var(--muted)}.kgb{font-style:normal;color:var(--tape)}
.lbhead{display:flex;gap:10px;justify-content:space-between;align-items:flex-start;margin-top:10px}
.lbhead h3{margin:0;font-size:1.1rem}a.mini{text-decoration:none;white-space:nowrap}
.tag{display:inline-block;font-size:.8rem;padding:4px 8px;border:1px solid var(--line);border-radius:4px;color:var(--muted);margin:2px 4px 2px 0}
.lbbox{border:2px solid #c0392b;border-radius:6px;padding:8px 12px;margin:10px 0;font-size:.9rem}
.lbtext{font-size:.92rem;line-height:1.5;border-left:3px solid var(--line);padding-left:12px;margin:8px 0;overflow-x:auto}
.lbtext h4,.lbtext h5,.lbtext h6{margin:12px 0 4px;font-size:.95rem}.lbtext p{margin:6px 0}
.lbtext table{border-collapse:collapse;font-size:.85rem;margin:8px 0}.lbtext td,.lbtext th{border:1px solid var(--line);padding:4px 6px;vertical-align:top}
.hl{font:inherit;padding:0 3px;border-radius:3px;border:1px solid;cursor:pointer;background:transparent;color:inherit}
span.hl{cursor:default;font-size:.8rem}
.hl.kg,.hl.lb{border-color:#2e86de;background:rgba(46,134,222,.12)}.hl.max{border-color:#c0392b;background:rgba(192,57,43,.10)}
.hl.iv{border-color:#8e44ad;background:rgba(142,68,173,.10)}.hl.cc{border-color:#27ae60;background:rgba(39,174,96,.10)}
.hl.on{outline:2px solid var(--tape)}
.flabel{display:block;font-size:.85rem;color:var(--muted);margin-bottom:6px}
</style>"""

FOOTER = '''<p>Labels: US FDA Structured Product Labels as published by the National Library of Medicine's DailyMed (prescription, over-the-counter and veterinary), extracted by dm-dose-index.py with the label's own wording. The page highlights doses it recognizes in the text but does not judge which applies; a dose it misses can still be typed in. The full label opens in the DailyMed book on the Medical shelf.</p>'''

if __name__ == "__main__":
    import shell
    shell.EXTRA_CSS = shell.EXTRA_CSS + CSS
    page("pages/druglabel.html", "Drug label dose helper",
         "Find a drug's label, read its dosing in the label's own words, and work out a weight-based dose from the line you choose.",
         [("find", "Label & dose")], SEC, JS, FOOTER, "alx-druglabel")
    print("druglabel ok")
