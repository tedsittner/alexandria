/* Alexandria night sky: star chart (d3-celestial), tonight, moon, eclipses and meteor showers (Astronomy Engine).
   Everything is worked out on the tablet; nothing is fetched except the star data files beside this page. */
(function () {
"use strict";
var A = Astronomy;
var $ = function (s) { return document.querySelector(s); };
var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
var D2R = Math.PI / 180, R2D = 180 / Math.PI;

/* ------------------------------------------------------------------ settings */
var PLACES = [
  { name: "{{SITE_B}}", lat: {{HOME_B_LAT}}, lon: {{HOME_B_LON}}, elev: {{HOME_B_ELEV_M}} },   // site.local.env, filled in by install.sh
  { name: "{{SITE_A}}", lat: {{HOME_A_LAT}}, lon: {{HOME_A_LON}}, elev: {{HOME_A_ELEV_M}} }
  
];
var KEY = "alx-sky";
var SHOW0 = { lines: true, cnames: true, snames: true, planets: true, mw: true, dsos: false, ecl: false, bounds: false, faint: false };
var S = { tab: "chart", place: "{{SITE_B}}", pos: "", live: true, t: Date.now(), view: "sky", red: false, show: {} };
try { var saved = JSON.parse(localStorage.getItem(KEY) || "{}"); Object.keys(saved).forEach(function (k) { S[k] = saved[k]; }); } catch (e) {}
S.show = Object.assign({}, SHOW0, S.show || {});
if (S.live) S.t = Date.now();
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }

function place() {
  if (S.place === "Here" && S.gps) return { name: "Here", lat: S.gps.lat, lon: S.gps.lon, elev: S.gps.elev || 0, label: "Here (GPS " + S.gps.lat.toFixed(3) + ", " + S.gps.lon.toFixed(3) + ")" };
  if (S.place === "Other") {
    var p = (typeof NAV !== "undefined") ? NAV.parse(S.pos) : null;
    if (p) return { name: "Other", lat: p.lat, lon: p.lon, elev: 0, label: p.lat.toFixed(4) + ", " + p.lon.toFixed(4) };
  }
  var f = PLACES.filter(function (x) { return x.name === S.place; })[0] || PLACES[0];
  return Object.assign({ label: f.name }, f);
}
function observer(P) { P = P || place(); return new A.Observer(P.lat, P.lon, P.elev || 0); }
function now() { return S.live ? new Date() : new Date(S.t); }

/* ------------------------------------------------------------------ formatting */
function tf(d) { return d ? d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }) : "—"; }
function df(d) { return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" }); }
function dfy(d) { return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric" }); }
function dtf(d) { return d ? df(d) + ", " + tf(d) : "—"; }
function sameDay(a, b) { return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate(); }
/* a time with its weekday when it isn't on the reference day */
function tfr(d, ref) { if (!d) return "—"; return sameDay(d, ref) ? tf(d) : d.toLocaleDateString("en-US", { weekday: "short" }) + " " + tf(d); }
function n0(x) { return Math.round(x).toLocaleString("en-US"); }
function f1(x) { return (Math.round(x * 10) / 10).toLocaleString("en-US", { minimumFractionDigits: 1 }); }
function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
function rows(a) { return '<div class="rows">' + a.map(function (r) { return "<div><span>" + r[0] + "</span><b>" + r[1] + "</b></div>"; }).join("") + "</div>"; }
var DIR16 = ["north", "north-northeast", "northeast", "east-northeast", "east", "east-southeast", "southeast", "south-southeast",
  "south", "south-southwest", "southwest", "west-southwest", "west", "west-northwest", "northwest", "north-northwest"];
var DIR8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
function dirName(az) { return DIR16[Math.round(((az % 360) + 360) % 360 / 22.5) % 16]; }
function dir8(az) { return DIR8[Math.round(((az % 360) + 360) % 360 / 45) % 8]; }
function height(alt) {
  var fists = Math.round(alt / 10);
  return Math.round(alt) + "°" + (alt >= 85 ? " (straight overhead)" : alt < 5 ? " (right on the horizon)" : " (about " + (fists < 1 ? "half a fist" : fists + " fist" + (fists > 1 ? "s" : "")) + ")");
}

/* ------------------------------------------------------------------ coordinates */
function eqToHor(raDeg, dec, time, ob) {
  var v = A.VectorFromSphere(new A.Spherical(dec, raDeg, 1), time);
  var h = A.HorizonFromVector(A.RotateVector(A.Rotation_EQJ_HOR(time, ob), v), "normal");
  return { alt: h.lat, az: h.lon };
}
function horToEq(alt, az, time, ob) {
  var v = A.VectorFromHorizon(new A.Spherical(alt, az, 1), time, "");
  var e = A.EquatorFromVector(A.RotateVector(A.Rotation_HOR_EQJ(time, ob), v));
  return [e.ra * 15, e.dec];
}
function wrapLon(x) { x = ((x + 180) % 360 + 360) % 360 - 180; return x; }

/* ------------------------------------------------------------------ bodies */
var BODIES = [
  { id: "Sun", name: "Sun", color: "#ffd84a" },
  { id: "Moon", name: "Moon", color: "#f2efe2" },
  { id: "Mercury", name: "Mercury", color: "#cfc6b8" },
  { id: "Venus", name: "Venus", color: "#fff4d6" },
  { id: "Mars", name: "Mars", color: "#ff7a45" },
  { id: "Jupiter", name: "Jupiter", color: "#ffd9a0" },
  { id: "Saturn", name: "Saturn", color: "#f0d78c" },
  { id: "Uranus", name: "Uranus", color: "#9fe3e8" },
  { id: "Neptune", name: "Neptune", color: "#8aa6ff" }
];
var PLANETS = BODIES.slice(2);
function bodyNow(b, time, ob) {
  var j = A.Equator(b.id, time, ob, false, true);         // J2000, for the chart (same frame as the stars)
  var d = A.Equator(b.id, time, ob, true, true);          // of date, for altitude
  var h = A.Horizon(time, ob, d.ra, d.dec, "normal");
  var il = null; try { il = A.Illumination(b.id, time); } catch (e) {}
  return { b: b, ra: j.ra * 15, dec: j.dec, dist: j.dist, alt: h.altitude, az: h.azimuth, mag: il ? il.mag : (b.id === "Sun" ? -26.7 : 0), il: il };
}
function moonPhaseName(ph) {
  if (ph < 6.5 || ph >= 353.5) return "New moon";
  if (ph < 83.5) return "Waxing crescent"; if (ph < 96.5) return "First quarter"; if (ph < 173.5) return "Waxing gibbous";
  if (ph < 186.5) return "Full moon"; if (ph < 263.5) return "Waning gibbous"; if (ph < 276.5) return "Last quarter";
  return "Waning crescent";
}
/* The Moon's lit shape. rot: direction (radians, screen) the bright limb faces. ph: phase angle 0..360 */
function drawMoon(ctx, cx, cy, r, ph, rot, dark) {
  var p = Math.min(ph, 360 - ph) * D2R, c = Math.cos(p);
  ctx.save(); ctx.translate(cx, cy); ctx.rotate(rot);
  ctx.fillStyle = dark || "#2b2e35"; ctx.beginPath(); ctx.arc(0, 0, r, 0, 2 * Math.PI); ctx.fill();
  ctx.fillStyle = "#f2efe2"; ctx.beginPath();
  ctx.arc(0, 0, r, -Math.PI / 2, Math.PI / 2, false);                    // bright limb on +x
  ctx.ellipse(0, 0, r * Math.abs(c), r, 0, Math.PI / 2, -Math.PI / 2, c > 0); // terminator back to the top
  ctx.fill(); ctx.restore();
}

/* ------------------------------------------------------------------ names */
var CON_EN = { And: "the Chained Princess", Ant: "the Air Pump", Aps: "the Bird of Paradise", Aqr: "the Water Bearer", Aql: "the Eagle", Ara: "the Altar",
  Ari: "the Ram", Aur: "the Charioteer", Boo: "the Herdsman", Cae: "the Chisel", Cam: "the Giraffe", Cnc: "the Crab", CVn: "the Hunting Dogs",
  CMa: "the Great Dog", CMi: "the Little Dog", Cap: "the Sea Goat", Car: "the Keel", Cas: "the Queen", Cen: "the Centaur", Cep: "the King",
  Cet: "the Whale", Cha: "the Chameleon", Cir: "the Drawing Compass", Col: "the Dove", Com: "Berenice's Hair", CrA: "the Southern Crown",
  CrB: "the Northern Crown", Crv: "the Crow", Crt: "the Cup", Cru: "the Southern Cross", Cyg: "the Swan", Del: "the Dolphin", Dor: "the Swordfish",
  Dra: "the Dragon", Equ: "the Little Horse", Eri: "the River", For: "the Furnace", Gem: "the Twins", Gru: "the Crane", Her: "the Hero",
  Hor: "the Clock", Hya: "the Water Snake", Hyi: "the Little Water Snake", Ind: "the Indian", Lac: "the Lizard", Leo: "the Lion",
  LMi: "the Little Lion", Lep: "the Hare", Lib: "the Scales", Lup: "the Wolf", Lyn: "the Lynx", Lyr: "the Lyre", Men: "the Table Mountain",
  Mic: "the Microscope", Mon: "the Unicorn", Mus: "the Fly", Nor: "the Carpenter's Square", Oct: "the Octant", Oph: "the Serpent Bearer",
  Ori: "the Hunter", Pav: "the Peacock", Peg: "the Winged Horse", Per: "the Hero", Phe: "the Phoenix", Pic: "the Painter's Easel",
  Psc: "the Fishes", PsA: "the Southern Fish", Pup: "the Stern", Pyx: "the Ship's Compass", Ret: "the Net", Sge: "the Arrow",
  Sgr: "the Archer", Sco: "the Scorpion", Scl: "the Sculptor", Sct: "the Shield", Ser: "the Serpent", Sex: "the Sextant", Tau: "the Bull",
  Tel: "the Telescope", Tri: "the Triangle", TrA: "the Southern Triangle", Tuc: "the Toucan", UMa: "the Great Bear", UMi: "the Little Bear",
  Vel: "the Sails", Vir: "the Maiden", Vol: "the Flying Fish", Vul: "the Little Fox" };
var NOTE = { UMa: "Its seven brightest stars are the Big Dipper.", UMi: "Polaris, the North Star, is the end of its handle.",
  Ori: "The three stars in a row are Orion's Belt.", Cas: "A W or M shape opposite the Big Dipper across Polaris.",
  Sco: "Red Antares is its heart.", Sgr: "Its brightest stars form the Teapot; the center of the galaxy lies just beyond its spout.",
  Cyg: "Also called the Northern Cross.", Tau: "Holds the Pleiades and red Aldebaran.", Lyr: "Vega, Deneb and Altair make the Summer Triangle." };

/* ------------------------------------------------------------------ star data (for tapping and Find) */
var DATA = { stars: [], names: {}, cons: {}, messier: [], ready: false };
function getJSON(u) { return fetch(u).then(function (r) { if (!r.ok) throw new Error(u + " " + r.status); return r.json(); }); }
var dataP = Promise.all([getJSON("data/stars.6.json"), getJSON("data/starnames.json"), getJSON("data/constellations.json"), getJSON("data/messier.json")])
  .then(function (r) {
    DATA.names = r[1];
    r[2].features.forEach(function (f) { DATA.cons[f.id] = f.properties; });
    DATA.stars = r[0].features.map(function (f) {
      var n = r[1][f.id] || {}, c = n.c ? DATA.cons[n.c] : null, g = n.bayer || n.flam;
      return { kind: "star", id: f.id, ra: f.geometry.coordinates[0], dec: f.geometry.coordinates[1], mag: f.properties.mag,
        name: n.name || (g && c ? g + " " + c.gen : (n.hd || "").replace(/ /g, " ") || "A star"),
        sub: n.name && g && c ? g + " " + c.gen : "", con: n.c };
    });
    DATA.messier = r[3].features.map(function (f) {
      var p = f.properties, kinds = { gc: "globular star cluster", oc: "open star cluster", en: "glowing nebula", bn: "nebula", rn: "reflection nebula",
        pn: "planetary nebula (a dying star's shell)", snr: "supernova remnant", sg: "spiral galaxy", s: "spiral galaxy", e: "elliptical galaxy",
        i: "irregular galaxy", g: "galaxy", s0: "lenticular galaxy", ds: "double star", as: "star cloud", "*": "star group", sfr: "star-forming nebula", pos: "star field" };
      return { kind: "dso", id: f.id, ra: f.geometry.coordinates[0], dec: f.geometry.coordinates[1], mag: p.mag,
        name: p.name + (p.alt ? " (" + p.alt + ")" : ""), sub: (kinds[p.type] || "deep-sky object") + (p.ngc && p.ngc !== p.name ? ", " + p.ngc : "") };
    });
    DATA.ready = true;
    buildFind();
  }).catch(function (e) { console.log("sky data: " + e.message); });

/* ------------------------------------------------------------------ the chart */
var chart = { on: false, size: 0, bodies: [], marks: [], target: null, time: null, ob: null };
function celestialConfig(size) {
  var P = place(), sh = S.show, label = "12px system-ui, Roboto, sans-serif";
  return {
    width: size, projection: "stereographic", transform: "equatorial", follow: "zenith", geopos: [P.lat, P.lon],
    container: "map", datapath: "data/", form: false, location: false, controls: false,
    formFields: { location: false, general: false, stars: false, dsos: false, constellations: false, lines: false, other: false, download: false }, interactive: true, disableAnimations: true,
    zoomlevel: null, zoomextend: 12, adaptable: true, orientationfixed: true,
    stars: { show: true, limit: sh.faint ? 8 : 6, colors: true, style: { fill: "#ffffff", opacity: 1 },
      designation: false, propername: sh.snames, propernameType: "name", propernameLimit: 1.6,
      propernameStyle: { fill: "#d9d2ad", font: label, align: "right", baseline: "bottom" },
      size: 6, exponent: -0.28, data: sh.faint ? "stars.8.json" : "stars.6.json" },
    dsos: { show: sh.dsos, limit: 9, colors: false, style: { fill: "#c9a8e0", stroke: "#c9a8e0", width: 1.2, opacity: 0.9 },
      names: true, namesType: "desig", nameLimit: 9, data: "messier.json",
      nameStyle: { fill: "#b9a0c9", font: "11px system-ui, sans-serif", align: "left", baseline: "top" }, size: 5, exponent: 1.4 },
    planets: { show: false },
    constellations: { names: sh.cnames, namesType: "name",
      nameStyle: { fill: "#8fb0d0", align: "center", baseline: "middle",
        font: ["600 13px system-ui, Roboto, sans-serif", "12px system-ui, Roboto, sans-serif", "11px system-ui, Roboto, sans-serif"] },
      lines: sh.lines, lineStyle: { stroke: "#4f7398", width: 1.1, opacity: 0.9 },
      bounds: sh.bounds, boundStyle: { stroke: "#6b6436", width: 0.7, opacity: 0.8, dash: [2, 4] } },
    mw: { show: sh.mw, style: { fill: "#c8d4ff", opacity: 0.09 } },
    lines: { graticule: { show: false }, equatorial: { show: false }, galactic: { show: false }, supergalactic: { show: false },
      ecliptic: { show: sh.ecl, stroke: "#b49a3a", width: 1.1, opacity: 0.8 } },
    background: { fill: "#04060b", opacity: 1, stroke: "#2d3238", width: 1.5 },
    horizon: { show: false },
    daylight: { show: true }
  };
}
function chartSize() {
  var topH = $(".top").offsetHeight, vw = document.documentElement.clientWidth, vh = window.innerHeight - topH, size;
  var land = vw > vh;
  if (land) size = Math.min(vh, vw - 250); else size = Math.min(vw, Math.round(vh * 0.66));
  size = Math.max(240, Math.floor(size));
  $("#chartbox").style.width = size + "px"; $("#chartbox").style.height = size + "px";
  $("#p-chart").style.height = land ? vh + "px" : "";
  return size;
}
function startChart() {
  if (chart.on) return;
  chart.on = true;
  var size = chartSize();
  chart.size = size;
  Celestial.add({ type: "raw", callback: function () {}, redraw: drawOverlay });
  Celestial.addCallback(function () { $("#loading").hidden = true; });
  Celestial.display(celestialConfig(size));
  // the star files load asynchronously; place the sky once they are in
  var tries = 0;
  (function wait() {
    if (Celestial.metrics && Celestial.mapProjection && $("#map canvas")) { setTimeout(function () { updateChart(true); }, 150); }
    else if (tries++ < 100) setTimeout(wait, 100);
  })();
  hookTaps();
}

function proj(c) { var p = Celestial.mapProjection([wrapLon(c[0]), c[1]]); return p && isFinite(p[0]) ? p : null; }
function visible(c) {
  var r = Celestial.rotate(), ctr = [r[0], r[1]];
  return d3.geo.distance([wrapLon(c[0]), c[1]], [ctr[0], ctr[1]]) < Math.PI / 2 - 0.002;
}
function setZoom(z) {
  var cur = Celestial.zoomBy();
  if (cur && isFinite(cur) && Math.abs(cur - z) > 0.01) Celestial.zoomBy(z / cur);
}

/* Center the chart on equatorial point c and turn it so point u is straight up on the screen.
   The turn the chart needs is u's position angle from c (checked against a search by projection). */
function aimEq(c, u) {
  var da = (u[0] - c[0]) * D2R, dc = c[1] * D2R, du = u[1] * D2R;
  var pa = Math.atan2(Math.sin(da), Math.cos(dc) * Math.tan(du) - Math.sin(dc) * Math.cos(da)) * R2D;
  Celestial.rotate({ center: [wrapLon(c[0]), c[1], pa] });
}
/* center the view on a compass direction, 30° up, with overhead at the top of the screen */
function aimAt(az, time, ob) { aimEq(horToEq(30, az, time, ob), horToEq(89.9, 0, time, ob)); }

function updateChart(resetZoom) {
  if (!chart.on || !Celestial.mapProjection) return;
  var d = now(), P = place(), ob = observer(P), time = A.MakeTime(d);
  chart.time = time; chart.ob = ob;
  chart.bodies = BODIES.map(function (b) { return bodyNow(b, time, ob); });
  chart.marks = [];
  for (var a = 0; a < 360; a += 45) chart.marks.push({ t: DIR8[a / 45], c: horToEq(S.view === "sky" && !PT.on ? 3 : 1.5, a, time, ob) });
  Celestial.skyview({ date: d, location: [P.lat, P.lon], timezone: -d.getTimezoneOffset() });
  if (Celestial.mapProjection.clipAngle && Celestial.mapProjection.clipAngle() !== 90) Celestial.mapProjection.clipAngle(90);
  if (PT.on) { pointDraw(true); }
  else if (S.view !== "sky") aimAt(+S.view, time, ob);
  else Celestial.rotate({ center: horToEq(90, 0, time, ob).map(function (v, i) { return i ? v : wrapLon(v); }).concat([0]) });
  if (resetZoom && !PT.on) setZoom(S.view === "sky" ? 1 : 1.6);
  Celestial.redraw();
  sunNote(d, ob);
  showTime(d);
  if (chart.target) showCard(chart.target);
}

function drawOverlay() {
  var ctx = Celestial.context; if (!ctx || !chart.time || !chart.bodies.length) return;
  ctx.save();
  ground(ctx);
  // compass points along the horizon
  ctx.font = "700 14px system-ui, Roboto, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  chart.marks.forEach(function (m) {
    if (!visible(m.c)) return; var p = proj(m.c); if (!p) return;
    ctx.fillStyle = m.t.length === 1 ? "#e3b21f" : "#a08a4a";
    ctx.fillText(m.t, p[0], p[1]);
  });
  if (S.show.planets) {
    var sun = chart.bodies[0], sp = proj([sun.ra, sun.dec]);
    chart.bodies.forEach(function (o) {
      var c = [o.ra, o.dec]; if (o.alt < -0.3 || !visible(c)) return; var p = proj(c); if (!p) return;
      var k = Celestial.zoomBy() || 1, r;
      if (o.b.id === "Sun") { r = 9 * Math.sqrt(k); ctx.fillStyle = o.b.color; ctx.beginPath(); ctx.arc(p[0], p[1], r, 0, 2 * Math.PI); ctx.fill(); }
      else if (o.b.id === "Moon") {
        r = 9 * Math.sqrt(k);
        var ph = A.MoonPhase(chart.time), rot = sp ? Math.atan2(sp[1] - p[1], sp[0] - p[0]) : 0;
        drawMoon(ctx, p[0], p[1], r, ph, rot, "#3a3d45");
      } else {
        r = Math.max(2.2, Math.min(6, 4.2 - 0.55 * o.mag)) * Math.min(1.6, Math.sqrt(k));
        ctx.fillStyle = o.b.color; ctx.beginPath(); ctx.arc(p[0], p[1], r, 0, 2 * Math.PI); ctx.fill();
        ctx.strokeStyle = "rgba(0,0,0,.6)"; ctx.lineWidth = 1; ctx.stroke();
      }
      ctx.font = "600 12px system-ui, Roboto, sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.fillStyle = o.b.color; ctx.fillText(o.b.name, p[0] + r + 4, p[1]);
    });
  }
  if (chart.target && !(chart.target.kind === "con" && !chart.target.found)) {
    var t = chart.target, tc = t.body ? (function () { var o = bodyNow(t.body, chart.time, chart.ob); return [o.ra, o.dec]; })() : [t.ra, t.dec];
    if (visible(tc)) { var q = proj(tc); if (q) { ctx.strokeStyle = "#e3b21f"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(q[0], q[1], t.kind === "con" ? 34 : 14, 0, 2 * Math.PI); ctx.stroke(); } }
  }
  ctx.restore();
}

