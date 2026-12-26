import json, os
from shell import page

FROST = json.load(open("data/frost.json")) if os.path.exists("data/frost.json") else {}

sections = {
"due": '''
<h2>Due dates</h2>
<p class="sub">Average lengths; individual animals vary by several days either way, and twins come early.</p>
<div class="grid">
 <label for="du-sp">Animal<select id="du-sp"></select></label>
 <label for="du-date">Bred or eggs set on<input id="du-date" type="date"></label>
</div>
<div class="out" id="du-out"></div>
''',
"plant": '''
<h2>Planting calendar</h2>
<p class="sub">Dates worked back and forward from each property's frost dates (NOAA 1991–2020 normals for the nearest weather station). "Last frost" is the date by which there is a 50% chance the spring's last 32°F night has passed; the safe date is 90%.</p>
<div class="grid">
 <label for="pl-site">Property<select id="pl-site"></select></label>
 <label for="pl-lf">Last spring frost (50%)<input id="pl-lf" type="date"></label>
 <label for="pl-ff">First fall frost (50%)<input id="pl-ff" type="date"></label>
</div>
<div class="out" id="pl-out"></div>
<div class="tbl"><table><thead><tr><th>Crop</th><th>Start indoors</th><th>Plant out or sow</th><th>Ready about</th><th>Fits the season?</th></tr></thead><tbody id="pl-tbl"></tbody></table></div>
<p class="note">Western Washington's cool summers slow heat-lovers (tomatoes, peppers, melons): choose short-season varieties. The Columbia Plateau runs hotter and drier, with sharper late frosts. WSU's Vegetable Gardening in Washington State, on the Food & Land shelf, has variety advice for both.</p>
''',
"cure": '''
<h2>Curing meat</h2>
<p class="sub">Equilibrium curing: the salt and Cure #1 are weighed against the meat, so the result cannot end up too salty however long it sits. Use a gram scale.</p>
<div class="grid">
 <label for="cu-w">Meat weight<input id="cu-w" type="number" inputmode="decimal" min="0" step="0.1" value="5"></label>
 <label for="cu-u">Unit<select id="cu-u"><option value="lb" selected>lb</option><option value="kg">kg</option></select></label>
 <label for="cu-salt">Salt (% of meat)<input id="cu-salt" type="number" inputmode="decimal" min="0" max="5" step="0.25" value="2.5"></label>
 <label for="cu-sug">Sugar (% of meat)<input id="cu-sug" type="number" inputmode="decimal" min="0" max="5" step="0.25" value="1"></label>
 <label for="cu-type">Cure<select id="cu-type"><option value="1" selected>Cure #1 (pink salt, 6.25% nitrite): bacon, ham, sausage, anything cooked or smoked</option><option value="2">Cure #2 (nitrite and nitrate): long dry cures such as salami and prosciutto</option></select></label>
</div>
<div class="out" id="cu-out"></div>
<h2>Brine for ferments and pickles</h2>
<div class="chips" id="br-pre"><button type="button" data-br-p="2">2% sauerkraut</button><button type="button" data-br-p="3.5">3.5% cucumber pickles</button><button type="button" data-br-p="5">5% peppers, long ferments</button></div>
<div class="grid">
 <label for="br-w">Water (quarts)<input id="br-w" type="number" inputmode="decimal" min="0" step="0.5" value="2"></label>
 <label for="br-p">Salt strength (% of the water's weight)<input id="br-p" type="number" inputmode="decimal" min="0" step="0.5" value="3.5"></label>
</div>
<div class="out" id="br-out"></div>
<p class="note">Use salt without iodine or anti-caking agents (canning and pickling salt). Spoonfuls of salt vary a lot by brand and grain: weigh it when you can.</p>
''',
"store": '''
<h2>Food storage</h2>
<p class="sub">How much basic storage food a household needs for a number of days, by calories. A plain long-keeping base; add the garden, the freezer and canned goods on top.</p>
<div class="grid">
 <label for="fs-a">Adults<input id="fs-a" type="number" inputmode="numeric" min="0" step="1" value="2"></label>
 <label for="fs-c">Children<input id="fs-c" type="number" inputmode="numeric" min="0" step="1" value="2"></label>
 <label for="fs-d">Days<input id="fs-d" type="number" inputmode="numeric" min="1" step="30" value="90"></label>
 <label for="fs-ka">Calories a day, adult<input id="fs-ka" type="number" inputmode="numeric" min="1000" step="100" value="2400"></label>
 <label for="fs-kc">Calories a day, child<input id="fs-kc" type="number" inputmode="numeric" min="800" step="100" value="1600"></label>
</div>
<div class="out" id="fs-out"></div>
<div class="tbl"><table><thead><tr><th>Food</th><th>Share of calories</th><th>Pounds</th><th>Buckets (5 gal)</th></tr></thead><tbody id="fs-tbl"></tbody></table></div>
<p class="note">Work demands more: hard physical work in the cold can need 3,500 to 4,500 calories a day. Rotate what you store into what you eat.</p>
''',
"stock": '''
<h2>Livestock water and feed</h2>
<p class="sub">Typical daily needs from extension guidance. Water needs roughly double in hot weather and for animals in milk.</p>
<div class="grid">
 <label for="lv-sp">Animal<select id="lv-sp"></select></label>
 <label for="lv-n">How many<input id="lv-n" type="number" inputmode="numeric" min="0" step="1" value="4"></label>
 <label for="lv-bw">Body weight (lb)<input id="lv-bw" type="number" inputmode="numeric" min="0" step="10" value=""></label>
 <label for="lv-hot">Weather<select id="lv-hot"><option value="0">cool</option><option value="1">hot (above 80°F)</option></select></label>
 <label for="lv-days">Days<input id="lv-days" type="number" inputmode="numeric" min="1" step="30" value="180"></label>
 <label for="lv-bale">Hay bale weight (lb)<input id="lv-bale" type="number" inputmode="numeric" min="1" step="5" value="65"></label>
</div>
<div class="out" id="lv-out"></div>
''',
}

