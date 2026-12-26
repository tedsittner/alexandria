from shell import page

UNITS = '''<option value="in">inches</option><option value="ft" selected>feet</option><option value="yd">yards</option><option value="mi">miles</option>
<option value="mm">millimeters</option><option value="cm">centimeters</option><option value="m">meters</option><option value="km">kilometers</option>'''

EXTRA = '''<style>
.shp{display:grid;grid-template-columns:minmax(150px,200px) minmax(0,1fr);gap:14px;align-items:start}
@media (max-width:520px){.shp{grid-template-columns:1fr}.fig{max-width:240px;justify-self:center;width:100%}}
.fig{border:1px solid var(--line);border-radius:8px;background:var(--bg);padding:8px;color:var(--ink)}
.fig svg{display:block;width:100%;height:auto;max-height:190px}
.fig .dim{fill:none;stroke:var(--tape);stroke-width:2;stroke-dasharray:5 4}
.fig text{font:600 13px var(--f-body);fill:var(--ink)}
.fig .sh{fill:var(--tint);stroke:currentColor;stroke-width:2;stroke-linejoin:round}
.fig .ln{fill:none;stroke:currentColor;stroke-width:1.6}
.fig .hid{fill:none;stroke:currentColor;stroke-width:1.2;stroke-dasharray:4 4;opacity:.6}
.fx{font:500 .84rem/1.5 var(--f-num);color:var(--muted);margin:0;white-space:pre-wrap}
.conv{font-size:.84rem;color:var(--muted);margin:0}
.conv b{font-family:var(--f-num);color:var(--ink);font-weight:600}
</style>'''

sections = {
"flat": '''
<h2>Flat shapes: area and perimeter</h2>
<p class="sub">Pick a shape, enter its measurements in one unit, and read the area, the distance around (perimeter or circumference) and the other dimensions.</p>
<div class="chips" id="flat-pick" role="group" aria-label="Shape"></div>
<div class="shp"><div class="fig" id="flat-fig" aria-hidden="true"></div>
 <div style="display:grid;gap:10px"><div class="grid" id="flat-in"></div>
 <label for="flat-u" style="max-width:220px">Measurements in<select id="flat-u">''' + UNITS + '''</select></label></div></div>
<div class="out" id="flat-out"></div>
''',
"solid": '''
<h2>Solids: volume and surface area</h2>
<p class="sub">Pick a shape, enter its measurements in one unit, and read the volume (also as gallons, liters and cubic yards) and the surface area. Round shapes take diameters, since that's what a tape measures.</p>
<div class="chips" id="solid-pick" role="group" aria-label="Shape"></div>
<div class="shp"><div class="fig" id="solid-fig" aria-hidden="true"></div>
 <div style="display:grid;gap:10px"><div class="grid" id="solid-in"></div>
 <label for="solid-u" style="max-width:220px">Measurements in<select id="solid-u">''' + UNITS + '''</select></label></div></div>
<div class="out" id="solid-out"></div>
''',
"tri": '''
<h2>Right triangle: any two values</h2>
<p class="sub">Fill in any two of the four boxes and leave the others empty: rafters, ramps, ladders, braces, or a roof pitch from rise and run.</p>
<div class="shp"><div class="fig" id="rt-fig" aria-hidden="true"></div>
 <div style="display:grid;gap:10px"><div class="grid">
  <label for="rt-a">Rise (side a)<input id="rt-a" type="number" inputmode="decimal" min="0" step="any" value="6"></label>
  <label for="rt-b">Run (side b)<input id="rt-b" type="number" inputmode="decimal" min="0" step="any" value="12"></label>
  <label for="rt-c">Slope length (hypotenuse c)<input id="rt-c" type="number" inputmode="decimal" min="0" step="any" value=""></label>
  <label for="rt-A">Angle at the run's end (A, degrees)<input id="rt-A" type="number" inputmode="decimal" min="0" max="90" step="any" value=""></label>
 </div>
 <label for="rt-u" style="max-width:220px">Measurements in<select id="rt-u">''' + UNITS + '''</select></label></div></div>
<div class="chips"><button type="button" id="rt-clear">Clear all four</button></div>
<div class="out" id="rt-out"></div>
<h2>Any triangle</h2>
<p class="sub">Choose what you know. Sides a, b and c lie opposite angles A, B and C.</p>
<div class="chips" id="tr-mode" role="group" aria-label="What you know">
 <button type="button" data-m="sss">Three sides</button><button type="button" data-m="sas">Two sides and the angle between</button>
 <button type="button" data-m="asa">Two angles and the side between</button><button type="button" data-m="aas">Two angles and another side</button></div>
<div class="shp"><div class="fig" id="tr-fig" aria-hidden="true"></div>
 <div style="display:grid;gap:10px"><div class="grid" id="tr-in"></div>
 <label for="tr-u" style="max-width:220px">Measurements in<select id="tr-u">''' + UNITS + '''</select></label></div></div>
<div class="out" id="tr-out"></div>
''',
}