/* Cover everything below the horizon. The horizon is a circle on this projection: find it from three points on it. */
function ground(ctx) {
  var az = PT.on && PT.d ? PT.az : S.view === "sky" ? 0 : +S.view, pts = [-90, 0, 90].map(function (a) { return proj(horToEq(0, az + a, chart.time, chart.ob)); });
  var zen = proj(horToEq(90, 0, chart.time, chart.ob));
  if (pts.some(function (p) { return !p; }) || !zen) return;
  var ax = pts[0][0], ay = pts[0][1], bx = pts[1][0], by = pts[1][1], cx = pts[2][0], cy = pts[2][1];
  var d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by)); if (Math.abs(d) < 1e-6) return;
  var ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d;
  var uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d;
  var r = Math.hypot(ax - ux, ay - uy), inside = Math.hypot(zen[0] - ux, zen[1] - uy) < r;
  var m = Celestial.metrics(), W = m.width + 4 * m.margin[0] + 40, H = m.height + 4 * m.margin[1] + 40;
  ctx.beginPath();
  if (inside) { ctx.rect(-40, -40, W, H); }
  ctx.moveTo(ux + r, uy); ctx.arc(ux, uy, r, 0, 2 * Math.PI, inside);
  ctx.fillStyle = S.view === "sky" && !PT.on ? "#000" : "#15110b"; ctx.fill(inside ? "evenodd" : "nonzero");
  ctx.beginPath(); ctx.arc(ux, uy, r, 0, 2 * Math.PI); ctx.strokeStyle = S.view === "sky" && !PT.on ? "#3a3f46" : "#7a6a48"; ctx.lineWidth = 1.5; ctx.stroke();
}
function sunNote(d, ob) {
  var sun = chart.bodies[0], el = $("#sunup");
  if (sun.alt > -6) {
    var dark = A.SearchAltitude("Sun", ob, -1, A.MakeTime(d), 1, -12);
    el.innerHTML = (sun.alt > 0 ? "The Sun is up." : "Twilight.") + " Only the Moon and the brightest planets show" +
      (dark ? "; dark enough for most stars by " + tf(dark.date) : "") + ".";
    el.hidden = false;
  } else el.hidden = true;
}
function showTime(d) {
  var P = place();
  $("#c-when").textContent = (S.live ? "Live: " : "") + dfy(d) + ", " + tf(d) + " · " + P.label;
  var v = new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  if (document.activeElement !== $("#c-dt")) $("#c-dt").value = v;
  $("#c-viewhint").textContent = S.view === "sky" ? "Center is overhead, the rim is the horizon." :
    "Facing " + dirName(+S.view) + ": horizon at the bottom.";
}


