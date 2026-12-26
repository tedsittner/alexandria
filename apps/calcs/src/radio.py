from shell import page

FREQ_CHIPS = '''<div class="chips" id="%s">
 <button type="button" data-%s="146.52">2 m calling 146.52</button><button type="button" data-%s="446.0">70 cm 446.0</button>
 <button type="button" data-%s="462.6">GMRS 462.6</button><button type="button" data-%s="151.82">MURS 151.82</button>
 <button type="button" data-%s="156.8">Marine 16</button><button type="button" data-%s="162.5">NOAA WX 162.5</button>
 <button type="button" data-%s="28.4">10 m 28.4</button><button type="button" data-%s="14.2">20 m 14.2</button>
 <button type="button" data-%s="7.2">40 m 7.2</button><button type="button" data-%s="3.9">80 m 3.9</button></div>'''


def fchips(chip_id, target):
    return FREQ_CHIPS % ((chip_id,) + (target,) * 10)


sections = {
"ant": '''
<h2>Antenna lengths</h2>
<p class="sub">Starting lengths for wire and tubing antennas. Cut a little long and trim with an SWR meter: every antenna detunes near metal, trees and the ground.</p>
''' + fchips("a-pre", "a-f") + '''
<div class="grid">
 <label for="a-f">Frequency (MHz)<input id="a-f" type="number" inputmode="decimal" min="0.1" step="0.01" value="146.52"></label>
 <label for="a-k">End-effect factor<select id="a-k"><option value="0.95" selected>0.95 · wire or thin rod</option><option value="0.97">0.97 · very thin wire, HF</option><option value="0.93">0.93 · fat tubing</option><option value="1">1.00 · none (free-space)</option></select></label>
 <label for="a-vf">Coax velocity factor (for stubs)<select id="a-vf"><option value="0.66">0.66 · RG-58, RG-213 (solid PE)</option><option value="0.78">0.78 · RG-8X (foam)</option><option value="0.84" selected>0.84 · LMR-400, LMR-240</option><option value="0.87">0.87 · LMR-600</option></select></label>
</div>
<div class="out" id="a-out"></div>
<div class="tbl"><table><thead><tr><th>Antenna</th><th>Element</th><th>Feet</th><th>Inches</th><th>cm</th></tr></thead><tbody id="a-tbl"></tbody></table></div>
<p class="note">J-pole figures are a starting point for 2 m and 70 cm builds: the feed point is found by sliding the coax taps up and down the stub for lowest SWR.</p>
''',
"coax": '''
<h2>Coax loss</h2>
<p class="sub">How much of the transmitter's power reaches the antenna. Typical figures for each cable type; the data sheet for your exact cable wins.</p>
''' + fchips("c-pre", "c-f") + '''
<div class="grid">
 <label for="c-f">Frequency (MHz)<input id="c-f" type="number" inputmode="decimal" min="1" step="0.01" value="146.52"></label>
 <label for="c-len">Cable length (feet)<input id="c-len" type="number" inputmode="decimal" min="0" step="5" value="50"></label>
 <label for="c-w">Transmitter power (watts)<input id="c-w" type="number" inputmode="decimal" min="0" step="1" value="50"></label>
 <label for="c-conn">Connectors (pairs)<input id="c-conn" type="number" inputmode="numeric" min="0" step="1" value="2"></label>
</div>
<div class="out" id="c-out"></div>
<div class="tbl"><table><thead><tr><th>Cable</th><th>dB / 100 ft</th><th>Loss</th><th>Watts at antenna</th><th>Lost</th></tr></thead><tbody id="c-tbl"></tbody></table></div>
<p class="note">Connector loss counted at 0.1 dB per mated pair (PL-259/SO-239 pairs run higher above 300 MHz). Loss grows with SWR: see the SWR tab.</p>
''',
"swr": '''
<h2>SWR, return loss and power</h2>
<p class="sub">Enter any one: SWR, return loss, or forward and reflected watts from a meter.</p>
<div class="chips" id="s-mode"><button type="button" data-m="swr" aria-pressed="true">From SWR</button><button type="button" data-m="rl">From return loss</button><button type="button" data-m="pw">From watts</button></div>
<div class="grid">
 <label for="s-swr" id="l-swr">SWR (:1)<input id="s-swr" type="number" inputmode="decimal" min="1" step="0.1" value="1.5"></label>
 <label for="s-rl" id="l-rl" hidden>Return loss (dB)<input id="s-rl" type="number" inputmode="decimal" min="0" step="0.5" value="14"></label>
 <label for="s-fwd" id="l-fwd" hidden>Forward (watts)<input id="s-fwd" type="number" inputmode="decimal" min="0" step="1" value="100"></label>
 <label for="s-ref" id="l-ref" hidden>Reflected (watts)<input id="s-ref" type="number" inputmode="decimal" min="0" step="0.5" value="4"></label>
</div>
<div class="out" id="s-out"></div>
<h2>Power units</h2>
<p class="sub">Watts, dBm and dBW, and receiver signal level in microvolts across 50 ohms (S-units on the IARU scale: S9 = 50 µV on HF).</p>
<div class="grid">
 <label for="d-val">Value<input id="d-val" type="number" inputmode="decimal" step="any" value="5"></label>
 <label for="d-unit">Unit<select id="d-unit"><option value="w" selected>watts</option><option value="mw">milliwatts</option><option value="dbm">dBm</option><option value="dbw">dBW</option><option value="uv">µV (50 Ω)</option></select></label>
</div>
<div class="out" id="d-out"></div>
<h2>Effective radiated power</h2>
<div class="grid">
 <label for="e-w">Transmitter (watts)<input id="e-w" type="number" inputmode="decimal" min="0" step="1" value="50"></label>
 <label for="e-loss">Feed line and connector loss (dB)<input id="e-loss" type="number" inputmode="decimal" min="0" step="0.1" value="1.5"></label>
 <label for="e-g">Antenna gain (dBi)<input id="e-g" type="number" inputmode="decimal" step="0.1" value="2.15"></label>
</div>
<div class="out" id="e-out"></div>
''',
"range": '''
<h2>Radio horizon and line of sight</h2>
<p class="sub">How far two VHF or UHF stations can reach over smooth earth, from the antenna heights. Hills block; ridgelines help. Uses the standard 4/3-earth radio horizon.</p>
<div class="grid">
 <label for="r-h1">Your antenna height (feet above ground)<input id="r-h1" type="number" inputmode="decimal" min="0" step="1" value="20"></label>
 <label for="r-g1">Your ground elevation (feet, optional)<input id="r-g1" type="number" inputmode="decimal" step="10" value="0"></label>
 <label for="r-h2">Other antenna height (feet)<input id="r-h2" type="number" inputmode="decimal" min="0" step="1" value="6"></label>
 <label for="r-g2">Other ground elevation (feet, optional)<input id="r-g2" type="number" inputmode="decimal" step="10" value="0"></label>
</div>
<div class="chips" id="r-pre"><button type="button" data-r-h1="6" data-r-h2="6">Handheld to handheld</button><button type="button" data-r-h1="7" data-r-h2="7">Mobile to mobile</button><button type="button" data-r-h1="30" data-r-h2="6">Base mast to handheld</button><button type="button" data-r-h1="200" data-r-h2="7">Repeater tower to mobile</button></div>
<div class="out" id="r-out"></div>
<h2>Path loss</h2>
<p class="sub">Free-space loss between two antennas: the ideal case, before terrain, trees and buildings.</p>
''' + fchips("p-pre", "p-f") + '''
<div class="grid">
 <label for="p-f">Frequency (MHz)<input id="p-f" type="number" inputmode="decimal" min="0.1" step="0.01" value="146.52"></label>
 <label for="p-d">Distance (miles)<input id="p-d" type="number" inputmode="decimal" min="0" step="1" value="10"></label>
 <label for="p-erp">ERP (watts)<input id="p-erp" type="number" inputmode="decimal" min="0" step="1" value="50"></label>
 <label for="p-gr">Receive antenna gain (dBi)<input id="p-gr" type="number" inputmode="decimal" step="0.1" value="2.15"></label>
</div>
<div class="out" id="p-out"></div>
''',
}