script = r'''
const FROST=__FROST__;
/* ---------- due dates ---------- */
const SP=[["Cow",283,"gestation"],["Ewe (sheep)",147,"gestation"],["Doe (goat)",150,"gestation"],["Sow (pig)",114,"gestation"],["Mare (horse)",340,"gestation"],["Jenny (donkey)",365,"gestation"],
 ["Doe (rabbit)",31,"gestation"],["Dog",63,"gestation"],["Cat",65,"gestation"],["Alpaca",345,"gestation"],["Llama",350,"gestation"],
 ["Chicken eggs",21,"incubation"],["Duck eggs",28,"incubation"],["Muscovy duck eggs",35,"incubation"],["Goose eggs",30,"incubation"],["Turkey eggs",28,"incubation"],["Guinea fowl eggs",26,"incubation"],["Coturnix quail eggs",17,"incubation"]];
const ds=$("#du-sp");SP.forEach(([n,d,k],i)=>{const o=document.createElement("option");o.value=i;o.textContent=n+" · "+d+" days";ds.appendChild(o);});
const iso=d=>d.toISOString().slice(0,10),addDays=(d,n)=>new Date(d.getTime()+n*864e5),nice=d=>d.toLocaleDateString("en-US",{weekday:"short",month:"short",day:"numeric",year:"numeric"});
$("#du-date").value=iso(new Date());
function dueDate(dateStr,days){return addDays(new Date(dateStr+"T12:00:00"),days);}
function drawDue(){const[n,d,k]=SP[+ds.value],start=$("#du-date").value;if(!start)return;const due=dueDate(start,d);
  const extra=k==="incubation"?[["Candle to check fertility","day 7: "+nice(dueDate(start,7))],["Stop turning, raise humidity (lockdown)","day "+(d-3)+": "+nice(dueDate(start,d-3))]]
   :[["Watch closely from",nice(dueDate(start,d-7))],["Overdue after",nice(dueDate(start,d+10))]];
  $("#du-out").innerHTML=big(nice(due),k==="incubation"?"hatch":"due")+rows([[k==="incubation"?"Incubation":"Gestation",d+" days"]].concat(extra));}
on(["du-sp","du-date"],drawDue);

/* ---------- planting ---------- */
// [crop, weeks before last frost to start indoors (null = sow direct), weeks from last frost to plant out or sow (- = before), days to harvest, frost-hardy]
const CROPS=[["Peas",null,-6,60,1],["Spinach",null,-6,45,1],["Radishes",null,-4,25,1],["Lettuce",6,-3,50,1],["Onions (starts or sets)",null,-4,100,1],["Potatoes",null,-3,100,1],
 ["Cabbage",8,-3,75,1],["Broccoli",8,-2,70,1],["Kale",6,-3,60,1],["Carrots",null,-3,70,1],["Beets",null,-3,60,1],["Chard",null,-2,55,1],
 ["Bush beans",null,1,55,0],["Sweet corn",null,2,80,0],["Summer squash",null,2,50,0],["Winter squash and pumpkins",3,2,95,0],["Cucumbers",3,2,60,0],
 ["Tomatoes",7,2,75,0],["Peppers",9,3,75,0],["Melons",4,3,85,0]];
const ps=$("#pl-site");Object.keys(FROST).forEach(k=>{const o=document.createElement("option");o.textContent=k;ps.appendChild(o);});
{const o=document.createElement("option");o.textContent="Enter my own dates";o.value="";ps.appendChild(o);}
function frostFor(k,year){const F=FROST[k];if(!F)return null;const md=s=>new Date(year+"-"+s+"T12:00:00");return{lf:md(F.last50),ff:md(F.first50),lf90:F.last10?md(F.last10):null};}
function setSite(){const k=ps.value,y=new Date().getFullYear()+(new Date().getMonth()>=7?1:0),fr=frostFor(k,y);
  if(fr){$("#pl-lf").value=iso(fr.lf);$("#pl-ff").value=iso(fr.ff);}drawPlant();}
function plantRows(lf,ff){return CROPS.map(([c,start,out,dtm,hardy])=>{const st=start!=null?addDays(lf,-7*start):null,pl=addDays(lf,7*out),ready=addDays(pl,dtm),fits=ready<=addDays(ff,hardy?21:0);
  return{c,st,pl,ready,fits};});}
function drawPlant(){const lf=new Date($("#pl-lf").value+"T12:00:00"),ff=new Date($("#pl-ff").value+"T12:00:00");if(isNaN(lf)||isNaN(ff))return;
  const sd=d=>d.toLocaleDateString("en-US",{month:"short",day:"numeric"}),season=Math.round((ff-lf)/864e5),F=FROST[ps.value];
  $("#pl-out").innerHTML=big(season,"frost-free days")+rows([["Last frost (50%)",sd(lf)]].concat(F&&F.last10?[["Safe from frost (90%)",F.last10h]]:[],[["First fall frost (50%)",sd(ff)]],F?[["Station",F.station]]:[]));
  $("#pl-tbl").innerHTML=plantRows(lf,ff).map(r=>`<tr><td>${r.c}</td><td>${r.st?sd(r.st):"—"}</td><td>${sd(r.pl)}</td><td>${sd(r.ready)}</td><td class="${r.fits?"okc":"warn"}">${r.fits?"yes":"tight: choose a short-season variety"}</td></tr>`).join("");}
on(["pl-lf","pl-ff"],drawPlant);ps.addEventListener("input",setSite);

/* ---------- curing ---------- */
function cure(wtKg,saltPct,sugPct){const g=wtKg*1000;return{salt:g*saltPct/100,sugar:g*sugPct/100,cure:g*0.0025};}
function drawCure(){const kg=num("cu-w")*($("#cu-u").value==="lb"?0.45359237:1),c=cure(kg,num("cu-salt"),num("cu-sug"));
  $("#cu-out").innerHTML=big(f(c.cure,1)+" g","Cure #"+num("cu-type"))+rows([["Salt",f(c.salt,0)+" g"],["Sugar",f(c.sugar,0)+" g"],["Meat",f(kg*1000,0)+" g"],["Cure as teaspoons (rough)",f(c.cure/5.7,2)+" level tsp"]])+
   '<p class="note">That is 0.25% of the meat\'s weight, giving about 156 ppm nitrite: the USDA limit for cured meats. Never more. Vacuum-seal or bag with the meat, refrigerate, turn daily: about one day per ¼ inch of thickness plus two days.</p>';}
on(["cu-w","cu-u","cu-salt","cu-sug","cu-type"],drawCure);
function brineSalt(quarts,pct){return quarts*946.353*pct/100;}
function drawBrine(){const g=brineSalt(num("br-w"),num("br-p"));document.querySelectorAll("#br-pre button").forEach(b=>b.setAttribute("aria-pressed",String(+b.dataset.brP===num("br-p"))));
  $("#br-out").innerHTML=big(f(g,0)+" g","salt")+rows([["Per quart",f(g/num("br-w"),1)+" g"],["Pickling salt, roughly",f(g/17.8,1)+" level tablespoons"]]);}
on(["br-w","br-p"],drawBrine);chips("#br-pre",drawBrine);

/* ---------- food storage ---------- */
const FOODS=[["Wheat (whole grain)",0.30,1500,33],["White rice",0.15,1650,35],["Rolled oats",0.08,1750,22],["Dry beans and lentils",0.15,1550,35],["Vegetable oil",0.10,4000,null],["Sugar or honey",0.10,1750,35],["Nonfat dry milk",0.07,1630,28],["Peanut butter",0.05,2670,null]];
// [food, share of calories, kcal per lb, lb per 5-gallon bucket]
function storage(a,c,days,ka,kc){const kcal=(a*ka+c*kc)*days;return{kcal,items:FOODS.map(([n,sh,per,bk])=>({n,sh,lb:kcal*sh/per,bk:bk?kcal*sh/per/bk:NaN}))};}
function drawStore(){const s=storage(num("fs-a"),num("fs-c"),num("fs-d"),num("fs-ka"),num("fs-kc"));const tot=s.items.reduce((p,x)=>p+x.lb,0);
  $("#fs-tbl").innerHTML=s.items.map(x=>`<tr><td>${x.n}</td><td class="n">${f(x.sh*100,0)}%</td><td class="n">${f(x.lb,0)}</td><td class="n">${isFinite(x.bk)?f(Math.ceil(x.bk),0):"—"}</td></tr>`).join("");
  const ppl=num("fs-a")+num("fs-c");
  $("#fs-out").innerHTML=big(f(tot,0),"pounds of food")+rows([["Calories",f(s.kcal/1e6,2)+" million"],["Salt (about 8 lb per person a year)",f(8*ppl*num("fs-d")/365,1)+" lb"],["Water to cook and drink, 1 gal per person a day",f(ppl*num("fs-d"),0)+" gal"]]);}
on(["fs-a","fs-c","fs-d","fs-ka","fs-kc"],drawStore);

/* ---------- livestock ---------- */
const LV=[["Beef cow",1200,[12,22],0.025,"hay"],["Dairy cow (milking)",1400,[35,50],0.03,"hay and grain"],["Horse",1000,[10,18],0.02,"hay"],["Sheep",150,[1.5,3],0.03,"hay"],["Goat",130,[1.5,3],0.035,"hay"],
 ["Pig (growing)",150,[3,5],0.04,"grain feed"],["Laying hen",5,[0.125,0.25],0.05,"layer feed"],["Rabbit",9,[0.1,0.25],0.04,"pellets"],["Alpaca",150,[1,2],0.015,"hay"]];
const ls=$("#lv-sp");LV.forEach(([n],i)=>{const o=document.createElement("option");o.value=i;o.textContent=n;ls.appendChild(o);});
ls.addEventListener("input",()=>{$("#lv-bw").value=LV[+ls.value][1];drawStock();});$("#lv-bw").value=LV[0][1];
function stock(i,n,bw,hot,days){const[name,,water,frac,feed]=LV[i];return{water:water[hot]*n,feed:bw*frac*n,feedName:feed,days};}
function drawStock(){const i=+ls.value,s=stock(i,num("lv-n"),num("lv-bw"),+$("#lv-hot").value,num("lv-days")),d=num("lv-days");
  const isHay=s.feedName==="hay";
  $("#lv-out").innerHTML=big(f(s.water,s.water<10?1:0),"gallons of water a day")+rows([["Water for "+f(d,0)+" days",f(s.water*d,0)+" gal"],["Feed a day ("+s.feedName+")",f(s.feed,1)+" lb"],
   ["Feed for "+f(d,0)+" days",f(s.feed*d,0)+" lb = "+f(s.feed*d/2000,2)+" tons"]].concat(isHay?[["Bales at "+f(num("lv-bale"),0)+" lb",f(Math.ceil(s.feed*d/num("lv-bale")),0)]]:[]))+
   '<p class="note">Hay figures are for animals on hay alone, as dry matter of body weight. Add 10 to 20% for waste. Pasture, grain and the quality of the hay change it.</p>';}
on(["lv-n","lv-bw","lv-hot","lv-days","lv-bale"],drawStock);

drawDue();if(Object.keys(FROST).length)setSite();else{const y=new Date().getFullYear()+1;$("#pl-lf").value=y+"-04-30";$("#pl-ff").value=y+"-10-10";ps.value="";drawPlant();}
drawCure();drawBrine();drawStore();drawStock();
window.__alx={dueDate,plantRows,cure,brineSalt,storage,stock};
'''.replace("__FROST__", json.dumps(FROST))

footer = '''<p>Sources: gestation and incubation lengths from university extension services; planting timing after WSU Extension's Vegetable Gardening in Washington State; NOAA 1991–2020 climate normals for frost dates; USDA FSIS limits for nitrite in cured meats; calorie values from USDA FoodData Central; livestock water and dry-matter intake from extension guidance.</p>'''

page("pages/farm.html", "Farm and kitchen calculators",
     "Due dates for animals and eggs, a planting calendar from each property's frost dates, curing and brining, food storage, and livestock water and feed.",
     [("due", "Due dates"), ("plant", "Planting"), ("cure", "Curing & brine"), ("store", "Food storage"), ("stock", "Livestock")],
     sections, script, footer, "alx-farm")
print("farm ok", list(FROST))