/* ---------- point the tablet at the sky.
   Needs HTTPS: browsers only give pages the motion sensors and GPS on secure addresses.
   Device orientation follows the W3C spec: R = Rz(alpha) Rx(beta) Ry(gamma) turns device axes into
   east, north, up. The view runs out through the back of the tablet (device -Z); the top of the
   screen is device +Y turned by the screen's rotation. Android's compass reads magnetic north, so the
   World Magnetic Model's declination is added (about 14.5° east here). */
var PT = { on: false, mode: null, d: null, u: null, az: 0, alt: 0, off: 0, decl: 0, last: 0, dirty: false, raf: 0,
  lock: null, seen: 0, timer: 0, bright: null, fixed: false, motion: 0, g: null, F: null, tiltAz: 180 };
var WMM = null;
function loadDecl() {
  var P = place();
  function set() {
    try { var d = new Date(), y = d.getFullYear() + (d - new Date(d.getFullYear(), 0, 1)) / 3.15576e10;
      PT.decl = NAV.wmm(WMM, P.lat, P.lon, (P.elev || 0) / 1000, y).dec || 0; } catch (e) { PT.decl = 0; }
  }
  if (WMM) { set(); return; }
  fetch("data/WMM.COF").then(function (r) { return r.text(); }).then(function (t) { WMM = NAV.wmmLoad(t); set(); }).catch(function () {});
}
function vnorm(v) { var l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0] / l, v[1] / l, v[2] / l]; }
function vmix(a, b, k) { return a ? [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k] : b; }
function screenAngle() {
  var a = screen.orientation && typeof screen.orientation.angle === "number" ? screen.orientation.angle : (window.orientation || 0);
  return a * D2R;
}
function feed(alpha, beta, gamma) {
  if (alpha == null || beta == null || gamma == null) return;
  var a = (alpha + PT.off) * D2R, b = beta * D2R, g = gamma * D2R;
  var ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), cg = Math.cos(g), sg = Math.sin(g);
  var R = [[ca * cg - sa * sb * sg, -cb * sa, ca * sg + cg * sa * sb],
           [cg * sa + ca * sb * sg, ca * cb, sa * sg - ca * cg * sb],
           [-cb * sg, sb, cb * cg]];
  var th = screenAngle(), sx = Math.sin(th), sy = Math.cos(th);
  var d = [-R[0][2], -R[1][2], -R[2][2]];
  var u = [R[0][0] * sx + R[0][1] * sy, R[1][0] * sx + R[1][1] * sy, R[2][0] * sx + R[2][1] * sy];
  PT.seen++;
  feedVec(d, u, 0.3);
}
function feedVec(d, u, k) {
  if (!PT.d) k = 1;                                 // smooth out sensor jitter
  PT.d = vnorm(vmix(PT.d, d, k)); PT.u = vnorm(vmix(PT.u, u, k));
  PT.dirty = true;
}
/* Accelerometer only (the plain Tab A11 has no gyro or compass): gravity gives the tilt, up and down and
   sideways, but not which way the tablet faces, so the user sets the direction by hand (PT.tiltAz). At rest,
   accelerationIncludingGravity points up out of the ground, in device axes. */
