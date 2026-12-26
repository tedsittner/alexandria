from shell import page

EXTRA = '''<style>
.fig{border:1px solid var(--line);border-radius:8px;background:var(--bg);padding:8px;color:var(--ink);overflow-x:auto;margin-top:10px}
.fig svg{display:block;width:100%;height:auto;min-width:560px}
#p-st td.n,#p-bal td.n{white-space:nowrap}
.fig .board{fill:var(--tint);stroke:currentColor;stroke-width:1.6;stroke-linejoin:round}
.fig .cut{fill:none;stroke:currentColor;stroke-width:1;stroke-dasharray:3 3;opacity:.55}
.fig .floor{stroke:currentColor;stroke-width:2.5}
.fig .dim{stroke:var(--tape);stroke-width:1.6;fill:none}
.fig .post{fill:var(--line);stroke:currentColor;stroke-width:1.2}
.fig .bal{fill:var(--tint);stroke:currentColor;stroke-width:1}
.fig text{font:600 12px var(--f-body);fill:var(--ink)}
.fig text.t{fill:var(--tape)}
.ck{margin-top:8px}
html body.g-read{--g:#90b56f} /* Build and shop's green: build.py files pages it doesn't know under Everyday */
ol.steps{margin:0;padding-left:1.3em;display:grid;gap:6px;max-width:72ch}
ol.steps b{font-family:var(--f-num)}
tr.pick td{background:var(--tint)}
.pickable tbody tr{cursor:pointer}
.parsed{display:block;font:500 .8rem/1.2 var(--f-num);color:var(--muted);margin-top:3px}
.marks{display:flex;flex-wrap:wrap;gap:6px;margin:0;padding:0;list-style:none}
.marks li{font:600 .85rem/1 var(--f-num);border:1px solid var(--line);border-radius:5px;padding:6px 8px;font-variant-numeric:tabular-nums}
.marks li small{color:var(--muted);font:500 .72rem/1 var(--f-body);margin-right:4px}
</style>'''