script = r'''
const PI=Math.PI,R2D=180/PI,D2R=PI/180,sq=x=>x*x,sqrt=Math.sqrt;
/* ---------- units ---------- */
const M={in:.0254,ft:.3048,yd:.9144,mi:1609.344,mm:.001,cm:.01,m:1,km:1000};
const NAME={in:"in",ft:"ft",yd:"yd",mi:"mi",mm:"mm",cm:"cm",m:"m",km:"km"};
const METRIC=u=>["mm","cm","m","km"].includes(u);
function g(x){if(!isFinite(x))return "—";const a=Math.abs(x);
  if(a>=1e5)return x.toLocaleString("en-US",{maximumFractionDigits:0});
  if(a>=100)return x.toLocaleString("en-US",{maximumFractionDigits:1});
  if(a===0)return "0";return x.toLocaleString("en-US",{maximumSignificantDigits:4});}
const L=(x,u)=>g(x)+" "+NAME[u],A2=(x,u)=>g(x)+" "+NAME[u]+"²",V3=(x,u)=>g(x)+" "+NAME[u]+"³",DEG=x=>g(x)+"°";
function convLen(x,u){const m=x*M[u];return (METRIC(u)?[[m/.3048,"ft"],[m/.0254,"in"]]:[[m,"m"],[m*100,"cm"]]).map(([v,n])=>`<b>${g(v)}</b> ${n}`).join(" · ");}
function convArea(x,u){const m2=x*sq(M[u]);const l=METRIC(u)?[[m2,"m²"],[m2/1e4,"hectares"],[m2/sq(.3048),"ft²"],[m2/4046.8564224,"acres"]]
  :[[m2/sq(.3048),"ft²"],[m2/sq(.9144),"yd²"],[m2/4046.8564224,"acres"],[m2,"m²"]];
  return l.filter(([v,n])=>n!==NAME[u]+"²"&&!(/acres|hectares/.test(n)&&v<.005)).map(([v,n])=>`<b>${g(v)}</b> ${n}`).join(" · ");}
function convVol(x,u){const m3=x*Math.pow(M[u],3);const l=[[m3/.003785411784,"US gallons"],[m3*1000,"liters"],[m3/Math.pow(.9144,3),"cubic yards"],
  [m3/Math.pow(.3048,3),"ft³"],[m3,"m³"]];
  return l.filter(([v,n])=>n!==NAME[u]+"³").map(([v,n])=>`<b>${g(v)}</b> ${n}`).join(" · ");}

/* ---------- drawings (schematic; the triangles are drawn to scale) ---------- */
const svg=(b,w=200,h=140)=>`<svg viewBox="0 0 ${w} ${h}" role="img">${b}</svg>`;
const T=(x,y,s,a="middle")=>`<text x="${x}" y="${y}" text-anchor="${a}">${s}</text>`;
const FIG={
 square:svg(`<rect class="sh" x="55" y="25" width="90" height="90"/>${T(100,132,"side")}<line class="dim" x1="55" y1="115" x2="145" y2="25"/>${T(118,64,"d")}`),
 rect:svg(`<rect class="sh" x="25" y="35" width="150" height="75"/>${T(100,128,"length")}${T(185,77,"width","start").replace('x="185"','x="179"')}`,220),
 circle:svg(`<circle class="sh" cx="100" cy="70" r="55"/><line class="dim" x1="100" y1="70" x2="155" y2="70"/>${T(128,64,"r")}<line class="ln" x1="45" y1="70" x2="100" y2="70" stroke-dasharray="2 3"/>${T(72,88,"d")}`),
 tribh:svg(`<polygon class="sh" points="25,115 175,115 120,25"/><line class="dim" x1="120" y1="25" x2="120" y2="115"/>${T(100,133,"base")}${T(126,76,"h","start")}`),
 trisss:svg(`<polygon class="sh" points="25,115 175,115 120,25"/>${T(100,133,"a")}${T(62,64,"b")}${T(158,66,"c")}`),
 para:svg(`<polygon class="sh" points="20,110 140,110 180,30 60,30"/><line class="dim" x1="60" y1="30" x2="60" y2="110"/>${T(80,128,"base")}${T(66,76,"h","start")}${T(172,76,"side","start").replace('x="172"','x="166"')}`,220),
 trap:svg(`<polygon class="sh" points="15,110 185,110 140,30 60,30"/><line class="dim" x1="60" y1="30" x2="60" y2="110"/>${T(100,24,"top a")}${T(100,128,"bottom b")}${T(66,76,"h","start")}`),
 ellipse:svg(`<ellipse class="sh" cx="100" cy="70" rx="80" ry="45"/><line class="dim" x1="20" y1="70" x2="180" y2="70"/><line class="dim" x1="100" y1="25" x2="100" y2="115"/>${T(140,64,"length")}${T(106,40,"width","start")}`),
 poly:svg(`<polygon class="sh" points="100,20 152,45 152,95 100,120 48,95 48,45"/>${T(100,136,"n sides of length s")}${T(162,74,"s","start")}`),
 sector:svg(`<path class="sh" d="M40,110 L170,110 A130,130 0 0 0 132,18 Z"/>${T(105,126,"r")}${T(62,104,"θ")}${T(162,58,"arc","start")}`),
 ring:svg(`<circle class="sh" cx="100" cy="70" r="58"/><circle cx="100" cy="70" r="30" fill="var(--bg)" stroke="currentColor" stroke-width="2"/><line class="dim" x1="42" y1="70" x2="158" y2="70"/>${T(100,64,"d")}${T(100,138,"outer D")}`),
 cube:svg(`<polygon class="sh" points="50,50 130,50 130,125 50,125"/><polygon class="sh" points="50,50 80,25 160,25 130,50"/><polygon class="sh" points="130,50 160,25 160,100 130,125"/>${T(90,140,"side")}`),
 box:svg(`<polygon class="sh" points="30,55 140,55 140,120 30,120"/><polygon class="sh" points="30,55 65,28 175,28 140,55"/><polygon class="sh" points="140,55 175,28 175,93 140,120"/>${T(85,136,"length")}${T(180,64,"height","start")}${T(168,44,"width","start").replace('x="168"','x="166"')}`,230,145),
 cyl:svg(`<ellipse class="sh" cx="100" cy="115" rx="55" ry="14"/><rect x="45" y="30" width="110" height="85" fill="var(--tint)" stroke="none"/><line class="ln" x1="45" y1="30" x2="45" y2="115"/><line class="ln" x1="155" y1="30" x2="155" y2="115"/><ellipse class="sh" cx="100" cy="30" rx="55" ry="14"/><line class="dim" x1="45" y1="30" x2="155" y2="30"/>${T(100,24,"diameter")}${T(162,76,"height","start")}`,230,140),
 cone:svg(`<polygon class="sh" points="45,115 155,115 100,20"/><ellipse class="sh" cx="100" cy="115" rx="55" ry="13"/><line class="dim" x1="100" y1="20" x2="100" y2="115"/>${T(106,72,"h","start")}${T(100,140,"diameter")}`,200,145),
 frust:svg(`<polygon class="sh" points="30,115 170,115 140,30 60,30"/><ellipse class="sh" cx="100" cy="115" rx="70" ry="13"/><ellipse class="sh" cx="100" cy="30" rx="40" ry="9"/><line class="dim" x1="100" y1="30" x2="100" y2="115"/>${T(100,16,"top diameter")}${T(100,141,"bottom diameter")}${T(106,76,"h","start")}`,200,148),
 sphere:svg(`<circle class="sh" cx="100" cy="70" r="55"/><ellipse class="hid" cx="100" cy="70" rx="55" ry="14"/><line class="dim" x1="45" y1="70" x2="155" y2="70"/>${T(100,64,"d")}`),
 dome:svg(`<path class="sh" d="M40,105 A60,60 0 0 1 160,105 Z"/><ellipse class="hid" cx="100" cy="105" rx="60" ry="12"/><line class="dim" x1="40" y1="105" x2="160" y2="105"/>${T(100,132,"diameter")}`),
 pyr:svg(`<polygon class="sh" points="30,110 130,110 100,20"/><polygon class="sh" points="130,110 175,85 100,20"/><polygon class="hid" points="30,110 75,85 175,85"/><line class="dim" x1="100" y1="20" x2="100" y2="98"/>${T(80,128,"length")}${T(160,108,"width","start")}${T(106,60,"h","start")}`,220,140),
 prism:svg(`<polygon class="sh" points="25,115 85,115 55,55"/><polygon class="sh" points="85,115 175,95 145,35 55,55"/><polygon class="hid" points="25,115 115,95 175,95"/>${T(55,132,"a")}${T(30,82,"b")}${T(80,80,"c","start")}${T(140,122,"length")}`,200,140),
 torus:svg(`<ellipse class="sh" cx="100" cy="70" rx="85" ry="45"/><ellipse cx="100" cy="66" rx="40" ry="15" fill="var(--bg)" stroke="currentColor" stroke-width="2"/><line class="dim" x1="15" y1="70" x2="185" y2="70"/>${T(100,134,"outside D, tube d")}`),
 ellips:svg(`<ellipse class="sh" cx="100" cy="70" rx="80" ry="48"/><ellipse class="hid" cx="100" cy="70" rx="80" ry="16"/><line class="dim" x1="20" y1="70" x2="180" y2="70"/><line class="dim" x1="100" y1="22" x2="100" y2="118"/>${T(150,64,"length")}${T(106,38,"height","start")}${T(100,134,"width: front to back")}`),
};

/* ---------- shapes: inputs [id, label, default], and the calculation ---------- */
// calc(v) returns {main:[label, value, kind], rows:[[label, value, kind]], fx:"formulas", note?}
// kinds: L length, A area, V volume, D degrees, N plain number
const FLAT=[
 {id:"square",n:"Square",in:[["s","Side",10]],calc:v=>({main:["Area",sq(v.s),"A"],rows:[["Perimeter",4*v.s,"L"],["Diagonal",v.s*Math.SQRT2,"L"]],fx:"A = s²\nP = 4s\nd = s√2"})},
 {id:"rect",n:"Rectangle",in:[["l","Length",12],["w","Width",8]],calc:v=>({main:["Area",v.l*v.w,"A"],rows:[["Perimeter",2*(v.l+v.w),"L"],["Diagonal",Math.hypot(v.l,v.w),"L"]],fx:"A = l × w\nP = 2(l + w)\nd = √(l² + w²)"})},
 {id:"circle",n:"Circle",in:[["k","I know the",null,["Diameter","Radius","Circumference","Area"]],["x","Value",10]],calc:v=>{
   const r=v.k==="Radius"?v.x:v.k==="Diameter"?v.x/2:v.k==="Circumference"?v.x/(2*PI):sqrt(v.x/PI);
   return {main:["Area",PI*r*r,"A"],rows:[["Circumference",2*PI*r,"L"],["Diameter",2*r,"L"],["Radius",r,"L"]],fx:"A = πr²\nC = 2πr = πd"};}},
 {id:"tribh",n:"Triangle (base, height)",in:[["b","Base",10],["h","Height",6]],calc:v=>({main:["Area",v.b*v.h/2,"A"],rows:[],fx:"A = ½ × base × height",
   note:"For the perimeter and angles, use Triangle (3 sides) or the Triangles tab."})},
 {id:"trisss",n:"Triangle (3 sides)",in:[["a","Side a",7],["b","Side b",8],["c","Side c",9]],calc:v=>{const t=triSSS(v.a,v.b,v.c);if(!t)return {err:"These three sides can't make a triangle: each side must be shorter than the other two together."};
   return {main:["Area",t.area,"A"],rows:[["Perimeter",v.a+v.b+v.c,"L"],["Angle A (opposite a)",t.A,"D"],["Angle B (opposite b)",t.B,"D"],["Angle C (opposite c)",t.C,"D"],["Height onto side a",2*t.area/v.a,"L"]],
   fx:"s = (a + b + c) / 2\nA = √(s(s−a)(s−b)(s−c))   (Heron)"};}},
 {id:"para",n:"Parallelogram",in:[["b","Base",12],["h","Height",6],["s","Slanted side",7]],calc:v=>v.s<v.h?{err:"The slanted side can't be shorter than the height."}:
   ({main:["Area",v.b*v.h,"A"],rows:[["Perimeter",2*(v.b+v.s),"L"],["Corner angle",Math.asin(v.h/v.s)*R2D,"D"]],fx:"A = base × height\nP = 2(base + side)"})},
 {id:"trap",n:"Trapezoid",in:[["a","Top (a)",6],["b","Bottom (b)",10],["h","Height",4],["c","Left side (blank: equal sides)",""],["d","Right side (blank: equal sides)",""]],calc:v=>{
   const eq=sqrt(sq(v.h)+sq((v.b-v.a)/2)),c=isFinite(v.c)?v.c:eq,d=isFinite(v.d)?v.d:eq;
   return {main:["Area",(v.a+v.b)/2*v.h,"A"],rows:[["Perimeter",v.a+v.b+c+d,"L"]].concat(isFinite(v.c)&&isFinite(v.d)?[]:[["Each slanted side (equal)",eq,"L"]]),
   fx:"A = ½(a + b) × h\nP = a + b + c + d",note:isFinite(v.c)&&isFinite(v.d)?"":"Slanted sides left blank are worked out assuming both are the same length."};}},
 {id:"ellipse",n:"Ellipse (oval)",in:[["l","Length (long way)",12],["w","Width (short way)",8]],calc:v=>{const a=v.l/2,b=v.w/2,h=sq(a-b)/sq(a+b);
   return {main:["Area",PI*a*b,"A"],rows:[["Perimeter (very close)",PI*(a+b)*(1+3*h/(10+sqrt(4-3*h))),"L"]],fx:"A = π × (length/2) × (width/2)\nP ≈ π(a + b)(1 + 3h / (10 + √(4 − 3h))), h = (a−b)²/(a+b)²   (Ramanujan)"};}},
 {id:"poly",n:"Regular polygon",in:[["n","Number of sides",6],["s","Side length",5]],calc:v=>{const n=Math.round(v.n);if(n<3)return {err:"A polygon needs at least 3 sides."};
   const ap=v.s/(2*Math.tan(PI/n)),cr=v.s/(2*Math.sin(PI/n));
   return {main:["Area",n*v.s*ap/2,"A"],rows:[["Perimeter",n*v.s,"L"],["Center to a side's middle (apothem)",ap,"L"],["Center to a corner",cr,"L"],["Width across corners",2*cr,"L"],["Width across flats",2*ap,"L"],["Inside angle at each corner",(n-2)*180/n,"D"]],
   fx:"A = ½ × perimeter × apothem\napothem = s / (2 tan(180°/n))"};}},
 {id:"sector",n:"Sector (pie slice) and arc",in:[["r","Radius",10],["t","Angle (degrees)",60]],calc:v=>{const t=v.t*D2R;
   return {main:["Area",v.r*v.r*t/2,"A"],rows:[["Arc length",v.r*t,"L"],["Perimeter (arc + 2 radii)",v.r*t+2*v.r,"L"],["Straight chord across the ends",2*v.r*Math.sin(t/2),"L"]],fx:"A = (θ/360) × πr²\narc = (θ/360) × 2πr\nchord = 2r sin(θ/2)"};}},
 {id:"ring",n:"Ring (washer, pipe wall)",in:[["D","Outside diameter",10],["d","Inside diameter",8]],calc:v=>v.d>=v.D?{err:"The inside diameter must be smaller than the outside."}:
   ({main:["Area",PI*(sq(v.D)-sq(v.d))/4,"A"],rows:[["Outside circumference",PI*v.D,"L"],["Inside circumference",PI*v.d,"L"],["Wall thickness",(v.D-v.d)/2,"L"]],fx:"A = π(D² − d²) / 4"})},
];
const SOLID=[
 {id:"cube",n:"Cube",in:[["s","Side",3]],calc:v=>({main:["Volume",v.s**3,"V"],rows:[["Surface area",6*sq(v.s),"A"],["Corner-to-corner diagonal",v.s*sqrt(3),"L"]],fx:"V = s³\nSA = 6s²"})},
 {id:"box",n:"Box",in:[["l","Length",10],["w","Width",4],["h","Height",3]],calc:v=>({main:["Volume",v.l*v.w*v.h,"V"],rows:[["Surface area",2*(v.l*v.w+v.l*v.h+v.w*v.h),"A"],["Corner-to-corner diagonal",sqrt(sq(v.l)+sq(v.w)+sq(v.h)),"L"]],fx:"V = l × w × h\nSA = 2(lw + lh + wh)"})},
 {id:"cyl",n:"Cylinder (tank, pipe)",in:[["d","Diameter",6],["h","Height or length",8]],calc:v=>{const r=v.d/2;
   return {main:["Volume",PI*r*r*v.h,"V"],rows:[["Side area",2*PI*r*v.h,"A"],["Total surface (with both ends)",2*PI*r*v.h+2*PI*r*r,"A"],["Each end",PI*r*r,"A"]],fx:"V = πr²h\nside = 2πrh\ntotal = 2πrh + 2πr²"};}},
 {id:"cone",n:"Cone (pile, funnel)",in:[["d","Base diameter",10],["h","Height",4]],calc:v=>{const r=v.d/2,s=Math.hypot(r,v.h);
   return {main:["Volume",PI*r*r*v.h/3,"V"],rows:[["Slant height",s,"L"],["Sloped surface",PI*r*s,"A"],["Total surface (with base)",PI*r*s+PI*r*r,"A"],["Side slope from level",Math.atan(v.h/r)*R2D,"D"]],fx:"V = ⅓πr²h\nslant = √(r² + h²)\nsloped surface = πr × slant"};}},
 {id:"frust",n:"Frustum (bucket, bin)",in:[["D","Bottom diameter",12],["d","Top diameter",10],["h","Height",14]],calc:v=>{const R=v.D/2,r=v.d/2,s=Math.hypot(R-r,v.h);
   return {main:["Volume",PI*v.h*(R*R+R*r+r*r)/3,"V"],rows:[["Slant height",s,"L"],["Sloped side",PI*(R+r)*s,"A"],["Total surface (both ends)",PI*(R+r)*s+PI*(R*R+r*r),"A"]],fx:"V = ⅓πh(R² + Rr + r²)\nside = π(R + r) × slant"};}},
 {id:"sphere",n:"Sphere (ball)",in:[["k","I know the",null,["Diameter","Radius","Circumference"]],["x","Value",10]],calc:v=>{
   const r=v.k==="Radius"?v.x:v.k==="Diameter"?v.x/2:v.x/(2*PI);
   return {main:["Volume",4/3*PI*r**3,"V"],rows:[["Surface area",4*PI*r*r,"A"],["Diameter",2*r,"L"],["Circumference",2*PI*r,"L"]],fx:"V = ⁴⁄₃πr³\nSA = 4πr²"};}},
 {id:"dome",n:"Hemisphere (dome, bowl)",in:[["d","Diameter",10]],calc:v=>{const r=v.d/2;
   return {main:["Volume",2/3*PI*r**3,"V"],rows:[["Curved surface",2*PI*r*r,"A"],["Floor (flat base)",PI*r*r,"A"],["Height",r,"L"]],fx:"V = ⅔πr³\ncurved = 2πr²"};}},
 {id:"pyr",n:"Pyramid (rectangular base)",in:[["l","Base length",10],["w","Base width",10],["h","Height",8]],calc:v=>{const sl=Math.hypot(v.h,v.w/2),sw=Math.hypot(v.h,v.l/2),lat=v.l*sl+v.w*sw;
   return {main:["Volume",v.l*v.w*v.h/3,"V"],rows:[["Sloped faces",lat,"A"],["Total surface (with base)",lat+v.l*v.w,"A"],["Slant height of the length faces",sl,"L"],["Corner edge",sqrt(sq(v.h)+sq(v.l/2)+sq(v.w/2)),"L"]],fx:"V = ⅓ × l × w × h"};}},
 {id:"prism",n:"Triangular prism (A-frame, trough)",in:[["a","Triangle side a",8],["b","Triangle side b",6],["c","Triangle side c",6],["L","Length",20]],calc:v=>{const t=triSSS(v.a,v.b,v.c);
   if(!t)return {err:"These three sides can't make a triangle."};
   return {main:["Volume",t.area*v.L,"V"],rows:[["End triangle area",t.area,"A"],["Total surface",2*t.area+(v.a+v.b+v.c)*v.L,"A"],["Height of the end over side a",2*t.area/v.a,"L"]],fx:"V = (end triangle area) × length\nend area by Heron's formula"};}},
 {id:"torus",n:"Torus (ring, tire tube)",in:[["D","Outside diameter",30],["d","Tube diameter",6]],calc:v=>{if(v.d*2>=v.D)return {err:"The tube diameter must be less than half the outside diameter."};
   const R=(v.D-v.d)/2,r=v.d/2;return {main:["Volume",2*PI*PI*R*r*r,"V"],rows:[["Surface area",4*PI*PI*R*r,"A"],["Hole diameter",v.D-2*v.d,"L"]],fx:"V = 2π²Rr²\nSA = 4π²Rr\nR = (D − d)/2, r = d/2"};}},
 {id:"ellips",n:"Ellipsoid (egg, oval tank)",in:[["l","Length",12],["w","Width",8],["h","Height",6]],calc:v=>{const a=v.l/2,b=v.w/2,c=v.h/2,p=1.6075;
   return {main:["Volume",4/3*PI*a*b*c,"V"],rows:[["Surface area (within about 1%)",4*PI*Math.pow((Math.pow(a*b,p)+Math.pow(a*c,p)+Math.pow(b*c,p))/3,1/p),"A"]],fx:"V = ⁴⁄₃π × (l/2)(w/2)(h/2)\nSA ≈ 4π((aᵖbᵖ + aᵖcᵖ + bᵖcᵖ)/3)^(1/p), p = 1.6075"};}},
];

/* ---------- shared triangle maths ---------- */
function triSSS(a,b,c){if(!(a>0&&b>0&&c>0)||a+b<=c||a+c<=b||b+c<=a)return null;
  const s=(a+b+c)/2,area=sqrt(s*(s-a)*(s-b)*(s-c)),cl=x=>Math.min(1,Math.max(-1,x));
  const A=Math.acos(cl((b*b+c*c-a*a)/(2*b*c)))*R2D,B=Math.acos(cl((a*a+c*c-b*b)/(2*a*c)))*R2D;return {a,b,c,A,B,C:180-A-B,area};}
function solveTri(m,v){ // returns {a,b,c,A,B,C,area} or {err}
  if(m==="sss")return triSSS(v.a,v.b,v.c)||{err:"These three sides can't make a triangle: each side must be shorter than the other two together."};
  if(m==="sas"){if(!(v.C>0&&v.C<180))return {err:"The angle must be between 0° and 180°."};
    const c=sqrt(v.a*v.a+v.b*v.b-2*v.a*v.b*Math.cos(v.C*D2R));return triSSS(v.a,v.b,c);}
  const A=v.A,B=v.B;if(!(A>0&&B>0&&A+B<180))return {err:"The two angles must add up to less than 180°."};
  const C=180-A-B;let k;               // law of sines: side / sin(opposite angle) = k
  if(m==="asa")k=v.c/Math.sin(C*D2R);  // side c lies between angles A and B
  else k=v.a/Math.sin(A*D2R);          // aas: side a, opposite angle A
  return triSSS(k*Math.sin(A*D2R),k*Math.sin(B*D2R),k*Math.sin(C*D2R));}
function rightTri(a,b,c,A){ // any two of rise a, run b, hypotenuse c, angle A (opposite a)
  const have=[a,b,c,A].filter(x=>isFinite(x)&&x>0).length;
  if(have<2)return {err:"Fill in any two of the four boxes."};
  if(have>2)return {err:"Fill in only two of the four boxes: clear the others (they're worked out for you)."};
  if(isFinite(A)&&!(A>0&&A<90))return {err:"The angle must be between 0° and 90°."};
  if(isFinite(a)&&isFinite(b)){c=Math.hypot(a,b);}
  else if(isFinite(c)&&isFinite(a)){if(a>=c)return {err:"The slope length must be longer than the rise."};b=sqrt(c*c-a*a);}
  else if(isFinite(c)&&isFinite(b)){if(b>=c)return {err:"The slope length must be longer than the run."};a=sqrt(c*c-b*b);}
  else if(isFinite(A)&&isFinite(a)){b=a/Math.tan(A*D2R);c=a/Math.sin(A*D2R);}
  else if(isFinite(A)&&isFinite(b)){a=b*Math.tan(A*D2R);c=b/Math.cos(A*D2R);}
  else if(isFinite(A)&&isFinite(c)){a=c*Math.sin(A*D2R);b=c*Math.cos(A*D2R);}
  A=Math.atan2(a,b)*R2D;return {a,b,c,A,B:90-A,area:a*b/2};}
function triSvg(t,labels,verts=["A","B","C"]){ // draw to scale: side c along the bottom from A to B, C above
  if(!t||t.err)return svg("");const W=220,H=150,pad=22;const Ax=0,Ay=0,Bx=t.c,By=0,Cx=t.b*Math.cos(t.A*D2R),Cy=t.b*Math.sin(t.A*D2R);
  const xs=[Ax,Bx,Cx],minX=Math.min(...xs),maxX=Math.max(...xs),sc=Math.min((W-2*pad)/(maxX-minX||1),(H-2*pad)/(Cy||1));
  const X=x=>pad+(x-minX)*sc,Y=y=>H-pad-y*sc,P=[[X(Ax),Y(Ay)],[X(Bx),Y(By)],[X(Cx),Y(Cy)]];
  const mid=(i,j,dx=0,dy=0)=>[(P[i][0]+P[j][0])/2+dx,(P[i][1]+P[j][1])/2+dy];
  const [m1,m2,m3]=[mid(0,1,0,16),mid(1,2,10,0),mid(0,2,-10,0)];
  return svg(`<polygon class="sh" points="${P.map(p=>p.join(",")).join(" ")}"/>`+
   T(m1[0],m1[1],labels[2])+T(m2[0],m2[1],labels[0],"start")+T(m3[0],m3[1],labels[1],"end")+
   T(P[0][0]-4,P[0][1]+14,verts[0],"end")+T(P[1][0]+4,P[1][1]+14,verts[1],"start")+T(P[2][0],P[2][1]-6,verts[2]),W,H);}

/* ---------- the shape tabs ---------- */
function fmt(kind,x,u){return kind==="L"?L(x,u):kind==="A"?A2(x,u):kind==="V"?V3(x,u):kind==="D"?DEG(x):g(x);}
function setupShapes(tab,list){
  S[tab]=S[tab]||{shape:list[0].id,v:{},u:"ft"};const st=S[tab];
  const pick=$("#"+tab+"-pick"),box=$("#"+tab+"-in"),usel=$("#"+tab+"-u");usel.value=st.u||"ft";
  pick.innerHTML=list.map(s=>`<button type="button" data-s="${s.id}">${s.n}</button>`).join("");
  function shape(){return list.find(s=>s.id===st.shape)||list[0];}
  function build(){const s=shape(),sv=st.v[s.id]||{};
    pick.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.s===s.id)));
    $("#"+tab+"-fig").innerHTML=FIG[s.id]||"";
    box.innerHTML=s.in.map(([k,lab,def,opts])=>{const id=tab+"-"+k,val=sv[k]!=null?sv[k]:def;
      return opts?`<label for="${id}">${lab}<select id="${id}">${opts.map(o=>`<option${o===val?" selected":""}>${o}</option>`).join("")}</select></label>`
       :`<label for="${id}">${lab}<input id="${id}" type="number" inputmode="decimal" min="0" step="any" value="${val==null?"":val}"></label>`;}).join("");
    box.querySelectorAll("input,select").forEach(e=>e.addEventListener("input",draw));draw();}
  function draw(){const s=shape(),u=usel.value,v={},sv={};st.u=u;
    s.in.forEach(([k,lab,def,opts])=>{const e=$("#"+tab+"-"+k);if(opts){v[k]=e.value;sv[k]=e.value;}else{v[k]=num(tab+"-"+k);sv[k]=e.value;}});
    st.v[s.id]=sv;save();const out=$("#"+tab+"-out");
    const need=s.in.filter(([k,lab,def,opts])=>!opts&&def!=="").some(([k])=>!(v[k]>0));
    if(need){out.innerHTML='<p class="note">Enter the measurements, all greater than zero.</p>';return;}
    const r=s.calc(v);if(r.err){out.innerHTML=`<p class="note warn">${r.err}</p>`;return;}
    const [ml,mv,mk]=r.main,conv=mk==="A"?convArea(mv,u):mk==="V"?convVol(mv,u):convLen(mv,u);
    out.innerHTML=`<div class="big">${fmt(mk,mv,u).replace(/ (\S+)$/,"<small>$1</small>")}</div><p class="conv">${ml}${conv?": also "+conv:""}</p>`+
      (r.rows.length?rows(r.rows.map(([l,x,k])=>[l,fmt(k,x,u)])):"")+(r.note?`<p class="note">${r.note}</p>`:"")+`<p class="fx">${r.fx}</p>`;}
  pick.querySelectorAll("button").forEach(b=>b.onclick=()=>{st.shape=b.dataset.s;save();build();});
  usel.addEventListener("input",draw);build();
  return {calc:(id,v)=>list.find(s=>s.id===id).calc(v)};}
const flat=setupShapes("flat",FLAT),solid=setupShapes("solid",SOLID);

/* ---------- triangles tab ---------- */
function drawRight(){const u=$("#rt-u").value,t=rightTri(num("rt-a"),num("rt-b"),num("rt-c"),num("rt-A"));S.rt={a:$("#rt-a").value,b:$("#rt-b").value,c:$("#rt-c").value,A:$("#rt-A").value,u};save();
  if(t.err){$("#rt-out").innerHTML=`<p class="note${/only two/.test(t.err)?" warn":""}">${t.err}</p>`;$("#rt-fig").innerHTML="";return;}
  $("#rt-fig").innerHTML=triSvg({a:t.a,b:t.c,c:t.b,A:t.A},["a (rise)","c","b (run)"],["A","C","B"]);
  $("#rt-out").innerHTML=`<div class="big">${g(12*t.a/t.b)}<small>in 12 pitch</small></div>`+rows([["Rise (a)",L(t.a,u)],["Run (b)",L(t.b,u)],["Slope length (c)",L(t.c,u)],
   ["Angle A (at the run's end)",DEG(t.A)],["Angle B (at the top)",DEG(t.B)],["Grade",g(100*t.a/t.b)+"%"],["Area",A2(t.area,u)],["Perimeter",L(t.a+t.b+t.c,u)]])+
   '<p class="fx">c² = a² + b²   (Pythagoras)\ntan A = a / b      pitch = 12 × rise / run</p>';}
if(S.rt)["a","b","c","A"].forEach(k=>{if(S.rt[k]!=null)$("#rt-"+k).value=S.rt[k];});if(S.rt&&S.rt.u)$("#rt-u").value=S.rt.u;
on(["rt-a","rt-b","rt-c","rt-A","rt-u"],drawRight);
$("#rt-clear").onclick=()=>{["a","b","c","A"].forEach(k=>$("#rt-"+k).value="");drawRight();};
const TRI_IN={sss:[["a","Side a",7],["b","Side b",8],["c","Side c",9]],sas:[["a","Side a",7],["b","Side b",8],["C","Angle C between them (degrees)",60]],
  asa:[["A","Angle A (degrees)",50],["B","Angle B (degrees)",60],["c","Side c, between A and B",10]],aas:[["A","Angle A (degrees)",50],["B","Angle B (degrees)",60],["a","Side a, opposite A",8]]};
S.tr=S.tr||{m:"sss",v:{},u:"ft"};
function buildTri(){const m=S.tr.m,sv=S.tr.v[m]||{};$("#tr-u").value=S.tr.u||"ft";
  document.querySelectorAll("#tr-mode button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.m===m)));
  $("#tr-in").innerHTML=TRI_IN[m].map(([k,lab,def])=>`<label for="tr-${k}">${lab}<input id="tr-${k}" type="number" inputmode="decimal" min="0" step="any" value="${sv[k]!=null?sv[k]:def}"></label>`).join("");
  $("#tr-in").querySelectorAll("input").forEach(e=>e.addEventListener("input",drawTri));drawTri();}
function drawTri(){const m=S.tr.m,u=$("#tr-u").value,v={},sv={};S.tr.u=u;
  TRI_IN[m].forEach(([k])=>{v[k]=num("tr-"+k);sv[k]=$("#tr-"+k).value;});S.tr.v[m]=sv;save();
  if(Object.values(v).some(x=>!(x>0))){$("#tr-out").innerHTML='<p class="note">Enter all three values, each greater than zero.</p>';$("#tr-fig").innerHTML="";return;}
  const t=solveTri(m,v);if(t.err){$("#tr-out").innerHTML=`<p class="note warn">${t.err}</p>`;$("#tr-fig").innerHTML="";return;}
  $("#tr-fig").innerHTML=triSvg(t,["a","b","c"]);
  $("#tr-out").innerHTML=`<div class="big">${A2(t.area,u).replace(/ (\S+)$/,"<small>$1</small>")}</div><p class="conv">Area: also ${convArea(t.area,u)}</p>`+
   rows([["Side a",L(t.a,u)],["Side b",L(t.b,u)],["Side c",L(t.c,u)],["Angle A",DEG(t.A)],["Angle B",DEG(t.B)],["Angle C",DEG(t.C)],["Perimeter",L(t.a+t.b+t.c,u)],
    ["Height onto side c",L(2*t.area/t.c,u)]])+'<p class="fx">a / sin A = b / sin B = c / sin C   (law of sines)\nc² = a² + b² − 2ab cos C   (law of cosines)</p>';}
document.querySelectorAll("#tr-mode button").forEach(b=>b.onclick=()=>{S.tr.m=b.dataset.m;save();buildTri();});
$("#tr-u").addEventListener("input",drawTri);
drawRight();buildTri();
window.__alx={flat:flat.calc,solid:solid.calc,triSSS,solveTri,rightTri,convVol,convArea};
'''

footer = '''<p>Results use the measurements exactly as entered; round the answer, not the inputs. Gallons are US gallons (231 cubic inches). The ellipse perimeter (Ramanujan's second formula) and the ellipsoid surface (Thomsen's formula) are close approximations; everything else is exact.</p>
<p>For liquid in a tank at a given depth, use Tank and cistern volume on the Water, wells and tanks calculators.</p>'''

page("pages/shapes.html", "Shapes: area and volume",
     "Area, perimeter and circumference of flat shapes; volume and surface area of solids; and a triangle solver for rafters, ramps and roof pitch.",
     [("flat", "Flat shapes"), ("solid", "Solids"), ("tri", "Triangles")],
     sections, script, footer, "alx-shapes")
html = open("pages/shapes.html", encoding="utf-8").read().replace("</head>", EXTRA + "\n</head>", 1)
open("pages/shapes.html", "w", encoding="utf-8").write(html)
print("shapes ok")