function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function onMotion(e) {
  var g = e.accelerationIncludingGravity;
  if (!g || g.x == null || g.y == null || g.z == null) return;
  if (Math.hypot(g.x, g.y, g.z) < 3) return;                         // falling or junk
  PT.motion++;
  PT.g = vnorm(vmix(PT.g, [g.x, g.y, g.z], PT.g ? 0.2 : 1));
  if (PT.mode !== "tilt") return;
  var U = PT.g, d = [0, 0, -1], th = screenAngle(), sv = [Math.sin(th), Math.cos(th), 0];
  var f = [d[0] - dot(d, U) * U[0], d[1] - dot(d, U) * U[1], d[2] - dot(d, U) * U[2]];
  if (Math.hypot(f[0], f[1], f[2]) < 0.05) { if (!PT.F) return; f = PT.F; }  // looking straight up or down: keep the last heading axis
  var F = vnorm(f); PT.F = F;
  var Rt = cross(F, U), az = PT.tiltAz * D2R;
  var Fe = [Math.sin(az), Math.cos(az), 0], Re = [Math.cos(az), -Math.sin(az), 0];
  function toEnu(v) { var a = dot(v, F), b = dot(v, Rt), c = dot(v, U); return [a * Fe[0] + b * Re[0], a * Fe[1] + b * Re[1], c]; }
  feedVec(toEnu(d), toEnu(sv), 0.35);
}
function toAltAz(v) { return { alt: Math.asin(Math.max(-1, Math.min(1, v[2]))) * R2D, az: (Math.atan2(v[0], v[1]) * R2D + 360) % 360 }; }
function onAbs(e) {
  if (e.alpha == null) return;
  if (PT.mode !== "compass") { PT.mode = "compass"; PT.d = null; PT.off = 0; }
  feed(e.alpha - PT.decl, e.beta, e.gamma);
}
function onRel(e) {
  if (PT.mode === "compass" || e.alpha == null) return;
  if (typeof e.webkitCompassHeading === "number" && e.webkitCompassHeading >= 0) {      // iPhone and iPad
    if (PT.mode !== "ios") { PT.mode = "ios"; PT.d = null; PT.off = 0; }
    feed(360 - e.webkitCompassHeading - PT.decl, e.beta, e.gamma); return;
  }
  if (e.absolute === true) { if (PT.mode !== "compass") { PT.mode = "compass"; PT.d = null; PT.off = 0; } feed(e.alpha - PT.decl, e.beta, e.gamma); return; }
  if (!PT.mode) PT.mode = "relative";
  if (PT.mode === "relative") feed(e.alpha, e.beta, e.gamma);
}
function pointMsg(html) { var m = $("#pt-msg"); m.innerHTML = html || ""; m.hidden = !html; }
function pointCheck() {
  if (!PT.on) return;
  if (!PT.seen && PT.motion) {                     // tilt from the accelerometer, direction by hand
    PT.mode = "tilt"; PT.d = null; tiltRow(true);
    pointMsg("This tablet has no compass or gyro, so it follows tilting but not turning. Tap the direction you're facing, and again whenever you turn.");
    return;
  }
  if (!PT.seen) { pointMsg(PT.denied ? "The browser refused motion access. Allow motion sensors for this site in the browser's site settings, then try again."
    : "This device isn't reporting its motion sensors, so the chart can't follow it. Use the N, E, S, W views instead."); return; }
  if (PT.mode === "relative") {
    $("#pt-fixrow").hidden = false;
    pointMsg("No compass on this device: it can follow tilt and turning but doesn't know north. Point it at the horizon in a direction you know, then tap that direction.");
  }
}
function pointDraw() {
  if (!PT.d || !chart.time) return;
  var d = PT.d, u = PT.u, c = toAltAz(d), p = toAltAz(vnorm([d[0] + 0.2 * u[0], d[1] + 0.2 * u[1], d[2] + 0.2 * u[2]]));
  PT.az = c.az; PT.alt = c.alt;
  var ce = horToEq(c.alt, c.az, chart.time, chart.ob);
  aimEq(ce, horToEq(p.alt, p.az, chart.time, chart.ob));
  $("#pt-read").textContent = "Facing " + dir8(c.az) + " " + Math.round(c.az) + "° · " +
    (c.alt >= 0 ? Math.round(c.alt) + "° up" : Math.round(-c.alt) + "° below the horizon") + (PT.mode === "relative" && !PT.fixed ? " (direction not set)" : PT.mode === "tilt" ? " (direction set by hand)" : "");
  // name whatever bright thing is in the circle
  if (!PT.bright) PT.bright = DATA.stars.filter(function (x) { return x.mag < 2.6 && DATA.names[x.id] && DATA.names[x.id].name; });
  var best = null, bd = 6;
  function look(name, ra, dec, alt) { if (alt != null && alt < -0.5) return; var g = d3.geo.distance([wrapLon(ra), dec], [wrapLon(ce[0]), ce[1]]) * R2D; if (g < bd) { bd = g; best = name; } }
  if (S.show.planets) chart.bodies.forEach(function (o) { if (o.b.id !== "Sun") look(o.b.name, o.ra, o.dec, o.alt); });
  PT.bright.forEach(function (x) { look(x.name, x.ra, x.dec); });
  $("#pt-center").textContent = best ? "In the circle: " + best : "";
}
function pointLoop(ts) {
  if (!PT.on) return;
  PT.raf = requestAnimationFrame(pointLoop);
  if (PT.dirty && ts - PT.last > 45) { PT.dirty = false; PT.last = ts; pointDraw(); }
}
function pointLayout() {
  var vw = window.innerWidth, vh = window.innerHeight, side = Math.ceil(Math.max(vw, vh));
  var m = $("#map"); m.style.left = Math.round((vw - side) / 2) + "px"; m.style.top = Math.round((vh - side) / 2) + "px";
  if (chart.size !== side) { chart.size = side; Celestial.resize({ width: side }); }
}
function wake() {
  if (!PT.on || !navigator.wakeLock || document.hidden) return;
  navigator.wakeLock.request("screen").then(function (l) { PT.lock = l; }).catch(function () {});
}
function pointStart() {
  if (!window.isSecureContext) {
    $("#c-pointhint").innerHTML = "Pointing needs the secure address: open <a href='https://" + location.host + "/sky/#chart'>https://" + location.host + "/sky/</a> (the library's certificate must be installed on this device: see /ca/).";
    return;
  }
  if (typeof DeviceOrientationEvent === "undefined") { $("#c-pointhint").textContent = "This browser has no access to motion sensors."; return; }
  var ask = typeof DeviceOrientationEvent.requestPermission === "function" ? DeviceOrientationEvent.requestPermission() : Promise.resolve("granted");
  // Some browsers answer "denied" here yet still send the events, so start anyway; pointCheck() reports if nothing arrives.
  ask.then(function (r) { PT.denied = r !== "granted"; pointBegin(); }, function () { PT.denied = true; pointBegin(); });
}
function pointBegin() {
  if (!chart.on) return;
  Object.assign(PT, { on: true, mode: null, d: null, u: null, seen: 0, off: 0, fixed: false, motion: 0, g: null, F: null, tiltAz: S.tiltAz != null ? S.tiltAz : 180 });
  tiltRow(false);
  closeCard();
  document.body.classList.add("pointing");
  $("#pt-fixrow").hidden = true; pointMsg(""); $("#pt-read").textContent = "Starting the sensors…"; $("#pt-center").textContent = "";
  loadDecl();
  window.addEventListener("deviceorientationabsolute", onAbs);
  window.addEventListener("deviceorientation", onRel);
  window.addEventListener("devicemotion", onMotion);
  try { if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen({ navigationUI: "hide" }).catch(function () {}); } catch (e) {}
  wake();
  pointLayout();
  updateChart(false);
  setZoom(1.8);
  clearTimeout(PT.timer); PT.timer = setTimeout(pointCheck, 2500);
  PT.raf = requestAnimationFrame(pointLoop);
}
function pointStop() {
  if (!PT.on) return;
  PT.on = false; cancelAnimationFrame(PT.raf); clearTimeout(PT.timer);
  window.removeEventListener("deviceorientationabsolute", onAbs);
  window.removeEventListener("deviceorientation", onRel);
  window.removeEventListener("devicemotion", onMotion);
  tiltRow(false);
  if (PT.lock) { try { PT.lock.release(); } catch (e) {} PT.lock = null; }
  try { if (document.fullscreenElement) document.exitFullscreen().catch(function () {}); } catch (e) {}
  document.body.classList.remove("pointing");
  var m = $("#map"); m.style.left = ""; m.style.top = "";
  chart.size = 0; resize(); setViewChips(); updateChart(true);
}
function tiltRow(on) {
  $("#pt-fixrow").hidden = !on; $$(".tturn").forEach(function (b) { b.hidden = !on; }); $("#pt-fix").hidden = on;
  if (on) markFacing();
}
function markFacing() {
  $$("#pt-fixrow button").forEach(function (b) { b.setAttribute("aria-pressed", String(PT.mode === "tilt" && PT.tiltAz % 45 === 0 && +b.dataset.v === PT.tiltAz)); });
}
function tiltSet(az) {
  PT.tiltAz = ((az % 360) + 360) % 360; S.tiltAz = PT.tiltAz; save(); PT.d = null; markFacing();
}
function pointFix(az) {
  if (PT.mode === "tilt") { tiltSet(az); pointMsg(""); return; }
  if (!PT.d) return;
  PT.off = ((PT.off + (PT.az - az)) % 360 + 360) % 360; PT.d = null; PT.fixed = true;
  $("#pt-fixrow").hidden = true; pointMsg("");
}

/* ---------- tapping things on the chart */
function hookTaps() {
  var box = $("#map"), down = null;
  box.addEventListener("pointerdown", function (e) { down = [e.clientX, e.clientY, Date.now()]; });
  box.addEventListener("pointerup", function (e) {
    if (!down) return; var dx = e.clientX - down[0], dy = e.clientY - down[1];
    var quick = Math.hypot(dx, dy) < 8 && Date.now() - down[2] < 600; down = null;
    if (!quick) return;
    var cv = $("#map canvas"), rc = cv.getBoundingClientRect();
    pick(e.clientX - rc.left, e.clientY - rc.top);
  });
}
function pick(x, y) {
  if (!chart.time) return;
  var best = null, bd = 1e9;
  function consider(o, c, extra) {
    if (!visible(c)) return; var p = proj(c); if (!p) return;
    var d = Math.hypot(p[0] - x, p[1] - y) - (extra || 0);
    if (d < bd) { bd = d; best = o; }
  }
  if (S.show.planets) chart.bodies.forEach(function (o) { consider({ kind: "body", body: o.b, name: o.b.name }, [o.ra, o.dec], 8); });
  var lim = 6;
  DATA.stars.forEach(function (s) { if (s.mag <= lim) consider(s, [s.ra, s.dec], (6 - s.mag) * 1.6); });
  if (S.show.dsos) DATA.messier.forEach(function (m) { consider(m, [m.ra, m.dec], 2); });
  if (best && bd < 18) { chart.target = best; showCard(best); Celestial.redraw(); return; }
  var c = Celestial.mapProjection.invert([x, y]);
  if (!c || !isFinite(c[0])) return;
  var ra = (c[0] + 360) % 360, k = A.Constellation(ra / 15, c[1]);
  chart.target = { kind: "con", id: k.symbol, name: k.name, ra: ra, dec: c[1] };
  showCard(chart.target);
  Celestial.redraw();
}