sections = {
"st": '''
<h2>Stair stringer</h2>
<p class="sub">Rules: the IRC allows risers up to 7¾″ and treads of 10″ or more; the IBC, risers 4″ to 7″ and treads of 11″ or more. Measure the total rise from finished floor to finished floor, then set the riser height you'd like and the run. Type measurements as a tape reads: <b>108 1/2</b>, <b>9' 1/2"</b> or <b>108.5</b>. Plain numbers are inches.</p>
<div class="grid">
 <label for="s-rise">Total rise, finished floor to finished floor<input id="s-rise" type="text" autocomplete="off" value="108 1/2"><span class="parsed" id="s-rise-p"></span></label>
 <label for="s-code">Rules to follow<select id="s-code">
   <option value="irc" selected>IRC: homes and decks</option>
   <option value="ibc">IBC: other buildings</option>
   <option value="custom">My own limits</option></select></label>
 <label for="s-target">Riser height you'd like<input id="s-target" type="text" autocomplete="off" value="7 1/4"><span class="parsed" id="s-target-p"></span></label>
 <label for="s-run">Run per step (tread depth, nosing to nosing)<input id="s-run" type="text" autocomplete="off" value="10 1/4"><span class="parsed" id="s-run-p"></span></label>
 <label for="s-tt">Tread thickness<select id="s-tt"><option value="1.5" selected>1½″ (2× lumber)</option><option value="1">1″ (5/4 decking)</option><option value="1.0625">1 1/16″ (hardwood)</option><option value="1.25">1¼″</option><option value="0.75">¾″ (plywood)</option><option value="0">None (bare cuts)</option></select></label>
 <label for="s-stock">Stringer stock<select id="s-stock"><option value="11.25" selected>2×12 (11¼″)</option><option value="9.25">2×10 (9¼″)</option><option value="11.875">LVL 11⅞″</option><option value="13.5">LVL 13½″</option><option value="14">LVL 14″</option></select></label>
 <label for="s-width">Stair width, outside to outside of the stringers<input id="s-width" type="text" autocomplete="off" value="36"><span class="parsed" id="s-width-p"></span></label>
 <label for="s-space">Stringers no farther apart than (center to center)<input id="s-space" type="text" autocomplete="off" value="16"><span class="parsed" id="s-space-p"></span></label>
 <label for="s-nose">Tread overhang past the riser (nosing)<input id="s-nose" type="text" autocomplete="off" value="1"><span class="parsed" id="s-nose-p"></span></label>
</div>
<div class="grid" id="s-custom" hidden>
 <label for="s-maxr">Tallest riser allowed<input id="s-maxr" type="text" autocomplete="off" value="7 3/4"></label>
 <label for="s-minr">Shortest riser allowed<input id="s-minr" type="text" autocomplete="off" value="4"></label>
 <label for="s-mint">Shallowest tread allowed<input id="s-mint" type="text" autocomplete="off" value="10"></label>
</div>
<div class="out" id="s-out"></div>
<div class="fig" id="s-fig"></div>
<h2>Other riser counts</h2>
<p class="sub">Tap a row to use it. More risers make each step lower and the stair longer.</p>
<div class="tbl"><table id="s-alt" class="pickable"><thead><tr><th>Risers</th><th>Riser</th><th>Treads</th><th>Total run</th><th>Angle</th><th>2R + T</th><th>Within the rules</th></tr></thead><tbody></tbody></table></div>
''',
"cut": '''
<h2>Laying out and cutting</h2>
<p class="sub">With a framing square and stair gauges (or a straightedge clamped to the square). The numbers follow the Stringer tab.</p>
<ol class="steps" id="c-steps"></ol>
<h2>Cut list</h2>
<div class="out" id="c-list"></div>
''',
"bal": '''
<h2>Baluster spacing</h2>
<p class="sub">Spaces balusters evenly between two posts so no gap is too wide. Measure the clear span between the inside faces of the posts. On a stair, measure it level (horizontally), not along the slope.</p>
<div class="grid">
 <label for="b-where">Where the railing goes<select id="b-where">
   <option value="level" selected>Level: deck or porch</option>
   <option value="stair">Along a stair</option></select></label>
 <label for="b-span">Clear span between posts<input id="b-span" type="text" autocomplete="off" value="70 1/2"><span class="parsed" id="b-span-p"></span></label>
 <label for="bw">Baluster width (the face you see)<input id="bw" type="text" autocomplete="off" value="1 1/2"><span class="parsed" id="bw-p"></span></label>
 <label for="b-gap">Widest gap you want<input id="b-gap" type="text" autocomplete="off" value="3 3/4"><span class="parsed" id="b-gap-p"></span></label>
 <label for="b-sec">Sections this size<input id="b-sec" type="number" min="1" step="1" inputmode="numeric" value="1"></label>
</div>
<div class="chips" id="b-chips" aria-label="Common balusters">
 <button type="button" data-bw="1 1/2">2×2 wood (1½)</button>
 <button type="button" data-bw="1 1/4">1¼ square</button>
 <button type="button" data-bw="3/4">¾ square metal</button>
 <button type="button" data-bw="5/8">⅝ round metal</button>
 <button type="button" data-bw="2 1/2">Turned, 2½ at the widest</button>
</div>
<div class="out" id="b-out"></div>
<div class="fig" id="b-fig"></div>
<h2>Where to mark</h2>
<p class="sub" id="b-marks-sub">Center of each baluster, measured from the inside face of the left post.</p>
<ul class="marks" id="b-marks"></ul>
<h2>Other counts</h2>
<div class="tbl"><table id="b-alt"><thead><tr><th>Balusters</th><th>Gap</th><th>On center</th><th>Within the limit</th></tr></thead><tbody></tbody></table></div>
<div class="out" id="b-stair" hidden></div>
''',
}