script = r'''
/* ---------- antennas ---------- */
function antenna(fMHz,k,vf){const lam=983.571/fMHz; // free-space wavelength in feet
  return [["Half-wave dipole","Total length",lam/2*k],["Half-wave dipole","Each leg",lam/4*k],
    ["Quarter-wave vertical","Radiator",lam/4*k],["Quarter-wave vertical","Each radial (4, sloped 45°)",lam/4*1.05],
    ["5/8-wave vertical","Radiator",lam*0.625*k],["Full-wave loop","Total wire",lam*1.02],
    ["J-pole","Long element (¾ λ)",lam*0.75*k],["J-pole","Short stub (¼ λ)",lam*0.25*k],["J-pole","Feed tap from bottom (start)",lam*0.05],
    ["Coax stub","¼ λ electrical",lam/4*vf],["Coax stub","½ λ electrical",lam/2*vf]];}
function drawAnt(){const F=num("a-f"),k=num("a-k"),vf=num("a-vf"),L=antenna(F,k,vf);
  $("#a-out").innerHTML=big(f(L[0][2],2),"feet: half-wave dipole, end to end")+rows([["Wavelength",f(983.571/F,2)+" ft ("+f(299.792458/F,3)+" m)"],["Each dipole leg",f(L[1][2],2)+" ft ("+f(L[1][2]*12,1)+" in)"]]);
  $("#a-tbl").innerHTML=L.map(([a,e,ft])=>`<tr><td>${a}</td><td>${e}</td><td class="n">${f(ft,2)}</td><td class="n">${f(ft*12,1)}</td><td class="n">${f(ft*30.48,1)}</td></tr>`).join("");}
on(["a-f","a-k","a-vf"],drawAnt);chips("#a-pre",drawAnt);

/* ---------- coax ---------- */
const COAX={ // dB per 100 ft at MHz: typical published figures
 "RG-58A/U":[[1,0.4],[10,1.4],[50,3.3],[100,4.9],[200,7.3],[400,11.2],[900,20]],
 "RG-8X":[[1,0.3],[10,1.0],[50,2.5],[100,3.7],[200,5.4],[400,8.0],[900,12.5]],
 "LMR-240":[[30,1.3],[50,1.7],[150,3.0],[220,3.7],[450,5.3],[900,7.6]],
 "RG-213/U":[[1,0.2],[10,0.6],[50,1.4],[100,2.0],[200,2.9],[400,4.4],[900,7.0]],
 "LMR-400":[[30,0.7],[50,0.9],[150,1.5],[220,1.9],[450,2.7],[900,3.9]],
 "LMR-600":[[30,0.4],[50,0.5],[150,1.0],[220,1.2],[450,1.8],[900,2.5]]};
function coaxLoss(t,F){const p=COAX[t];let a=p[0],b=p[1];
  if(F>=p[p.length-1][0]){a=p[p.length-2];b=p[p.length-1];}else{for(let i=0;i<p.length-1;i++){if(F>=p[i][0]&&F<=p[i+1][0]){a=p[i];b=p[i+1];break;}}}
  if(F<p[0][0]){a=p[0];b=p[1];}
  const s=Math.log(b[1]/a[1])/Math.log(b[0]/a[0]);return a[1]*Math.pow(F/a[0],s);}
function drawCoax(){const F=num("c-f"),L=num("c-len"),W=num("c-w"),cn=(num("c-conn")||0)*0.1;let best=null;
  $("#c-tbl").innerHTML=Object.keys(COAX).map(t=>{const per=coaxLoss(t,F),dB=per*L/100+cn,out=W*Math.pow(10,-dB/10);
    if(t==="LMR-400")best=[t,dB,out];return `<tr><td>${t}</td><td class="n">${f(per,2)}</td><td class="n">${f(dB,2)} dB</td><td class="n">${f(out,1)}</td><td class="n">${f(100*(1-out/W),0)}%</td></tr>`;}).join("");
  $("#c-out").innerHTML=big(f(best[2],1),"watts reach the antenna on LMR-400")+rows([["Loss on LMR-400",f(best[1],2)+" dB"],["Every 3 dB","halves the power"]]);}
on(["c-f","c-len","c-w","c-conn"],drawCoax);chips("#c-pre",drawCoax);

/* ---------- SWR ---------- */
let smode="swr";
document.querySelectorAll("#s-mode button").forEach(b=>b.onclick=()=>{smode=b.dataset.m;document.querySelectorAll("#s-mode button").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));
  $("#l-swr").hidden=smode!=="swr";$("#l-rl").hidden=smode!=="rl";$("#l-fwd").hidden=$("#l-ref").hidden=smode!=="pw";drawSwr();});
function swrFrom(m){let g;if(m==="swr"){const s=num("s-swr");g=(s-1)/(s+1);}else if(m==="rl"){g=Math.pow(10,-num("s-rl")/20);}else{g=Math.sqrt(num("s-ref")/num("s-fwd"));}
  g=Math.min(Math.max(g,0),0.999999);return{g,swr:(1+g)/(1-g),rl:-20*Math.log10(g||1e-9),refl:g*g*100,ml:-10*Math.log10(1-g*g)};}
function drawSwr(){const r=swrFrom(smode);
  $("#s-out").innerHTML=big(f(r.swr,2)+":1","SWR")+rows([["Return loss",f(r.rl,1)+" dB"],["Reflected power",f(r.refl,2)+"%"],["Mismatch loss",f(r.ml,2)+" dB"],["Reflection coefficient",f(r.g,3)]])+
   (r.swr>3?'<p class="note warn">Above 3:1 most solid-state transmitters fold back power. Fix the antenna before transmitting at full power.</p>':r.swr<=1.5?'<p class="note okc">1.5:1 or better: nothing to gain by tuning further.</p>':'');}
on(["s-swr","s-rl","s-fwd","s-ref"],drawSwr);
function drawDbm(){const v=num("d-val"),u=$("#d-unit").value;let w;
  if(u==="w")w=v;else if(u==="mw")w=v/1000;else if(u==="dbm")w=Math.pow(10,(v-30)/10);else if(u==="dbw")w=Math.pow(10,v/10);else w=Math.pow(v*1e-6,2)/50;
  const dbm=10*Math.log10(w*1000),uv=Math.sqrt(w*50)*1e6,s=uv>0?9+(20*Math.log10(uv/50))/6:NaN;
  const sTxt=!isFinite(s)?"—":s<=9?"S"+Math.max(0,Math.round(s)):"S9 +"+f((s-9)*6,0)+" dB";
  $("#d-out").innerHTML=big(f(dbm,1),"dBm")+rows([["Watts",w>=0.001?f(w,4):w.toExponential(3)],["dBW",f(dbm-30,1)],["µV across 50 Ω",uv>=1?f(uv,2):f(uv,4)],["S-meter (HF, IARU)",sTxt]]);}
on(["d-val","d-unit"],drawDbm);
function drawErp(){const w=num("e-w"),l=num("e-loss"),g=num("e-g"),dbd=g-2.15,erp=w*Math.pow(10,(dbd-l)/10),eirp=w*Math.pow(10,(g-l)/10);
  $("#e-out").innerHTML=big(f(erp,1),"watts ERP (against a dipole)")+rows([["EIRP (against isotropic)",f(eirp,1)+" W"],["Net gain",f(g-l,2)+" dBi = "+f(dbd-l,2)+" dBd"]]);}
on(["e-w","e-loss","e-g"],drawErp);

/* ---------- range ---------- */
function horizon(hft){return 1.41*Math.sqrt(Math.max(0,hft));} // statute miles, 4/3 earth
function drawRange(){const h1=num("r-h1")+(num("r-g1")||0),h2=num("r-h2")+(num("r-g2")||0),d1=horizon(h1),d2=horizon(h2);
  $("#r-out").innerHTML=big(f(d1+d2,1),"miles line of sight")+rows([["Your radio horizon",f(d1,1)+" mi"],["Theirs",f(d2,1)+" mi"],["In kilometres",f((d1+d2)*1.609,1)+" km"]])+
   '<p class="note">Over open water or flat farmland expect close to this. In forest or among hills, much less; from a ridge into a valley, sometimes more.</p>';}
on(["r-h1","r-g1","r-h2","r-g2"],drawRange);chips("#r-pre",drawRange);
function fspl(dMi,fMHz){return 20*Math.log10(dMi*1.609344)+20*Math.log10(fMHz)+32.44;}
function drawPath(){const F=num("p-f"),d=num("p-d"),L=fspl(d,F),rx=10*Math.log10(num("p-erp")*1000)+2.15-L+num("p-gr");
  const uv=Math.sqrt(Math.pow(10,(rx-30)/10)*50)*1e6;
  $("#p-out").innerHTML=big(f(L,1),"dB free-space path loss")+rows([["Signal at the receiver",f(rx,1)+" dBm ("+(uv>=1?f(uv,2):f(uv,3))+" µV)"],["A typical FM handheld needs","about −120 dBm (0.25 µV) for a usable signal"],["Margin over that",f(rx+120,0)+" dB for terrain and trees"]]);}
on(["p-f","p-d","p-erp","p-gr"],drawPath);chips("#p-pre",drawPath);

drawAnt();drawCoax();drawSwr();drawDbm();drawErp();drawRange();drawPath();
window.__alx={antenna,coaxLoss,swrFrom,horizon,fspl};
'''

footer = '''<p>Formulas: wavelength 983.571 / MHz feet; 4/3-earth radio horizon d = 1.41 √h (miles, feet); free-space path loss 20 log d(km) + 20 log f(MHz) + 32.44. Coax figures are typical published values for each cable type (Times Microwave LMR tables; Belden for RG types).</p>
<p>The ARRL Antenna Book on the Comms & Radio shelf covers each antenna in depth.</p>'''

page("pages/radio.html", "Radio calculators",
     "Antenna lengths, feed line loss, SWR and power units, and how far a signal will reach.",
     [("ant", "Antennas"), ("coax", "Coax loss"), ("swr", "SWR & power"), ("range", "Range")],
     sections, script, footer, "alx-radio")
print("radio ok")