function showCard(o) {
  var time = chart.time, ob = chart.ob, P = place(), h, ra, dec, extra = [], title = esc(o.name), sub = "";
  if (o.kind === "con") {
    var en = CON_EN[o.id] || "";
    $("#card").innerHTML = '<button class="x" type="button" aria-label="Close">&times;</button><h3>' + title + '</h3><p class="k">' +
      (en ? "Constellation: " + en : "Constellation") + "</p>" + (NOTE[o.id] ? "<p class='k'>" + NOTE[o.id] + "</p>" : "") +
      (o.found ? (function () { var hc = eqToHor(o.ra, o.dec, time, ob); return "<p class='k' style='color:var(--ink)'>" + (hc.alt > 0 ? "Its middle is up " + height(hc.alt) + " toward the " + dirName(hc.az) : "Below the horizon now") + "</p>"; })()
        : "<p class='k'>You tapped inside its borders. Turn on Constellation borders to see them.</p>");
    $("#card").hidden = false; $("#card .x").onclick = closeCard; return;
  }
  if (o.kind === "body") {
    var b = bodyNow(o.body, time, ob); ra = b.ra; dec = b.dec; h = { alt: b.alt, az: b.az };
    var id = o.body.id;
    if (id === "Moon") {
      var ph = A.MoonPhase(time);
      sub = moonPhaseName(ph) + ", " + Math.round(b.il.phase_fraction * 100) + "% lit";
      extra.push(["Distance", n0(b.dist * 92955807.3) + " mi"]);
    } else if (id === "Sun") {
      sub = "Our star"; extra.push(["Distance", f1(b.dist * 92.9558) + " million mi"]);
    } else {
      sub = "Planet";
      extra.push(["Brightness (magnitude)", f1(b.mag)]);
      extra.push(["Distance", n0(b.dist * 92.9558) + " million mi"]);
      if (id === "Venus" || id === "Mercury") extra.push(["Lit", Math.round(b.il.phase_fraction * 100) + "%"]);
      extra.push(["From the Sun in our sky", Math.round(A.AngleFromSun(id, time)) + "°"]);
    }
    rs(id);
  } else {
    ra = o.ra; dec = o.dec; h = eqToHor(ra, dec, time, ob);
    sub = o.kind === "dso" ? o.sub : (o.sub ? o.sub : "Star");
    if (o.mag != null) extra.push(["Brightness (magnitude)", f1(o.mag)]);
    A.DefineStar("Star1", ((ra % 360) + 360) % 360 / 15, dec, 1000);
    rs("Star1", dec);
  }
  var con = A.Constellation((((ra % 360) + 360) % 360) / 15, dec);
  if (!(o.kind === "star" && o.con === con.symbol && o.sub)) extra.unshift(["In", con.name]);
  function rs(body, decl) {
    var lat = P.lat;
    if (decl != null && decl > 90 - Math.abs(lat)) { extra.push(["Rises and sets", "Never sets from here"]); return; }
    if (decl != null && decl < -(90 - Math.abs(lat))) { extra.push(["Rises and sets", "Never rises from here"]); return; }
    var r = A.SearchRiseSet(body, ob, +1, time, 1.1), s = A.SearchRiseSet(body, ob, -1, time, 1.1), ref = time.date;
    if (r) extra.push(["Next rises", tfr(r.date, ref) + " in the " + dirName(azAt(body, r))]);
    if (s) extra.push(["Next sets", tfr(s.date, ref) + " in the " + dirName(azAt(body, s))]);
  }
  function azAt(body, t) { var e = A.Equator(body, t, ob, true, true); return A.Horizon(t, ob, e.ra, e.dec, "normal").azimuth; }
  var up = h.alt > 0 ? "Up " + height(h.alt) + " toward the " + dirName(h.az) + " (" + Math.round(h.az) + "°)" : "Below the horizon now";
  $("#card").innerHTML = '<button class="x" type="button" aria-label="Close">&times;</button><h3>' + title + "</h3>" +
    '<p class="k">' + esc(sub) + "</p><p class='k' style='color:var(--ink)'>" + up + "</p>" + rows(extra);
  $("#card").hidden = false; $("#card .x").onclick = closeCard;
}
function closeCard() { $("#card").hidden = true; chart.target = null; if (chart.on) Celestial.redraw(); }

/* ---------- Find */
var FIND = {};
function buildFind() {
  var opts = [];
  function add(label, o) { FIND[label.toLowerCase()] = o; opts.push(label); }
  BODIES.forEach(function (b) { add(b.name, { kind: "body", body: b, name: b.name }); });
  DATA.stars.filter(function (s) { return DATA.names[s.id] && DATA.names[s.id].name; }).sort(function (a, b) { return a.mag - b.mag; })
    .forEach(function (s) { add(s.name, s); });
  Object.keys(DATA.cons).sort(function (a, b) { return DATA.cons[a].name < DATA.cons[b].name ? -1 : 1; }).forEach(function (k) {
    var c = DATA.cons[k], ctr = c.display || [0, 0];
    add(c.name + (CON_EN[k] ? " (" + CON_EN[k].replace(/^the /, "") + ")" : ""), { kind: "con", id: k, name: c.name, ra: ctr[0], dec: ctr[1], found: true });
  });
  DATA.messier.forEach(function (m) { add(m.name, m); });
  $("#c-names").innerHTML = opts.map(function (o) { return '<option value="' + esc(o) + '">'; }).join("");
}
function findIt() {
  var v = $("#c-find").value.trim().toLowerCase(); if (!v) return;
  var o = FIND[v];
  if (!o) { var keys = Object.keys(FIND).filter(function (k) { return k.indexOf(v) === 0; }); if (keys.length) o = FIND[keys[0]]; }
  if (!o) { $("#c-find").setCustomValidity("Not found"); return; }
  $("#c-find").setCustomValidity("");
  chart.target = o;
  var c = o.kind === "body" ? (function () { var b = bodyNow(o.body, chart.time, chart.ob); return [b.ra, b.dec]; })() : [o.ra, o.dec];
  var h = eqToHor(c[0], c[1], chart.time, chart.ob);
  if (h.alt > 0 && S.view !== "sky") { S.view = String(Math.round(h.az / 45) % 8 * 45); save(); setViewChips(); updateChart(true); }
  else { Celestial.redraw(); showCard(o); }
  $("#c-find").blur();
}