script = r'''
/* ---------- tape-measure numbers ---------- */
function parseIn(s){if(s==null)return NaN;s=String(s).trim().toLowerCase().replace(/[″”“]/g,'"').replace(/[′’‘]/g,"'").replace(/\s+/g," ");
  if(!s)return NaN;let ft=0,m=s.match(/^(\d+(?:\.\d+)?)\s*(?:'|ft|feet|foot)\s*(.*)$/);if(m){ft=+m[1];s=m[2].trim();}
  s=s.replace(/^-\s*/,"").replace(/\s*(?:"|in|inch|inches)$/,"").trim();if(!s)return ft*12;
  m=s.match(/^(?:(\d+(?:\.\d+)?)(?:\s*-\s*|\s+)(\d+)\/(\d+)|(\d+)\/(\d+)|(\d+(?:\.\d+)?|\.\d+))$/);if(!m)return NaN;
  let v;if(m[1]!=null){if(+m[3]===0)return NaN;v=+m[1]+(+m[2])/(+m[3]);}else if(m[4]!=null){if(+m[5]===0)return NaN;v=(+m[4])/(+m[5]);}else v=+m[6];
  return ft*12+v;}
function frac(x,plain){if(!isFinite(x))return "—";const neg=x<0;x=Math.abs(x);let w=Math.floor(x),n=Math.round((x-w)*16);if(n===16){w++;n=0;}
  let d=16;while(n&&n%2===0){n/=2;d/=2;}const exact=Math.abs(x-(w+n/d))<0.002;
  return (neg?"−":"")+(w||!n?w:"")+(n?(w?" ":"")+n+"/"+d:"")+"″"+(exact||plain?"":" ("+x.toFixed(3)+")");}
const fs=x=>frac(x,true);
function ftin(x){if(!isFinite(x))return "—";let ft=Math.floor(x/12),inch=x-ft*12;if(Math.round(inch*16)>=192){ft++;inch=0;}return (ft?ft+"′ ":"")+fs(Math.max(0,inch));}
const deg=x=>x.toFixed(1)+"°";
const STOCK={11.25:"2×12",9.25:"2×10",11.875:"LVL 11⅞″",13.5:"LVL 13½″",14:"LVL 14″"};

/* ---------- the stair ---------- */
const RULES={irc:{maxR:7.75,minR:0,minT:10,name:"IRC R311.7"},ibc:{maxR:7,minR:4,minT:11,name:"IBC 1011.5"}};
function rules(code,custom){return code==="custom"?{maxR:custom.maxR,minR:custom.minR||0,minT:custom.minT,name:"your limits"}:RULES[code];}
function pickRisers(H,target,R){let n=Math.max(1,Math.round(H/target));while(H/n>R.maxR+1e-9)n++;
  while(R.minR&&n>1&&H/n<R.minR-1e-9&&H/(n-1)<=R.maxR+1e-9)n--;return n;}
function stair(H,n,t,tt,W){ // H total rise, n risers, t run per step, tt tread thickness, W stock width; all inches
  const r=H/n,treads=n-1,run=treads*t,diag=Math.hypot(r,t),m=r/t,ang=Math.atan2(r,t)*180/Math.PI,throat=W-r*t/diag,d=tt;
  // x along the run from the face of the first riser, y up from the lower floor; the stringer sits d below the finished steps
  const pts=[[0,0],[0,r-d]];for(let k=1;k<=treads;k++){pts.push([k*t,k*r-d]);if(k<treads)pts.push([k*t,(k+1)*r-d]);}
  const topX=treads*t,topY=H-d;pts.push([topX,topY]);
  const off=W*Math.sqrt(1+m*m),bottomAt=x=>m*x+(r-d)-off,xFloor=Math.max((off-(r-d))/m,0);
  const outline=pts.concat([[topX,bottomAt(topX)],[xFloor,0]]);
  const u=[t/diag,r/diag],proj=outline.map(([x,y])=>x*u[0]+y*u[1]),boardLen=Math.max(...proj)-Math.min(...proj);
  return {n,r,treads,run,t,diag,ang,throat,d,firstRiser:r-d,outline,boardLen,topX,topY,bottomTop:bottomAt(topX),xFloor,comfort:2*r+t,W,H};}
function checks(s,R,width,nose){const c=[];
  c.push([`Riser ${fs(s.r)}: ${R.name} allows ${R.minR?fs(R.minR)+" to ":"up to "}${fs(R.maxR)}`,s.r<=R.maxR+1e-9&&(!R.minR||s.r>=R.minR-1e-9)]);
  c.push([`Tread ${fs(s.t)}: at least ${fs(R.minT)}`,s.t>=R.minT-1e-9]);
  if(R.name==="IRC R311.7"&&s.t<11)c.push([`Nosing ${fs(nose)}: the IRC wants ¾″ to 1¼″ when treads are under 11″ (open risers excepted)`,nose>=0.75-1e-9&&nose<=1.25+1e-9]);
  c.push([`2 × riser + tread = ${fs(s.comfort)}: 24″ to 25½″ feels natural`,s.comfort>=24-1e-9&&s.comfort<=25.5+1e-9]);
  c.push([`Angle ${deg(s.ang)}: 30° to 37° is comfortable`,s.ang>=30&&s.ang<=37.5]);
  c.push([`Wood left under the notches ${fs(s.throat)}: at least 5″ (AWC DCA 6)`,s.throat>=5-1e-9]);
  if(isFinite(width))c.push([`Width ${fs(width)}: the IRC wants 36″ clear above the handrail`,width>=36-1e-9]);
  return c;}
function stringerCount(width,space){return Math.max(2,Math.ceil(width/space-1e-9)+1);}
const LUMBER=[8,10,12,14,16,18,20,22,24];
function buyLen(inches){const ft=inches/12;return LUMBER.find(L=>L>=ft+0.25)||Math.ceil(ft+0.25);}

/* ---------- balusters ---------- */
function balusters(span,w,gmax){ // even spacing, a gap at each post
  if(!(span>0&&w>0&&gmax>0))return null;const n=Math.max(0,Math.ceil((span-gmax)/(w+gmax)-1e-9));
  return balLayout(span,w,n);}
function balLayout(span,w,n){const gap=(span-n*w)/(n+1),oc=gap+w,centers=[];for(let k=0;k<n;k++)centers.push(gap+w/2+k*oc);return {n,gap,oc,centers,span,w};}

/* ---------- drawings, to scale ---------- */
function drawStringer(s){const pts=s.outline,xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]).concat([s.H,0]);
  const minX=Math.min(...xs,-30),maxX=Math.max(...xs)+16,minY=Math.min(...ys),maxY=s.H+6;
  const W=720,pad=34,sc=Math.min((W-2*pad)/(maxX-minX),360/(maxY-minY)),H=(maxY-minY)*sc+2*pad;
  const X=x=>pad+(x-minX)*sc,Y=y=>H-pad-(y-minY)*sc,P=pts.map(([x,y])=>X(x).toFixed(1)+","+Y(y).toFixed(1)).join(" ");
  let g=`<line class="floor" x1="${X(minX)}" y1="${Y(0)}" x2="${X(s.xFloor+4)}" y2="${Y(0)}"/>`+
    `<line class="floor" x1="${X(s.topX)}" y1="${Y(s.H)}" x2="${X(maxX)}" y2="${Y(s.H)}"/>`+
    `<polygon class="board" points="${P}"/>`;
  for(let k=1;k<=s.treads;k++){const y=k*s.r;g+=`<line class="cut" x1="${X((k-1)*s.t)}" y1="${Y(y)}" x2="${X(k*s.t)}" y2="${Y(y)}"/>`;}
  if(s.treads>=2){const ax=s.t,ay=2*s.r-s.d;
    g+=`<line class="dim" x1="${X(ax)}" y1="${Y(ay)-8}" x2="${X(ax+s.t)}" y2="${Y(ay)-8}"/><text class="t" x="${(X(ax)+X(ax+s.t))/2}" y="${Y(ay)-12}" text-anchor="middle">run ${fs(s.t)}</text>`+
       `<text class="t" x="${X(ax)-6}" y="${(Y(ay)+Y(ay-s.r))/2+4}" text-anchor="end">rise ${fs(s.r)}</text>`;}
  g+=`<text x="${X(0)-6}" y="${(Y(0)+Y(s.firstRiser))/2+4}" text-anchor="end">first riser ${fs(s.firstRiser)}</text>`+
    `<text x="${X(s.topX)+6}" y="${Y(s.H)-6}">upper floor</text><text x="${X(minX)+2}" y="${Y(0)+16}">lower floor</text>`+
    `<text x="${X(s.topX)+6}" y="${(Y(s.topY)+Y(s.bottomTop))/2}">plumb cut</text>`+
    `<text x="${X(s.xFloor)+6}" y="${Y(0)+16}">level cut</text>`;
  return `<svg viewBox="0 0 ${W} ${H.toFixed(0)}" role="img" aria-label="Stringer with ${s.n} risers and ${s.treads} treads, drawn to scale">${g}</svg>`;}
function drawBal(b){const post=3.5,ht=Math.min(36,Math.max(20,b.span*0.35)),Wd=720,pad=20,tot=b.span+2*post;
  const sc=(Wd-2*pad)/tot,H=ht*sc+2*pad+18,X=x=>pad+(x+post)*sc,Y=y=>pad+(ht-y)*sc;
  let g=`<rect class="post" x="${X(-post)}" y="${Y(ht+3)}" width="${post*sc}" height="${(ht+3)*sc}"/><rect class="post" x="${X(b.span)}" y="${Y(ht+3)}" width="${post*sc}" height="${(ht+3)*sc}"/>`+
    `<rect class="post" x="${X(0)}" y="${Y(ht)}" width="${b.span*sc}" height="${1.5*sc}"/><rect class="post" x="${X(0)}" y="${Y(3.5)}" width="${b.span*sc}" height="${1.5*sc}"/>`;
  b.centers.forEach(c=>{g+=`<rect class="bal" x="${X(c-b.w/2)}" y="${Y(ht-1.5)}" width="${Math.max(1,b.w*sc)}" height="${(ht-5)*sc}"/>`;});
  if(b.n){g+=`<line class="dim" x1="${X(0)}" y1="${Y(ht/2)}" x2="${X(b.gap)}" y2="${Y(ht/2)}"/><text class="t" x="${X(b.gap/2)}" y="${Y(ht/2)-5}" text-anchor="middle">gap</text>`;}
  g+=`<text class="t" x="${X(b.span/2)}" y="${H-6}" text-anchor="middle">${b.n} balusters, ${fs(b.gap)} gaps, ${fs(b.oc)} on center</text>`;
  return `<svg viewBox="0 0 ${Wd} ${H.toFixed(0)}" role="img" aria-label="Railing section drawn to scale">${g}</svg>`;}

/* ---------- the page ---------- */
const IDS=["s-rise","s-code","s-target","s-run","s-tt","s-stock","s-width","s-space","s-nose","s-maxr","s-minr","s-mint","b-where","b-span","bw","b-gap","b-sec"];
S.st=S.st||{};IDS.forEach(id=>{if(S.st[id]!=null)$("#"+id).value=S.st[id];});
const val=id=>parseIn($("#"+id).value);
function showParsed(id,hint){const v=val(id),e=$("#"+id+"-p");if(e)e.textContent=isFinite(v)?(v>=24?ftin(v)+" = ":"")+frac(v):hint;}
function current(){const R=rules($("#s-code").value,{maxR:val("s-maxr"),minR:val("s-minr"),minT:val("s-mint")});
  const nose=val("s-nose");
  return {R,H:val("s-rise"),target:val("s-target"),t:val("s-run"),tt:+$("#s-tt").value,W:+$("#s-stock").value,width:val("s-width"),space:val("s-space"),nose:isFinite(nose)?nose:0};}
let lastStair=null;
function drawStair(){$("#s-custom").hidden=$("#s-code").value!=="custom";
  ["s-rise","s-target","s-run","s-width","s-space","s-nose"].forEach(id=>showParsed(id,"type a measurement, like 7 1/4"));
  const c=current();lastStair=null;
  if(!(c.H>0&&c.target>0&&c.t>0&&c.R&&c.R.maxR>0&&c.R.minT>0)){$("#s-out").innerHTML='<p class="note">Fill in the total rise, the riser height you\'d like and the run.</p>';$("#s-fig").innerHTML="";$("#s-alt tbody").innerHTML="";drawCut(null,c);return;}
  const auto=pickRisers(c.H,c.target,c.R),n=S.st.pick&&S.st.pickFor===c.H?S.st.pick:auto;
  const s=stair(c.H,n,c.t,c.tt,c.W),ch=checks(s,c.R,c.width,c.nose),ok=ch.every(x=>x[1]);lastStair=s;
  const nStr=isFinite(c.width)&&c.space>0?stringerCount(c.width,c.space):null;
  $("#s-out").innerHTML=`<div class="big">${s.n} risers of ${frac(s.r)}</div><p class="sub">${s.treads} treads of ${fs(s.t)}, total run ${ftin(s.run)}, ${deg(s.ang)}${n!==auto?". <b>Your pick</b> (suggested: "+auto+")":""}</p>`+
    rows([["First riser on the stringer (cut short by the tread)",frac(s.firstRiser)],["Every other riser",frac(s.r)],["Run per step (level cuts)",frac(s.t)],
      ["Total run, face of the first riser to the upper floor",ftin(s.run)],["Wood left under the notches",frac(s.throat)],
      ["Stringer board, at least",ftin(s.boardLen)+": buy "+buyLen(s.boardLen)+" ft"],
      ...(nStr?[["Stringers for "+fs(c.width)+" wide at "+fs(c.space)+" or less apart",String(nStr)]]:[])])+
    `<div class="rows ck">${ch.map(([t,good])=>`<div><span>${t}</span><b class="${good?"okc":"warn"}">${good?"✓":"check"}</b></div>`).join("")}</div>`+
    `<p class="note">${ok?"Within "+c.R.name+" as entered. ":""}States and towns amend these codes; your building department has the final word. Also required by the IRC: a handrail 34″ to 38″ high on any flight of 4 or more risers, 6′ 8″ of headroom, and risers within 3/8″ of each other.</p>`;
  $("#s-fig").innerHTML=drawStringer(s);
  const alts=[];for(let k=Math.max(2,auto-2);k<=auto+3;k++)alts.push(k);
  $("#s-alt tbody").innerHTML=alts.map(k=>{const a=stair(c.H,k,c.t,c.tt,c.W),good=checks(a,c.R,NaN,c.nose).slice(0,2).every(x=>x[1]);
    return `<tr data-n="${k}" class="${k===s.n?"pick":""}"><td class="n">${k}</td><td class="n">${fs(a.r)}</td><td class="n">${a.treads}</td><td class="n">${ftin(a.run)}</td><td class="n">${deg(a.ang)}</td><td class="n">${fs(a.comfort)}</td><td>${good?'<span class="okc">yes</span>':'<span class="warn">no</span>'}</td></tr>`;}).join("");
  $("#s-alt tbody").querySelectorAll("tr").forEach(tr=>tr.onclick=()=>{const k=+tr.dataset.n;S.st.pick=k===auto?null:k;S.st.pickFor=c.H;draw();});
  drawCut(s,c,nStr);}
function drawCut(s,c,nStr){if(!s){$("#c-steps").innerHTML="";$("#c-list").innerHTML='<p class="note">Fill in the Stringer tab first.</p>';return;}
  const R=fs(s.r),T=fs(s.t),D=fs(s.d),stock=STOCK[s.W]||"board",even=Math.abs(s.r*16-Math.round(s.r*16))<0.03;
  $("#c-steps").innerHTML=[
   `Pick the straightest ${stock}, at least <b>${ftin(s.boardLen)}</b> long (a <b>${buyLen(s.boardLen)}-foot</b> board). Lay it crown up: the crowned edge becomes the notched top edge.`,
   `Set the stair gauges on the framing square at <b>${R}</b> on the tongue (rise) and <b>${T}</b> on the blade (run).`+(even?"":` The exact riser is ${s.r.toFixed(3)}″, between sixteenths: check that the last mark lands on the total rise and split any difference over the steps.`),
   `Starting at the bottom end, mark <b>${s.n}</b> risers and <b>${s.treads}</b> treads along the top edge, sliding the square up to each mark.`,
   `Extend the bottom riser line down and draw the <b>level cut</b> square to it.`+(s.d>0?` Then take <b>${D}</b> off the bottom (the thickness of a tread), so the first riser on the stringer is <b>${fs(s.firstRiser)}</b>. With treads on, every step comes out ${R}.`:""),
   `At the top, draw the <b>plumb cut</b> where the stringer meets the header or rim joist.`+(s.d>0?` With the bottom shortened, the stringer's top sits ${D} below the finished upper floor and the top tread lands one riser below it.`:""),
   `Check the wood left between each inside corner and the bottom edge: <b>${fs(s.throat)}</b>`+(s.throat<5?' <span class="warn">is under 5″. Use wider stock, a lower riser, or solid (uncut) stringers with cleats or hangers for the treads.</span>':"."),
   `Cut the notches with a circular saw, stopping at the lines, and finish each inside corner with a handsaw or jigsaw. Cutting past the line weakens the stringer.`,
   `Test-fit the first stringer, then use it as the pattern for the rest.`].map(x=>"<li>"+x+"</li>").join("");
  const w=c.width,L=[["Stringers",(nStr||"—")+" × "+buyLen(s.boardLen)+"-ft "+stock]];
  if(isFinite(w)){L.push(["Treads",s.treads+" × "+fs(w)+" long, "+fs(s.t+c.nose)+" deep (run plus nosing)"]);
    L.push(["Riser boards, if closed",s.n+" × "+fs(w)+" long: the bottom one "+fs(s.firstRiser)+", the rest "+fs(s.r)+" (less the tread thickness)"]);}
  $("#c-list").innerHTML=rows(L)+'<p class="note">A tread that deep usually takes two boards: two 2×6 make 11″, a 2×12 makes 11¼″.</p>';}
function drawBals(){const stairMode=$("#b-where").value==="stair",limit=stairMode?4.375:4;
  showParsed("b-span","type a measurement, like 70 1/2");showParsed("bw","like 1 1/2");showParsed("b-gap","like 3 3/4");
  const span=val("b-span"),w=val("bw"),g=val("b-gap"),sec=Math.max(1,Math.round(+$("#b-sec").value||1));
  const b=balusters(span,w,g);
  if(!b||span<=w){$("#b-out").innerHTML='<p class="note">Fill in the span between posts, the baluster width and the widest gap.</p>';$("#b-fig").innerHTML="";$("#b-marks").innerHTML="";$("#b-alt tbody").innerHTML="";$("#b-stair").hidden=true;return;}
  const tot=b.n*sec,spare=Math.ceil(tot/10);
  const slope=stairMode&&lastStair?lastStair.diag/lastStair.t:1;
  $("#b-out").innerHTML=`<div class="big">${b.n} balusters<small>per section</small></div>`+
   rows([["Gap between balusters, and at each post",frac(b.gap)],["On center",frac(b.oc)],["First baluster's near edge, from the post",fs(b.gap)],
     ...(stairMode&&lastStair?[["Along the sloped rail ("+deg(lastStair.ang)+"), on center",fs(b.oc*slope)]]:[]),
     ...(sec>1?[["For "+sec+" sections",tot+" balusters"]]:[]),["Buy, with about 1 spare in 10",(tot+spare)+" balusters"]])+
   `<div class="rows ck"><div><span>Gap ${fs(b.gap)}: a ${fs(limit)} ball must not pass (IRC R312.1.3${stairMode?", stair guards":""})</span><b class="${b.gap<limit-1e-9?"okc":"warn"}">${b.gap<limit-1e-9?"✓":"too wide"}</b></div>`+
   (g>=limit?`<div><span>Widest gap you want is ${fs(g)}: set it under ${fs(limit)} so the gaps pass</span><b class="warn">check</b></div>`:"")+`</div>`+
   `<p class="note">Cut a spacer block exactly ${fs(b.gap)} wide and set each baluster against it. Check every few balusters against the marks below so small errors don't add up. Deck guards are required where the deck is more than 30″ above grade: at least 36″ high under the IRC, 42″ under the IBC.</p>`;
  $("#b-fig").innerHTML=drawBal(b);
  $("#b-marks-sub").textContent=stairMode?"Center of each baluster, measured level from the inside face of the lower post. Plumb each baluster from its mark.":"Center of each baluster, measured from the inside face of the left post.";
  $("#b-marks").innerHTML=b.centers.map((c,i)=>`<li><small>${i+1}</small>${fs(c)}</li>`).join("");
  const alts=[];for(let k=Math.max(0,b.n-2);k<=b.n+2;k++)alts.push(balLayout(span,w,k));
  $("#b-alt tbody").innerHTML=alts.filter(a=>a.gap>0).map(a=>`<tr class="${a.n===b.n?"pick":""}"><td class="n">${a.n}</td><td class="n">${fs(a.gap)}</td><td class="n">${fs(a.oc)}</td><td>${a.gap<limit-1e-9?'<span class="okc">yes</span>':'<span class="warn">no</span>'}</td></tr>`).join("");
  const st=$("#b-stair");st.hidden=!stairMode;
  if(stairMode){if(!lastStair){st.innerHTML='<p class="note">Fill in the Stringer tab to see balusters per tread.</p>';}
    else{const t=lastStair.t,k=Math.max(1,Math.ceil(t/(w+Math.min(g,limit-0.01))-1e-9)),gt=t/k-w;
      st.innerHTML=`<h2>Balusters set on the treads</h2>`+rows([["Per tread ("+fs(t)+" run)",String(k)],["Gap",frac(gt)],["Centers, from the riser face",Array.from({length:k},(_,i)=>fs(gt/2+w/2+i*(w+gt))).join(", ")],["For "+lastStair.treads+" treads",String(k*lastStair.treads)]])+
      `<p class="note">${gt<limit?"":'<span class="warn">Gap is over '+fs(limit)+'. </span>'}The triangle under the bottom rail, between tread and riser, must not pass a 6″ ball (IRC R312.1.3).</p>`;}}}
function draw(){IDS.forEach(id=>S.st[id]=$("#"+id).value);drawStair();drawBals();save();}
IDS.forEach(id=>$("#"+id).addEventListener("input",()=>{if(id==="s-rise")S.st.pick=null;draw();}));
$("#b-where").addEventListener("change",draw);
chips("#b-chips",draw);
draw();
window.__alx={parseIn,frac,ftin,pickRisers,stair,checks,stringerCount,buyLen,balusters,balLayout};
'''

footer = '''<p>Rules: IRC R311.7 stairs and R312 guards (homes; decks follow them, see AWC DCA 6) and IBC 1011.5 (other buildings). Drawings are to scale. Wood left under the notches is the stock width less rise × run ÷ the diagonal of one step; DCA 6 asks for at least 5 inches on notched deck stringers. Balusters are spaced evenly with a full gap at each post.</p>
<p>For the angle of a ramp or roof, use Triangle solver and roof pitch under Everyday.</p>'''

page("pages/stairs.html", "Stairs and railings",
     "Lay out a notched stair stringer from the total rise, and space balusters evenly between posts, with checks against the building code.",
     [("st", "Stringer"), ("cut", "Layout and cut list"), ("bal", "Balusters")],
     sections, script, footer, "alx-stairs")
html = open("pages/stairs.html", encoding="utf-8").read().replace("</head>", EXTRA + "\n</head>", 1)
open("pages/stairs.html", "w", encoding="utf-8").write(html)
print("stairs ok")