/* ---------- controls */
function setViewChips() { $$("#c-view button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.v === S.view)); }); }
function applyShow(k) {
  var sh = S.show;
  if (k === "faint" || k === "bounds" || k === "mw" || k === "dsos") {
    $("#loading").hidden = false;
    Celestial.reload(celestialConfig(chart.size));
    setTimeout(function () { updateChart(false); }, 500); return;
  }
  Celestial.apply({ constellations: { lines: sh.lines, names: sh.cnames }, stars: { propername: sh.snames },
    lines: { ecliptic: { show: sh.ecl } } });
  updateChart(false);
}

/* ------------------------------------------------------------------ the night: twilight, moon, planets */
function nightNoon() {
  var d = new Date(now().getTime() - 6 * 3600e3); d.setHours(12, 0, 0, 0); return d;
}
function nightFacts(noon, ob) {
  var t0 = A.MakeTime(noon), F = {};
  function alt(dir, deg, from) { var r = A.SearchAltitude("Sun", ob, dir, from || t0, 1, deg); return r; }
  var ss = A.SearchRiseSet("Sun", ob, -1, t0, 1);
  F.sunset = ss && ss.date;
  F.civil = alt(-1, -6); F.naut = alt(-1, -12); F.astro = alt(-1, -18);
  var from = F.astro || F.naut || F.civil || ss || t0;
  F.astroEnd = F.astro ? alt(+1, -18, F.astro) : null;
  F.nautEnd = F.naut ? alt(+1, -12, F.naut) : null;
  F.civilEnd = F.civil ? alt(+1, -6, F.civil) : null;
  var sr = A.SearchRiseSet("Sun", ob, +1, ss || t0, 1); F.sunrise = sr && sr.date;
  ["civil", "naut", "astro", "astroEnd", "nautEnd", "civilEnd"].forEach(function (k) { F[k] = F[k] ? F[k].date : null; });
  var mfrom = ss || t0, mr = A.SearchRiseSet("Moon", ob, +1, mfrom, 1.2), ms = A.SearchRiseSet("Moon", ob, -1, mfrom, 1.2);
  F.moonUpAtSunset = moonAlt(mfrom.date, ob) > 0;
  F.moonrise = mr && mr.date; F.moonset = ms && ms.date;
  var mid = new Date(noon.getTime() + 12 * 3600e3), tm = A.MakeTime(mid);
  F.phase = A.MoonPhase(tm); F.lit = A.Illumination("Moon", tm).phase_fraction;
  // dark and moonless
  var a = F.astro || F.naut, b = F.astroEnd || F.nautEnd;
  F.darkFrom = a; F.darkTo = b; F.moonless = [];
  if (a && b) {
    var run = null;
    for (var t = a.getTime(); t <= b.getTime(); t += 5 * 60e3) {
      var at = A.MakeTime(new Date(t)), e = A.Equator("Moon", at, ob, true, true), h = A.Horizon(at, ob, e.ra, e.dec, "normal").altitude;
      if (h < -0.5) { if (!run) run = [new Date(t), new Date(t)]; else run[1] = new Date(t); }
      else if (run) { F.moonless.push(run); run = null; }
    }
    if (run) F.moonless.push(run);
  }
  return F;
}
function planetNight(b, noon, F, ob) {
  var start = F.civil || F.sunset || new Date(noon.getTime() + 6 * 3600e3), end = F.civilEnd || F.sunrise || new Date(noon.getTime() + 18 * 3600e3);
  var need = b.id === "Uranus" || b.id === "Neptune" ? -15 : -6, minAlt = 8, first = null, last = null, best = null;
  for (var t = start.getTime(); t <= end.getTime(); t += 10 * 60e3) {
    var at = A.MakeTime(new Date(t)), se = A.Equator("Sun", at, ob, true, true), sa = A.Horizon(at, ob, se.ra, se.dec, "normal").altitude;
    if (sa > need) continue;
    var e = A.Equator(b.id, at, ob, true, true), h = A.Horizon(at, ob, e.ra, e.dec, "normal");
    if (h.altitude >= minAlt) { if (!first) first = { t: new Date(t), az: h.azimuth }; last = { t: new Date(t), az: h.azimuth }; if (!best || h.altitude > best.alt) best = { t: new Date(t), alt: h.altitude, az: h.azimuth }; }
  }
  var mid = A.MakeTime(new Date(noon.getTime() + 12 * 3600e3));
  var r = A.SearchRiseSet(b.id, ob, +1, A.MakeTime(noon), 1), s = A.SearchRiseSet(b.id, ob, -1, A.MakeTime(noon), 1);
  var j = A.Equator(b.id, mid, ob, false, true);
  return { first: first, last: last, best: best, rise: r && r.date, set: s && s.date, mag: A.Illumination(b.id, mid).mag,
    elong: A.AngleFromSun(b.id, mid), con: A.Constellation(j.ra, j.dec).name };
}
function renderTonight() {
  var P = place(), ob = observer(P), noon = nightNoon(), F = nightFacts(noon, ob), ref = noon;
  $("#t-head").textContent = "The night of " + dfy(noon) + " · " + P.label;
  var big = F.darkFrom && F.darkTo
    ? '<div class="big">' + tf(F.darkFrom) + " – " + tfr(F.darkTo, ref) + "<small>" + (F.astro ? "fully dark" : "as dark as it gets tonight") + "</small></div>"
    : '<div class="big">No real darkness<small>the Sun stays too close below the horizon</small></div>';
  var ml = F.moonless.length ? F.moonless.map(function (w) { return tf(w[0]) + " – " + tfr(w[1], ref); }).join(" and ") : "none tonight";
  if (F.moonless.length === 1 && F.darkFrom && Math.abs(F.moonless[0][0] - F.darkFrom) < 6e5 && Math.abs(F.moonless[0][1] - F.darkTo) < 6e5) ml = "all night";
  $("#t-dark").innerHTML = big + rows([
    ["Sunset", tf(F.sunset)], ["Last light (civil dusk)", tf(F.civil)], ["Stars come out (nautical dusk)", tf(F.naut)],
    ["Fully dark (astronomical dusk)", F.astro ? tf(F.astro) : "not tonight"],
    ["Darkness ends (astronomical dawn)", F.astroEnd ? tfr(F.astroEnd, ref) : "—"], ["Sunrise", tfr(F.sunrise, ref)],
    ["Moon", moonPhaseName(F.phase) + ", " + Math.round(F.lit * 100) + "% lit"],
    ["Moonrise", F.moonUpAtSunset ? "already up at sunset" : tfr(F.moonrise, ref)], ["Moonset", tfr(F.moonset, ref)],
    ["Dark and moonless (best for faint stars)", ml]
  ]) + '<p class="note">Times are for a flat horizon; hills and ridges shorten the evening. Day-by-day sunrise and sunset: <a href="/calcs/nav.html#sun">Navigation calculator</a>.</p>';
  var h = "<table><thead><tr><th>Planet</th><th>Can you see it?</th><th>Best</th><th>Rises</th><th>Sets</th><th>Mag.</th><th>In</th></tr></thead><tbody>";
  PLANETS.forEach(function (b) {
    var p = planetNight(b, noon, F, ob), see, best = "—", cls = "";
    if (p.elong < 12) { see = "No: too close to the Sun"; cls = "dim"; }
    else if (!p.first) { see = "No: not up while it's dark"; cls = "dim"; }
    else {
      var when = p.first.t.getHours() >= 12 && p.last.t.getHours() >= 12 ? "Evening" : p.first.t.getHours() < 12 ? "Morning" : "Evening to morning";
      see = when + ", " + tf(p.first.t) + " – " + tfr(p.last.t, ref);
      if (b.id === "Uranus" || b.id === "Neptune") see += " (binoculars" + (b.id === "Neptune" ? " or a telescope" : "") + ")";
      best = tfr(p.best.t, ref) + ", " + Math.round(p.best.alt) + "° up in the " + DIR16[Math.round(p.best.az / 22.5) % 16].replace("-", " ");
      if (p.best.alt < 15) see += " <span class='tag bad'>low</span>";
    }
    h += "<tr class='" + cls + "'><td><b>" + b.name + "</b></td><td>" + see + "</td><td>" + best + "</td><td class='n'>" + tfr(p.rise, ref) +
      "</td><td class='n'>" + tfr(p.set, ref) + "</td><td class='n'>" + f1(p.mag) + "</td><td>" + p.con + "</td></tr>";
  });
  $("#t-planets").innerHTML = h + "</tbody></table>";
  renderSoon(noon, ob);
}
function renderSoon(noon, ob) {
  var t0 = A.MakeTime(noon), items = [];
  var q = A.SearchMoonQuarter(t0);
  for (var i = 0; i < 4; i++) { if (q.quarter === 0 || q.quarter === 2) items.push([q.time.date, (q.quarter ? "Full moon" : "New moon")]); q = A.NextMoonQuarter(q); }
  var y = noon.getFullYear();
  [y, y + 1].forEach(function (yy) { var s = A.Seasons(yy); [["mar_equinox", "Spring equinox"], ["jun_solstice", "Summer solstice"], ["sep_equinox", "Fall equinox"], ["dec_solstice", "Winter solstice"]].forEach(function (k) { items.push([s[k[0]].date, k[1]]); }); });
  showerYear(y).concat(showerYear(y + 1)).forEach(function (m) { items.push([m.peak, m.s.name + " meteor shower peaks (up to " + m.s.zhr + " an hour)"]); });
  var le = A.SearchLunarEclipse(t0); items.push([le.peak.date, kindName(le.kind) + " eclipse of the Moon" + (lunarSeen(le, ob).any ? ", visible here" : ", not visible here")]);
  var se = A.SearchLocalSolarEclipse(t0, ob); items.push([se.peak.time.date, "Partial eclipse of the Sun here, " + Math.round(se.obscuration * 100) + "% covered"]);
  items = items.filter(function (x) { return x[0] >= noon; }).sort(function (a, b) { return a[0] - b[0]; }).slice(0, 7);
  $("#t-soon").innerHTML = rows(items.map(function (x) { return [x[1], dfy(x[0])]; }));
}

/* ------------------------------------------------------------------ moon */
function fullName(d, s) {
  var names = ["Wolf Moon", "Snow Moon", "Worm Moon", "Pink Moon", "Flower Moon", "Strawberry Moon", "Buck Moon", "Sturgeon Moon", "Corn Moon", "Hunter's Moon", "Beaver Moon", "Cold Moon"];
  return names[d.getMonth()];
}
function renderMoon() {
  var P = place(), ob = observer(P), d = now(), t = A.MakeTime(d), ph = A.MoonPhase(t), il = A.Illumination("Moon", t);
  var cv = $("#m-draw"), ctx = cv.getContext("2d"); ctx.clearRect(0, 0, 160, 160);
  drawMoon(ctx, 80, 80, 74, ph, ph < 180 ? 0 : Math.PI, "#25282e");
  var prevNew = A.SearchMoonPhase(0, t, -30), age = prevNew ? (t.ut - prevNew.ut) : 0;
  var noon = new Date(d); noon.setHours(0, 0, 0, 0);
  var mr = A.SearchRiseSet("Moon", ob, +1, A.MakeTime(noon), 1.1), ms = A.SearchRiseSet("Moon", ob, -1, A.MakeTime(noon), 1.1);
  if (mr && !sameDay(mr.date, noon)) mr = null; if (ms && !sameDay(ms.date, noon)) ms = null;
  var md = A.Equator("Moon", t, ob, true, true);
  var nq = A.SearchMoonQuarter(t), next = [];
  for (var i = 0; i < 4; i++) { next.push([["New moon", "First quarter", "Full moon", "Last quarter"][nq.quarter], dtf(nq.time.date)]); nq = A.NextMoonQuarter(nq); }
  $("#m-now").innerHTML = '<div class="big">' + moonPhaseName(ph) + "<small>" + Math.round(il.phase_fraction * 100) + "% lit</small></div>" +
    rows([["When", dfy(d) + ", " + tf(d)], ["Age", f1(age) + " days since new moon"], ["Moonrise today", mr ? tf(mr.date) : "none today"], ["Moonset today", ms ? tf(ms.date) : "none today"],
      ["Distance", n0(md.dist * 92955807.3) + " mi"]].concat(next));
  // twelve months of phases, one row per cycle
  var start = A.SearchMoonPhase(0, t, -30) || t, qq = A.SearchMoonQuarter(start), out = [], cur = null, y = d.getFullYear(), eq = {};
  [y - 1, y, y + 1, y + 2].forEach(function (yy) { eq[yy] = A.Seasons(yy).sep_equinox.date; });
  var fulls = [];
  for (var k = 0; k < 56; k++) {
    if (qq.quarter === 0) { cur = [qq.time.date]; out.push(cur); } else if (cur) cur[qq.quarter] = qq.time.date;
    if (qq.quarter === 2) fulls.push(qq.time);
    qq = A.NextMoonQuarter(qq);
  }
  var label = {};
  fulls.forEach(function (ft, i) {
    var fd = ft.date, nm = fullName(fd), e = eq[fd.getFullYear()], tags = [];
    var prev = fulls[i - 1];
    if (Math.abs(fd - e) <= 15.5 * 864e5) nm = "Harvest Moon";
    if (prev && label[prev.ut] && label[prev.ut].name === "Harvest Moon") nm = "Hunter's Moon";
    if (prev && prev.date.getMonth() === fd.getMonth() && prev.date.getFullYear() === fd.getFullYear()) tags.push("<span class='tag'>blue moon</span>");
    var dist = A.GeoMoon(ft).Length() * 149597870.7;
    if (dist < 361500) tags.push("<span class='tag good'>supermoon</span>");
    label[ft.ut] = { name: nm, tags: tags.join("") };
  });
  var h = "<table><thead><tr><th>New</th><th>First quarter</th><th>Full</th><th>Last quarter</th></tr></thead><tbody>";
  var limit = new Date(d.getTime() + 366 * 864e5);
  out.forEach(function (r, i) {
    if (r[0] > limit) return;
    var nextNew = out[i + 1] ? out[i + 1][0] : null, cur = r[0] <= d && (!nextNew || d < nextNew);
    var full = r[2] ? fulls.filter(function (f) { return Math.abs(f.date - r[2]) < 6e4; })[0] : null, L = full ? label[full.ut] : null;
    h += "<tr class='" + (cur ? "now" : "") + "'><td class='n'>" + dtf(r[0]) + "</td><td class='n'>" + (r[1] ? dtf(r[1]) : "") + "</td><td><span class='n'>" + (r[2] ? dtf(r[2]) : "") + "</span>" +
      (L ? "<br>" + L.name + L.tags : "") + "</td><td class='n'>" + (r[3] ? dtf(r[3]) : "") + "</td></tr>";
  });
  $("#m-table").innerHTML = h + "</tbody></table>";
}

/* ------------------------------------------------------------------ eclipses */
function kindName(k) { return { penumbral: "Penumbral", partial: "Partial", total: "Total", annular: "Annular" }[k] || k; }
function moonAlt(date, ob) { var at = A.MakeTime(date), e = A.Equator("Moon", at, ob, true, true); return A.Horizon(at, ob, e.ra, e.dec, "normal").altitude; }
function lunarSeen(e, ob) {
  var sd = e.sd_partial > 0 ? e.sd_partial : e.sd_penum, p = e.peak.date.getTime(), up = 0, n = 0;
  for (var m = -sd; m <= sd; m += Math.max(2, sd / 30)) { n++; if (moonAlt(new Date(p + m * 60e3), ob) > 0) up++; }
  return { any: up > 0, all: up === n, peakAlt: moonAlt(e.peak.date, ob) };
}
function renderEclipses() {
  var P = place(), ob = observer(P), d = now(), t = A.MakeTime(d), end = new Date(d.getFullYear() + 12, 0, 1);
  var h = "<table><thead><tr><th>Date</th><th>Type</th><th>Middle</th><th>Main phase</th><th>From " + esc(P.label) + "</th></tr></thead><tbody>";
  var e = A.SearchLunarEclipse(t), n = 0;
  while (e.peak.date < end && n++ < 40) {
    var s = lunarSeen(e, ob), pk = e.peak.date, sd = e.sd_total > 0 ? e.sd_total : e.sd_partial;
    var phase = sd > 0 ? tfr(new Date(pk - sd * 60e3), pk) + " – " + tfr(new Date(+pk + sd * 60e3), pk) + (e.sd_total > 0 ? " (total)" : " (partial)") : "—";
    var seen = s.all ? "<span class='ok'>Yes, all of it</span>" : s.any ? "Partly: the Moon rises or sets during it" : "No";
    h += "<tr class='" + (s.any ? "" : "dim") + "'><td class='n'>" + dfy(pk) + "</td><td>" + kindName(e.kind) + "</td><td class='n'>" + tf(pk) +
      (s.peakAlt > 0 ? ", Moon " + Math.round(s.peakAlt) + "° up" : "") + "</td><td class='n'>" + phase + "</td><td>" + seen + "</td></tr>";
    e = A.NextLunarEclipse(e.peak);
  }
  $("#e-lunar").innerHTML = h + "</tbody></table>";
  var endL = new Date(d.getFullYear() + 30, 0, 1);
  h = "<table><thead><tr><th>Date</th><th>Seen here as</th><th>Begins</th><th>Most covered</th><th>Ends</th></tr></thead><tbody>";
  var l = A.SearchLocalSolarEclipse(t, ob); n = 0;
  while (l.peak.time.date < endL && n++ < 40) {
    var pk2 = l.peak.time.date;
    if (l.obscuration < 0.01) { l = A.NextLocalSolarEclipse(l.peak.time, ob); continue; }
    h += "<tr><td class='n'>" + dfy(pk2) + "</td><td>" + kindName(l.kind) + ", " + Math.round(l.obscuration * 100) + "% of the Sun covered</td><td class='n'>" +
      tf(l.partial_begin.time.date) + (l.partial_begin.altitude < 0 ? " (Sun not yet up)" : "") + "</td><td class='n'>" + tf(pk2) + (l.peak.altitude > 0 ? ", Sun " + Math.round(l.peak.altitude) + "° up" : ", Sun still below the horizon") + "</td><td class='n'>" +
      tf(l.partial_end.time.date) + (l.partial_end.altitude < 0 ? " (after sunset)" : "") + "</td></tr>";
    l = A.NextLocalSolarEclipse(l.peak.time, ob);
  }
  $("#e-local").innerHTML = h + "</tbody></table><p class='note'>Covers the next 30 years. A total or annular eclipse seen from here would be listed as such.</p>";
  var endG = new Date(d.getFullYear() + 12, 0, 1);
  h = "<table><thead><tr><th>Date</th><th>Type</th><th>Shadow centered at</th></tr></thead><tbody>";
  var g = A.SearchGlobalSolarEclipse(t); n = 0;
  while (g.peak.date < endG && n++ < 40) {
    if (g.kind === "total" || g.kind === "annular") {
      var la = g.latitude, lo = g.longitude;
      h += "<tr><td class='n'>" + dfy(g.peak.date) + "</td><td>" + kindName(g.kind) + "</td><td class='n'>" +
        (la == null ? "—" : f1(Math.abs(la)) + "° " + (la >= 0 ? "N" : "S") + ", " + f1(Math.abs(lo)) + "° " + (lo >= 0 ? "E" : "W")) + "</td></tr>";
    }
    g = A.NextGlobalSolarEclipse(g.peak);
  }
  $("#e-global").innerHTML = h + "</tbody></table>";
}

/* ------------------------------------------------------------------ meteor showers */
/* Peak solar longitudes, rates and radiants from the International Meteor Organization's working list (rounded). */
var SHOWERS = [
  { name: "Quadrantids", lam: 283.15, zhr: 80, act: "Dec 28 – Jan 12", ra: 230, dec: 49, from: "asteroid 2003 EH1", note: "Sharp peak, only a few hours" },
  { name: "Lyrids", lam: 32.32, zhr: 18, act: "Apr 14 – Apr 30", ra: 271, dec: 34, from: "Comet Thatcher" },
  { name: "Eta Aquariids", lam: 45.5, zhr: 50, act: "Apr 19 – May 28", ra: 338, dec: -1, from: "Halley's Comet", note: "Radiant rises only before dawn this far north" },
  { name: "Southern Delta Aquariids", lam: 125, zhr: 25, act: "Jul 12 – Aug 23", ra: 340, dec: -16, from: "Comet 96P/Machholz (likely)" },
  { name: "Perseids", lam: 140.0, zhr: 100, act: "Jul 17 – Aug 24", ra: 48, dec: 58, from: "Comet Swift-Tuttle" },
  { name: "Draconids", lam: 195.0, zhr: 10, act: "Oct 6 – Oct 10", ra: 262, dec: 54, from: "Comet Giacobini-Zinner", note: "Usually weak; best in the evening; occasional outbursts" },
  { name: "Orionids", lam: 208, zhr: 20, act: "Oct 2 – Nov 7", ra: 95, dec: 16, from: "Halley's Comet" },
  { name: "Southern Taurids", lam: 197, zhr: 5, act: "Sep 10 – Nov 20", ra: 32, dec: 9, from: "Comet Encke", note: "Slow, often bright fireballs" },
  { name: "Northern Taurids", lam: 230, zhr: 5, act: "Oct 20 – Dec 10", ra: 58, dec: 22, from: "Comet Encke", note: "Slow, often bright fireballs" },
  { name: "Leonids", lam: 235.27, zhr: 15, act: "Nov 6 – Nov 30", ra: 152, dec: 22, from: "Comet Tempel-Tuttle" },
  { name: "Geminids", lam: 262.2, zhr: 150, act: "Dec 4 – Dec 20", ra: 112, dec: 33, from: "asteroid 3200 Phaethon", note: "The year's richest; good from mid-evening" },
  { name: "Ursids", lam: 270.7, zhr: 10, act: "Dec 17 – Dec 26", ra: 217, dec: 76, from: "Comet Tuttle" }
];
function showerYear(y) {
  return SHOWERS.map(function (s) {
    var tt = A.SearchSunLongitude(s.lam, A.MakeTime(new Date(y, 0, 1)), 366);
    return { s: s, peak: tt.date };
  }).sort(function (a, b) { return a.peak - b.peak; });
}
var mtYear = null;
function renderMeteors() {
  var P = place(), ob = observer(P), y0 = now().getFullYear();
  if (!mtYear) mtYear = y0;
  $("#mt-years").innerHTML = [y0, y0 + 1, y0 + 2].map(function (y) { return '<button type="button" data-y="' + y + '" aria-pressed="' + (y === mtYear) + '">' + y + "</button>"; }).join("");
  $$("#mt-years button").forEach(function (b) { b.onclick = function () { mtYear = +b.dataset.y; renderMeteors(); }; });
  $("#mt-head").textContent = "Meteor showers, " + mtYear + " · " + P.label;
  var h = "<table><thead><tr><th>Shower</th><th>Peak night</th><th>Rate</th><th>Moon that night</th><th>Radiant at 2 AM</th></tr></thead><tbody>";
  var today = now();
  showerYear(mtYear).forEach(function (m) {
    var pk = m.peak, night = new Date(pk); if (night.getHours() < 12) night.setDate(night.getDate() - 1); night.setHours(12, 0, 0, 0);
    var n2 = new Date(night); n2.setDate(n2.getDate() + 1);
    var two = new Date(n2); two.setHours(2, 0, 0, 0);
    var tt = A.MakeTime(two), lit = A.Illumination("Moon", tt).phase_fraction;
    // moon above the horizon between 10 PM and 5 AM?
    var upHours = 0; for (var hh = -4; hh <= 3; hh++) if (moonAlt(new Date(two.getTime() + hh * 3600e3), ob) > 0) upHours++;
    var moon = Math.round(lit * 100) + "% lit, " + (upHours === 0 ? "down all night" : upHours >= 7 ? "up all night" : (moonAlt(two, ob) > 0 ? "up at 2 AM" : "down at 2 AM"));
    var good = lit < 0.3 || upHours <= 2, bad = lit > 0.6 && upHours >= 4;
    var rh = eqToHor(m.s.ra, m.s.dec, tt, ob);
    var nightLbl = night.toLocaleDateString("en-US", { month: "short", day: "numeric" }) + "–" + n2.toLocaleDateString("en-US", { day: "numeric" });
    var past = n2 < today;
    h += "<tr class='" + (past ? "dim" : "") + "'><td><b>" + m.s.name + "</b><br><span class='sub'>Active " + m.s.act + "; from " + m.s.from + "." + (m.s.note ? " " + m.s.note + "." : "") + "</span>" +
      "</td><td class='n'>" + nightLbl + "<br>peak " + dtf(pk) + "</td><td class='n'>" + m.s.zhr + "/hr</td><td>" + moon +
      (good ? " <span class='tag good'>good year</span>" : bad ? " <span class='tag bad'>bright Moon</span>" : "") +
      "</td><td>" + (rh.alt > 0 ? Math.round(rh.alt) + "° up in the " + dirName(rh.az) : "below the horizon") + "</td></tr>";
  });
  $("#mt-table").innerHTML = h + "</tbody></table>";
}

/* ------------------------------------------------------------------ wiring */
var TABS = ["chart", "tonight", "moon", "eclipses", "meteors"];
var RENDER = { tonight: renderTonight, moon: renderMoon, eclipses: renderEclipses, meteors: renderMeteors };
function setTab(t) {
  if (TABS.indexOf(t) < 0) t = "chart";
  S.tab = t; save();
  $$("#tabs button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.t === t)); });
  TABS.forEach(function (x) { $("#p-" + x).hidden = x !== t; });
  $("#ww").hidden = t === "chart";
  try { history.replaceState(null, "", "#" + t); } catch (e) {}
  if (t === "chart") { if (!chart.on) startChart(); else { resize(); updateChart(false); } }
  else refresh();
}
function refresh() {
  syncWhere();
  var r = RENDER[S.tab];
  if (r) { try { r(); } catch (e) { console.log("render " + S.tab + ": " + e.message); } }
  else if (chart.on) updateChart(false);
}
function syncWhere() {
  $$(".w-place").forEach(function (s) { s.value = (S.place === "Here" && !S.gps) ? "{{SITE_B}}" : S.place; });
  $$(".w-other").forEach(function (l) { l.hidden = S.place !== "Other"; });
  $$(".w-pos").forEach(function (i) { if (document.activeElement !== i) i.value = S.pos; });
  var n = nightNoon(); $("#w-date").value = n.getFullYear() + "-" + String(n.getMonth() + 1).padStart(2, "0") + "-" + String(n.getDate()).padStart(2, "0");
  $("#w-today").setAttribute("aria-pressed", String(S.live));
}
function setTime(ms, live) { S.live = !!live; S.t = live ? Date.now() : ms; save(); refresh(); }
function resize() {
  if (!chart.on) return;
  if (PT.on) { pointLayout(); PT.dirty = true; return; }
  var size = chartSize();
  if (size !== chart.size) { chart.size = size; Celestial.resize({ width: size }); setTimeout(function () { updateChart(false); }, 50); }
}

$$(".w-place").forEach(function (s) {
  s.innerHTML = PLACES.map(function (p) { return "<option>" + p.name + "</option>"; }).join("") +
    (window.isSecureContext && navigator.geolocation ? '<option value="Here">Here (GPS)</option>' : "") + '<option value="Other">Other position…</option>';
  s.onchange = function () {
    if (s.value === "Here") { useGPS(); return; }
    S.place = s.value; save(); if (PT.on) loadDecl(); refresh();
  };
});
function useGPS() {
  var prev = S.place;
  $$(".w-gps").forEach(function (h) { h.textContent = "Getting a GPS fix… outdoors with a clear sky this can take a minute or two."; h.hidden = false; });
  navigator.geolocation.getCurrentPosition(function (p) {
    S.gps = { lat: p.coords.latitude, lon: p.coords.longitude, elev: p.coords.altitude || 0, at: Date.now() };
    S.place = "Here"; save(); if (PT.on) loadDecl();
    $$(".w-gps").forEach(function (h) { h.textContent = "GPS fix to about " + Math.round(p.coords.accuracy * 3.28084).toLocaleString("en-US") + " ft."; });
    refresh();
  }, function (e) {
    S.place = prev; save(); syncWhere();
    $$(".w-gps").forEach(function (h) { h.textContent = "No GPS fix (" + (e.code === 1 ? "location permission refused" : e.code === 3 ? "timed out" : "position unavailable") + "). Try outdoors, or pick a place."; });
  }, { enableHighAccuracy: true, timeout: 120000, maximumAge: 10 * 60000 });
}
$$(".w-pos").forEach(function (i) { i.addEventListener("change", function () { S.pos = i.value; save(); if (NAV.parse(S.pos)) refresh(); else i.setCustomValidity("Couldn't read that position"); }); i.addEventListener("input", function () { i.setCustomValidity(""); }); });
$("#w-date").addEventListener("change", function () {
  var v = $("#w-date").value; if (!v) return; var p = v.split("-"); setTime(new Date(+p[0], p[1] - 1, +p[2], 21, 0).getTime(), false);
});
$("#w-today").onclick = function () { setTime(0, true); };
$("#c-now").onclick = function () { setTime(0, true); };
$("#c-9pm").onclick = function () { var d = now(); d.setHours(21, 0, 0, 0); setTime(d.getTime(), false); };
$$("[data-step]").forEach(function (b) { b.onclick = function () { setTime(now().getTime() + (+b.dataset.step) * 3600e3, false); }; });
$("#c-dt").addEventListener("change", function () { var v = $("#c-dt").value; if (v) setTime(new Date(v).getTime(), false); });
$$("#c-view button").forEach(function (b) { b.onclick = function () { S.view = b.dataset.v; save(); setViewChips(); updateChart(true); }; });
$("#c-point").onclick = pointStart;
$("#pt-exit").onclick = pointStop;
$("#pt-fix").onclick = function () { $("#pt-fixrow").hidden = !$("#pt-fixrow").hidden; };
$$("#pt-fixrow button").forEach(function (b) { b.onclick = function () { pointFix(+b.dataset.v); }; });
$$(".tturn").forEach(function (b) { b.onclick = function () { tiltSet(PT.tiltAz + (+b.dataset.d)); }; });
document.addEventListener("visibilitychange", function () { if (!document.hidden) wake(); });
if (!window.isSecureContext) $("#c-pointhint").innerHTML = "Pointing needs the secure address, <a href='https://" + location.host + "/sky/#chart'>https://" + location.host + "/sky/</a>.";
$$(".toggles input").forEach(function (i) {
  i.checked = !!S.show[i.dataset.k];
  i.onchange = function () { S.show[i.dataset.k] = i.checked; save(); if (chart.on) applyShow(i.dataset.k); };
});
$$("#tabs button").forEach(function (b) { b.onclick = function () { setTab(b.dataset.t); }; });
$("#c-find").addEventListener("change", findIt);
$("#c-find").addEventListener("keydown", function (e) { if (e.key === "Enter") findIt(); });
$("#z-in").onclick = function () { Celestial.zoomBy(1.3); };
$("#z-out").onclick = function () { Celestial.zoomBy(1 / 1.3); };
$("#z-reset").onclick = function () { updateChart(true); };
function setRed(on) { S.red = on; save(); document.documentElement.classList.toggle("red", on); $("#red").setAttribute("aria-pressed", String(on)); }
$("#red").onclick = function () { setRed(!S.red); };
setRed(!!S.red);
setViewChips();
window.addEventListener("resize", function () { clearTimeout(resize.t); resize.t = setTimeout(resize, 200); });
window.addEventListener("hashchange", function () { setTab(location.hash.slice(1)); });
setInterval(function () { if (S.live && !document.hidden) { if (S.tab === "chart") updateChart(false); } }, 60000);
document.addEventListener("visibilitychange", function () { if (!document.hidden && S.live) refresh(); });

syncWhere();
setTab((location.hash || "").slice(1) || S.tab);
window.__sky = { tiltSet: tiltSet, PT: PT, feed: feed, pointDraw: pointDraw, S: S, chart: chart, place: place, eqToHor: eqToHor, horToEq: horToEq, nightFacts: nightFacts, observer: observer, proj: proj, pick: pick, DATA: DATA, showerYear: showerYear, updateChart: updateChart };
})();
