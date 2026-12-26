/* Alexandria navigation math: UTM/MGRS (WGS84), distance and bearing, sun and moon, World Magnetic Model, tides.
   Plain functions, no dependencies; works in a browser or in Node for testing. */
var NAV = (function () {
  var D2R = Math.PI / 180, R2D = 180 / Math.PI;
  var A = 6378137, F = 1 / 298.257223563, E2 = F * (2 - F), EP2 = E2 / (1 - E2), K0 = 0.9996;

  /* ---------------- UTM (Snyder, USGS PP 1395) ---------------- */
  function zoneOf(lat, lon) {
    var z = Math.floor((lon + 180) / 6) + 1;
    if (lat >= 56 && lat < 64 && lon >= 3 && lon < 12) z = 32;
    if (lat >= 72 && lat < 84) { if (lon >= 0 && lon < 9) z = 31; else if (lon >= 9 && lon < 21) z = 33; else if (lon >= 21 && lon < 33) z = 35; else if (lon >= 33 && lon < 42) z = 37; }
    return z;
  }
  function M(phi) {
    return A * ((1 - E2 / 4 - 3 * E2 * E2 / 64 - 5 * E2 * E2 * E2 / 256) * phi - (3 * E2 / 8 + 3 * E2 * E2 / 32 + 45 * E2 * E2 * E2 / 1024) * Math.sin(2 * phi)
      + (15 * E2 * E2 / 256 + 45 * E2 * E2 * E2 / 1024) * Math.sin(4 * phi) - (35 * E2 * E2 * E2 / 3072) * Math.sin(6 * phi));
  }
  function toUTM(lat, lon, forceZone) {
    var z = forceZone || zoneOf(lat, lon), lon0 = (z - 1) * 6 - 180 + 3, phi = lat * D2R, lam = (lon - lon0) * D2R;
    var N = A / Math.sqrt(1 - E2 * Math.sin(phi) * Math.sin(phi)), T = Math.tan(phi) * Math.tan(phi), C = EP2 * Math.cos(phi) * Math.cos(phi), Aa = Math.cos(phi) * lam;
    var x = K0 * N * (Aa + (1 - T + C) * Math.pow(Aa, 3) / 6 + (5 - 18 * T + T * T + 72 * C - 58 * EP2) * Math.pow(Aa, 5) / 120);
    var y = K0 * (M(phi) + N * Math.tan(phi) * (Aa * Aa / 2 + (5 - T + 9 * C + 4 * C * C) * Math.pow(Aa, 4) / 24 + (61 - 58 * T + T * T + 600 * C - 330 * EP2) * Math.pow(Aa, 6) / 720));
    var e = x + 500000, n = lat < 0 ? y + 10000000 : y;
    return { zone: z, band: bandOf(lat), hemi: lat < 0 ? "S" : "N", e: e, n: n };
  }
  function fromUTM(zone, hemi, e, n) {
    var x = e - 500000, y = hemi === "S" ? n - 10000000 : n, lon0 = (zone - 1) * 6 - 180 + 3;
    var mu = y / K0 / (A * (1 - E2 / 4 - 3 * E2 * E2 / 64 - 5 * E2 * E2 * E2 / 256)), e1 = (1 - Math.sqrt(1 - E2)) / (1 + Math.sqrt(1 - E2));
    var phi1 = mu + (3 * e1 / 2 - 27 * Math.pow(e1, 3) / 32) * Math.sin(2 * mu) + (21 * e1 * e1 / 16 - 55 * Math.pow(e1, 4) / 32) * Math.sin(4 * mu)
      + (151 * Math.pow(e1, 3) / 96) * Math.sin(6 * mu) + (1097 * Math.pow(e1, 4) / 512) * Math.sin(8 * mu);
    var N1 = A / Math.sqrt(1 - E2 * Math.sin(phi1) * Math.sin(phi1)), T1 = Math.tan(phi1) * Math.tan(phi1), C1 = EP2 * Math.cos(phi1) * Math.cos(phi1);
    var R1 = A * (1 - E2) / Math.pow(1 - E2 * Math.sin(phi1) * Math.sin(phi1), 1.5), Dd = x / (N1 * K0);
    var lat = phi1 - (N1 * Math.tan(phi1) / R1) * (Dd * Dd / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * EP2) * Math.pow(Dd, 4) / 24
      + (61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * EP2 - 3 * C1 * C1) * Math.pow(Dd, 6) / 720);
    var lon = (Dd - (1 + 2 * T1 + C1) * Math.pow(Dd, 3) / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * EP2 + 24 * T1 * T1) * Math.pow(Dd, 5) / 120) / Math.cos(phi1);
    return { lat: lat * R2D, lon: lon0 + lon * R2D };
  }
  var BANDS = "CDEFGHJKLMNPQRSTUVWX";
  function bandOf(lat) { if (lat >= 72) return "X"; if (lat < -80) return "C"; return BANDS.charAt(Math.floor((lat + 80) / 8)); }

  /* ---------------- MGRS ---------------- */
  var SETCOL = ["ABCDEFGH", "JKLMNPQR", "STUVWXYZ"], ROWS = "ABCDEFGHJKLMNPQRSTUV";
  function toMGRS(lat, lon, digits) {
    var u = toUTM(lat, lon), set = (u.zone - 1) % 3, col = SETCOL[set].charAt(Math.floor(u.e / 100000) - 1);
    var row = ROWS.charAt((Math.floor(u.n / 100000) + (u.zone % 2 === 0 ? 5 : 0)) % 20);
    var d = digits || 5, p = Math.pow(10, 5 - d);
    var ee = String(Math.floor((u.e % 100000) / p)), nn = String(Math.floor((u.n % 100000) / p));
    while (ee.length < d) ee = "0" + ee; while (nn.length < d) nn = "0" + nn;
    return { zone: u.zone, band: u.band, sq: col + row, e: ee, n: nn, text: u.zone + u.band + " " + col + row + " " + ee + " " + nn };
  }
  function fromMGRS(s) {
    var m = String(s).toUpperCase().replace(/\s+/g, "").match(/^(\d{1,2})([C-HJ-NP-X])([A-HJ-NP-Z])([A-HJ-NP-V])(\d*)$/);
    if (!m || m[5].length % 2) return null;
    var zone = +m[1], band = m[2], col = m[3], row = m[4], digs = m[5], h = digs.length / 2;
    var set = (zone - 1) % 3, ci = SETCOL[set].indexOf(col); if (ci < 0) return null;
    var e = (ci + 1) * 100000 + (h ? +digs.slice(0, h) * Math.pow(10, 5 - h) : 0);
    var ri = ROWS.indexOf(row) - (zone % 2 === 0 ? 5 : 0); ri = ((ri % 20) + 20) % 20;
    var n = ri * 100000 + (h ? +digs.slice(h) * Math.pow(10, 5 - h) : 0);
    var bandLat = (BANDS.indexOf(band) * 8) - 80, hemi = band >= "N" ? "N" : "S";
    var minN = toUTM(Math.max(bandLat, -79.9), (zone - 1) * 6 - 180 + 3, zone).n;
    while (n < minN - 50000) n += 2000000;
    // the half-cell: centre of the square the digits name
    var half = h < 5 ? Math.pow(10, 5 - h) / 2 : 0;
    var ll = fromUTM(zone, hemi, e + half, n + half);
    return { lat: ll.lat, lon: ll.lon, zone: zone, hemi: hemi };
  }

  /* ---------------- formats ---------------- */
  function dms(v, pos, neg, sec) {
    var h = v < 0 ? neg : pos, a = Math.abs(v), d = Math.floor(a), mf = (a - d) * 60, mi = Math.floor(mf), s = (mf - mi) * 60;
    if (sec) { if (s >= 59.995) { s = 0; mi += 1; } if (mi === 60) { mi = 0; d += 1; } return d + "° " + mi + "′ " + s.toFixed(2) + "″ " + h; }
    if (mf >= 59.9995) { mf = 0; d += 1; } return d + "° " + mf.toFixed(3) + "′ " + h;
  }
  function parse(txt) {
    var t = String(txt).trim().toUpperCase().replace(/[′’']/g, "'").replace(/[″”"]/g, '"');
    if (!t) return null;
    var mg = fromMGRS(t); if (mg) return { lat: mg.lat, lon: mg.lon, kind: "MGRS" };
    var u = t.match(/^(\d{1,2})\s*([C-HJ-NP-X])?\s+(\d{5,7}(?:\.\d+)?)\s*(?:E|ME)?\s+(\d{6,8}(?:\.\d+)?)\s*(?:N|MN)?$/);
    if (u) { var b = u[2] || "N", r = fromUTM(+u[1], b >= "N" ? "N" : "S", +u[3], +u[4]); return { lat: r.lat, lon: r.lon, kind: "UTM" }; }
    // degrees in any of: 46.8528, -121.7604 | 46 51.168 N 121 45.624 W | 46°51'10.1"N 121°45'37.4"W
    var parts = t.replace(/,/g, " ").match(/[NSEW]?\s*-?\d+(?:\.\d+)?\s*[°D]?\s*(?:\d+(?:\.\d+)?\s*'?)?\s*(?:\d+(?:\.\d+)?\s*"?)?\s*[NSEW]?/g);
    if (!parts) return null;
    parts = parts.map(function (p) { return p.trim(); }).filter(function (p) { return /\d/.test(p); });
    if (parts.length !== 2) return null;
    function one(p) {
      var hem = (p.match(/[NSEW]/) || [""])[0], neg = /-/.test(p) || hem === "S" || hem === "W";
      var nums = p.replace(/[NSEW°D'"-]/g, " ").trim().split(/\s+/).map(Number);
      var v = nums[0] + (nums[1] || 0) / 60 + (nums[2] || 0) / 3600;
      return { v: neg ? -v : v, hem: hem };
    }
    var a = one(parts[0]), c = one(parts[1]);
    if (a.hem === "E" || a.hem === "W") { var tmp = a; a = c; c = tmp; }
    if (Math.abs(a.v) > 90 || Math.abs(c.v) > 180) return null;
    return { lat: a.v, lon: c.v, kind: "degrees" };
  }

  /* ---------------- distance and bearing ---------------- */
  function inverse(lat1, lon1, lat2, lon2) {
    var p1 = lat1 * D2R, p2 = lat2 * D2R, dl = (lon2 - lon1) * D2R, dp = p2 - p1;
    var h = Math.sin(dp / 2) * Math.sin(dp / 2) + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
    var d = 2 * 6371008.8 * Math.asin(Math.sqrt(h));
    var y = Math.sin(dl) * Math.cos(p2), x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
    return { m: d, brg: (Math.atan2(y, x) * R2D + 360) % 360 };
  }
  function destination(lat, lon, brg, m) {
    var d = m / 6371008.8, p1 = lat * D2R, t = brg * D2R;
    var p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(t));
    var l2 = lon * D2R + Math.atan2(Math.sin(t) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
    return { lat: p2 * R2D, lon: ((l2 * R2D + 540) % 360) - 180 };
  }

  /* ---------------- sun (NOAA solar calculator algorithm) ---------------- */
  function jd(date) { return date.getTime() / 86400000 + 2440587.5; }
  function sunPos(date) {
    var T = (jd(date) - 2451545) / 36525;
    var L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360, Ms = 357.52911 + T * (35999.05029 - 0.0001537 * T);
    var e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T);
    var C = Math.sin(Ms * D2R) * (1.914602 - T * (0.004817 + 0.000014 * T)) + Math.sin(2 * Ms * D2R) * (0.019993 - 0.000101 * T) + Math.sin(3 * Ms * D2R) * 0.000289;
    var lam = L0 + C - 0.00569 - 0.00478 * Math.sin((125.04 - 1934.136 * T) * D2R);
    var eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60, eps = eps0 + 0.00256 * Math.cos((125.04 - 1934.136 * T) * D2R);
    var dec = Math.asin(Math.sin(eps * D2R) * Math.sin(lam * D2R)) * R2D;
    var ra = Math.atan2(Math.cos(eps * D2R) * Math.sin(lam * D2R), Math.cos(lam * D2R)) * R2D;
    var yv = Math.tan(eps * D2R / 2) * Math.tan(eps * D2R / 2);
    var eqt = 4 * R2D * (yv * Math.sin(2 * L0 * D2R) - 2 * e * Math.sin(Ms * D2R) + 4 * e * yv * Math.sin(Ms * D2R) * Math.cos(2 * L0 * D2R)
      - 0.5 * yv * yv * Math.sin(4 * L0 * D2R) - 1.25 * e * e * Math.sin(2 * Ms * D2R));
    return { dec: dec, ra: (ra + 360) % 360, eqt: eqt };
  }
  function gmst(date) { var d = jd(date) - 2451545; return (280.46061837 + 360.98564736629 * d) % 360; }
  function altAz(ra, dec, date, lat, lon) {
    var H = (gmst(date) + lon - ra) * D2R, p = lat * D2R, dd = dec * D2R;
    var alt = Math.asin(Math.sin(p) * Math.sin(dd) + Math.cos(p) * Math.cos(dd) * Math.cos(H));
    var az = Math.atan2(-Math.sin(H) * Math.cos(dd), Math.cos(p) * Math.sin(dd) - Math.sin(p) * Math.cos(dd) * Math.cos(H));
    return { alt: alt * R2D, az: (az * R2D + 360) % 360 };
  }
  function sunAlt(date, lat, lon) { var s = sunPos(date); return altAz(s.ra, s.dec, date, lat, lon).alt; }
  /* ---------------- moon (low precision, Meeus / Schlyter; good to a few minutes for rise and set) ---------------- */
  function moonPos(date) {
    var d = jd(date) - 2451543.5;
    var N = (125.1228 - 0.0529538083 * d) * D2R, i = 5.1454 * D2R, w = (318.0634 + 0.1643573223 * d) * D2R, a = 60.2666, e = 0.0549;
    var Mm = ((115.3654 + 13.0649929509 * d) % 360) * D2R;
    var Ms = ((356.0470 + 0.9856002585 * d) % 360) * D2R, ws = (282.9404 + 4.70935e-5 * d) * D2R, Ls = Ms + ws;
    var E = Mm + e * Math.sin(Mm) * (1 + e * Math.cos(Mm));
    for (var k = 0; k < 5; k++) E = E - (E - e * Math.sin(E) - Mm) / (1 - e * Math.cos(E));
    var xv = a * (Math.cos(E) - e), yv = a * Math.sqrt(1 - e * e) * Math.sin(E), v = Math.atan2(yv, xv), r = Math.sqrt(xv * xv + yv * yv);
    var xh = r * (Math.cos(N) * Math.cos(v + w) - Math.sin(N) * Math.sin(v + w) * Math.cos(i));
    var yh = r * (Math.sin(N) * Math.cos(v + w) + Math.cos(N) * Math.sin(v + w) * Math.cos(i));
    var zh = r * Math.sin(v + w) * Math.sin(i);
    var lon = Math.atan2(yh, xh), lat = Math.atan2(zh, Math.sqrt(xh * xh + yh * yh));
    var Lm = Mm + w + N, Dm = Lm - Ls, Fm = Lm - N;
    lon += (-1.274 * Math.sin(Mm - 2 * Dm) + 0.658 * Math.sin(2 * Dm) - 0.186 * Math.sin(Ms) - 0.059 * Math.sin(2 * Mm - 2 * Dm) - 0.057 * Math.sin(Mm - 2 * Dm + Ms)
      + 0.053 * Math.sin(Mm + 2 * Dm) + 0.046 * Math.sin(2 * Dm - Ms) + 0.041 * Math.sin(Mm - Ms) - 0.035 * Math.sin(Dm) - 0.031 * Math.sin(Mm + Ms)
      - 0.015 * Math.sin(2 * Fm - 2 * Dm) + 0.011 * Math.sin(Mm - 4 * Dm)) * D2R;
    lat += (-0.173 * Math.sin(Fm - 2 * Dm) - 0.055 * Math.sin(Mm - Fm - 2 * Dm) - 0.046 * Math.sin(Mm + Fm - 2 * Dm) + 0.033 * Math.sin(Fm + 2 * Dm) + 0.017 * Math.sin(2 * Mm + Fm)) * D2R;
    r += -0.58 * Math.cos(Mm - 2 * Dm) - 0.46 * Math.cos(2 * Dm);
    var ecl = (23.4393 - 3.563e-7 * d) * D2R;
    var xe = Math.cos(lon) * Math.cos(lat), ye = Math.sin(lon) * Math.cos(lat), ze = Math.sin(lat);
    var ye2 = ye * Math.cos(ecl) - ze * Math.sin(ecl), ze2 = ye * Math.sin(ecl) + ze * Math.cos(ecl);
    return { ra: (Math.atan2(ye2, xe) * R2D + 360) % 360, dec: Math.atan2(ze2, Math.sqrt(xe * xe + ye2 * ye2)) * R2D, dist: r, elong: Dm };
  }
  function moonAlt(date, lat, lon) {
    var m = moonPos(date), h = altAz(m.ra, m.dec, date, lat, lon).alt;
    return h - Math.asin(1 / m.dist) * R2D * Math.cos(h * D2R); // topocentric parallax
  }
  function moonPhase(date) {
    var m = moonPos(date), s = sunPos(date);
    var el = Math.acos(Math.cos((m.ra - s.ra) * D2R) * Math.cos(m.dec * D2R) * Math.cos(s.dec * D2R) + Math.sin(m.dec * D2R) * Math.sin(s.dec * D2R));
    var frac = (1 - Math.cos(el)) / 2;
    var ageDays = (((jd(date) - 2451550.1) / 29.530588853) % 1 + 1) % 1 * 29.530588853;
    var names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent"];
    return { frac: frac, age: ageDays, name: names[Math.floor((ageDays / 29.530588853) * 8 + 0.5) % 8] };
  }
  /* rise/set by scanning altitude through the day: h0 is the altitude of the event */
  function events(altFn, day0, lat, lon, h0) {
    var out = [], step = 10 * 60000, t = day0.getTime(), prev = altFn(new Date(t), lat, lon) - h0;
    for (var k = 1; k <= 144; k++) {
      var t2 = day0.getTime() + k * step, cur = altFn(new Date(t2), lat, lon) - h0;
      if ((prev < 0) !== (cur < 0)) {
        var lo = t2 - step, hi = t2, flo = prev;
        for (var it = 0; it < 20; it++) { var mid = (lo + hi) / 2, fm = altFn(new Date(mid), lat, lon) - h0; if ((fm < 0) === (flo < 0)) { lo = mid; flo = fm; } else hi = mid; }
        out.push({ t: new Date((lo + hi) / 2), rise: cur > 0 });
      }
      prev = cur;
    }
    return out;
  }
  function sunTimes(day0, lat, lon) {
    var pick = function (h0) { var ev = events(sunAlt, day0, lat, lon, h0), r = null, s = null; ev.forEach(function (x) { if (x.rise && !r) r = x.t; if (!x.rise) s = x.t; }); return [r, s]; };
    var rs = pick(-0.833), civ = pick(-6), nau = pick(-12);
    // solar noon: highest point
    var best = null, bt = null; for (var k = 0; k <= 288; k++) { var t = new Date(day0.getTime() + k * 300000), a = sunAlt(t, lat, lon); if (best === null || a > best) { best = a; bt = t; } }
    var lo = bt.getTime() - 300000, hi = bt.getTime() + 300000;   // golden-section refine to the second
    for (var it = 0; it < 30; it++) { var m1 = lo + (hi - lo) * 0.382, m2 = lo + (hi - lo) * 0.618; if (sunAlt(new Date(m1), lat, lon) > sunAlt(new Date(m2), lat, lon)) hi = m2; else lo = m1; }
    bt = new Date((lo + hi) / 2); best = sunAlt(bt, lat, lon);
    return { rise: rs[0], set: rs[1], civilDawn: civ[0], civilDusk: civ[1], nautDawn: nau[0], nautDusk: nau[1], noon: bt, noonAlt: best };
  }
  function moonTimes(day0, lat, lon) {
    var ev = events(moonAlt, day0, lat, lon, -0.833), r = null, s = null;
    ev.forEach(function (x) { if (x.rise && !r) r = x.t; if (!x.rise && !s) s = x.t; });
    return { rise: r, set: s };
  }

  /* ---------------- World Magnetic Model (spherical harmonics, degree 12) ---------------- */
  function wmmLoad(cofText) {
    var lines = cofText.split(/\r?\n/), head = lines[0].trim().split(/\s+/), epoch = +head[0], c = [];
    for (var i = 1; i < lines.length; i++) {
      var p = lines[i].trim().split(/\s+/); if (p.length < 6 || /^9{6,}/.test(p[0])) continue;
      c.push([+p[0], +p[1], +p[2], +p[3], +p[4], +p[5]]);
    }
    return { epoch: epoch, model: head[1], coef: c };
  }
  function wmm(model, lat, lon, altKm, decYear) {
    var nmax = 12, dt = decYear - model.epoch, g = [], h = [], i, n, m;
    for (n = 0; n <= nmax; n++) { g.push([]); h.push([]); for (m = 0; m <= nmax; m++) { g[n].push(0); h[n].push(0); } }
    model.coef.forEach(function (r) { n = r[0]; m = r[1]; g[n][m] = r[2] + dt * r[4]; h[n][m] = r[3] + dt * r[5]; });
    // geodetic to geocentric spherical
    var a = 6378.137, b = 6356.7523142, a2 = a * a, b2 = b * b, slat = Math.sin(lat * D2R), clat = Math.cos(lat * D2R);
    var q = Math.sqrt(a2 - (a2 - b2) * slat * slat), q1 = altKm * q, q2 = ((q1 + a2) / (q1 + b2)) * ((q1 + a2) / (q1 + b2));
    var ct = slat / Math.sqrt(q2 * clat * clat + slat * slat), st = Math.sqrt(1 - ct * ct);
    var r2 = altKm * altKm + 2 * q1 + (a2 * a2 - (a2 * a2 - b2 * b2) * slat * slat) / (q * q), r = Math.sqrt(r2);
    var d = Math.sqrt(a2 * clat * clat + b2 * slat * slat), ca = (altKm + d) / r, sa = (a2 - b2) * clat * slat / (r * d);
    var re = 6371.2, ar = re / r;
    // Schmidt semi-normalized associated Legendre functions and derivatives
    var P = [], dP = [];
    for (n = 0; n <= nmax; n++) { P.push([]); dP.push([]); for (m = 0; m <= nmax; m++) { P[n].push(0); dP[n].push(0); } }
    P[0][0] = 1; dP[0][0] = 0;
    for (n = 1; n <= nmax; n++) for (m = 0; m <= n; m++) {
      if (n === m) { var k = n === 1 ? 1 : Math.sqrt(1 - 1 / (2 * n)); P[n][m] = k * st * P[n - 1][m - 1] * (n === 1 ? 1 : 1); dP[n][m] = k * (st * dP[n - 1][m - 1] + ct * P[n - 1][m - 1]); if (n === 1) { P[1][1] = st; dP[1][1] = ct; } }
      else { var kk = Math.sqrt(n * n - m * m), c1 = (2 * n - 1) / kk, c2 = n > 1 ? Math.sqrt((n - 1) * (n - 1) - m * m) / kk : 0;
        P[n][m] = c1 * ct * P[n - 1][m] - (n > 1 ? c2 * P[n - 2][m] : 0); dP[n][m] = c1 * (ct * dP[n - 1][m] - st * P[n - 1][m]) - (n > 1 ? c2 * dP[n - 2][m] : 0); }
    }
    var lam = lon * D2R, Br = 0, Bt = 0, Bp = 0, arn = ar * ar;
    for (n = 1; n <= nmax; n++) {
      arn *= ar;
      for (m = 0; m <= n; m++) {
        var cm = Math.cos(m * lam), sm = Math.sin(m * lam), gh = g[n][m] * cm + h[n][m] * sm;
        Br += arn * (n + 1) * gh * P[n][m];
        Bt -= arn * gh * dP[n][m];
        Bp += arn * m * (g[n][m] * sm - h[n][m] * cm) * P[n][m] / (st || 1e-10);
      }
    }
    var X = -Bt, Y = Bp, Z = -Br;  // geocentric north, east, down
    var Xg = X * ca + Z * sa, Zg = -X * sa + Z * ca;   // rotate to geodetic
    return { dec: Math.atan2(Y, Xg) * R2D, inc: Math.atan2(Zg, Math.sqrt(Xg * Xg + Y * Y)) * R2D, H: Math.sqrt(Xg * Xg + Y * Y), F: Math.sqrt(Xg * Xg + Y * Y + Zg * Zg) };
  }

  /* ---------------- tides (harmonic prediction, NOAA constants) ---------------- */
  // Doodson numbers on (tau, s, h, p, N', p1) plus phase in degrees; speeds come out of the same numbers.
  var DOOD = {
    M2: [2, 0, 0, 0, 0, 0, 0], S2: [2, 2, -2, 0, 0, 0, 0], N2: [2, -1, 0, 1, 0, 0, 0], K1: [1, 1, 0, 0, 0, 0, -90], M4: [4, 0, 0, 0, 0, 0, 0],
    O1: [1, -1, 0, 0, 0, 0, 90], M6: [6, 0, 0, 0, 0, 0, 0], MK3: [3, 1, 0, 0, 0, 0, -90], S4: [4, 4, -4, 0, 0, 0, 0], MN4: [4, -1, 0, 1, 0, 0, 0],
    NU2: [2, -1, 2, -1, 0, 0, 0], S6: [6, 6, -6, 0, 0, 0, 0], MU2: [2, -2, 2, 0, 0, 0, 0], "2N2": [2, -2, 0, 2, 0, 0, 0], OO1: [1, 3, 0, 0, 0, 0, -90],
    LAM2: [2, 1, -2, 1, 0, 0, 180], S1: [1, 1, -1, 0, 0, 0, 0], M1: [1, 0, 0, 1, 0, 0, -90], J1: [1, 2, 0, -1, 0, 0, -90], MM: [0, 1, 0, -1, 0, 0, 0],
    SSA: [0, 0, 2, 0, 0, 0, 0], SA: [0, 0, 1, 0, 0, 0, 0], MSF: [0, 2, -2, 0, 0, 0, 0], MF: [0, 2, 0, 0, 0, 0, 0], RHO: [1, -2, 2, -1, 0, 0, 90],
    Q1: [1, -2, 0, 1, 0, 0, 90], T2: [2, 2, -3, 0, 0, 1, 0], R2: [2, 2, -1, 0, 0, -1, 180], "2Q1": [1, -3, 0, 2, 0, 0, 90], P1: [1, 1, -2, 0, 0, 0, 90],
    "2SM2": [2, 4, -4, 0, 0, 0, 0], M3: [3, 0, 0, 0, 0, 0, 180], L2: [2, 1, 0, -1, 0, 0, 180], "2MK3": [3, -1, 0, 0, 0, 0, 90], K2: [2, 2, 0, 0, 0, 0, 0],
    M8: [8, 0, 0, 0, 0, 0, 0], MS4: [4, 2, -2, 0, 0, 0, 0]
  };
  function astro(date) {
    var T = (jd(date) - 2451545.0) / 36525, Th = date.getUTCHours() + date.getUTCMinutes() / 60 + date.getUTCSeconds() / 3600 + date.getUTCMilliseconds() / 3600000;
    var s = 218.3164477 + 481267.88123421 * T - 0.0015786 * T * T, h = 280.46646 + 36000.76983 * T + 0.0003032 * T * T;
    var p = 83.3532465 + 4069.0137287 * T - 0.0103200 * T * T, N = 125.04452 - 1934.136261 * T + 0.0020708 * T * T, p1 = 282.93734 + 1.71946 * T;
    var tau = 15 * Th + 180 + h - s;   // mean lunar time
    return { tau: tau, s: s, h: h, p: p, N: N, Np: -N, p1: p1 };
  }
  function nodal(N) {
    var n = N * D2R, I = Math.acos(0.91370 - 0.03569 * Math.cos(n)), nu = Math.asin(0.08974 * Math.sin(n) / Math.sin(I));
    var xi = n - 2 * Math.atan(0.64412 * Math.tan(n / 2)) - nu;
    var nup = Math.atan2(Math.sin(2 * I) * Math.sin(nu), Math.sin(2 * I) * Math.cos(nu) + 0.3347);
    var nupp2 = Math.atan2(Math.sin(I) * Math.sin(I) * Math.sin(2 * nu), Math.sin(I) * Math.sin(I) * Math.cos(2 * nu) + 0.0727);
    var fM2 = Math.pow(Math.cos(I / 2), 4) / 0.9154, uM2 = 2 * xi - 2 * nu;
    var fO1 = Math.sin(I) * Math.pow(Math.cos(I / 2), 2) / 0.3800, uO1 = 2 * xi - nu;
    var fK1 = Math.sqrt(0.8965 * Math.pow(Math.sin(2 * I), 2) + 0.6001 * Math.sin(2 * I) * Math.cos(nu) + 0.1006), uK1 = -nup;
    var fK2 = Math.sqrt(19.0444 * Math.pow(Math.sin(I), 4) + 2.7702 * Math.pow(Math.sin(I), 2) * Math.cos(2 * nu) + 0.0981), uK2 = -nupp2;
    var fJ1 = Math.sin(2 * I) / 0.7214, uJ1 = -nu, fOO1 = Math.sin(I) * Math.pow(Math.sin(I / 2), 2) / 0.0164, uOO1 = -2 * xi - nu;
    var fMf = Math.pow(Math.sin(I), 2) / 0.1578, uMf = -2 * xi, fMm = (2 / 3 - Math.pow(Math.sin(I), 2)) / 0.5021;
    var F = {
      M2: [fM2, uM2], N2: [fM2, uM2], "2N2": [fM2, uM2], MU2: [fM2, uM2], NU2: [fM2, uM2], LAM2: [fM2, uM2], MSF: [fM2, -uM2],
      S2: [1, 0], S4: [1, 0], S6: [1, 0], T2: [1, 0], R2: [1, 0], P1: [1, 0], S1: [1, 0], SA: [1, 0], SSA: [1, 0],
      O1: [fO1, uO1], Q1: [fO1, uO1], "2Q1": [fO1, uO1], RHO: [fO1, uO1], K1: [fK1, uK1], K2: [fK2, uK2], J1: [fJ1, uJ1], OO1: [fOO1, uOO1],
      MF: [fMf, uMf], MM: [fMm, 0], M4: [fM2 * fM2, 2 * uM2], MN4: [fM2 * fM2, 2 * uM2], MS4: [fM2, uM2], M6: [Math.pow(fM2, 3), 3 * uM2],
      M8: [Math.pow(fM2, 4), 4 * uM2], MK3: [fM2 * fK1, uM2 + uK1], "2MK3": [fM2 * fM2 * fK1, 2 * uM2 - uK1], M3: [Math.pow(fM2, 1.5), 1.5 * uM2],
      "2SM2": [fM2, -uM2], L2: null, M1: null
    };
    return { F: F, I: I, nu: nu, xi: xi, fM2: fM2, uM2: uM2, fO1: fO1, uO1: uO1 };
  }
  function nodalPdep(nd, p) {   // L2 and M1 depend on the lunar perigee too (Schureman 215, 206)
    var P = (p - nd.xi * R2D) * D2R, I = nd.I;
    var Ra = 1 / Math.sqrt(1 - 12 * Math.pow(Math.tan(I / 2), 2) * Math.cos(2 * P) + 36 * Math.pow(Math.tan(I / 2), 4));
    var R = Math.atan2(Math.sin(2 * P), (1 / (6 * Math.pow(Math.tan(I / 2), 2)) - Math.cos(2 * P)));
    // M1 after Schureman 197, 202 and 206: argument T - s + h - 90 + xi - nu + Q. DOOD carries + p for the speed, so it is taken off here.
    var ci = Math.cos(I), ch = Math.cos(I / 2);
    var Q = Math.atan2((5 * ci - 1) * Math.sin(P), (7 * ci + 1) * Math.cos(P));
    var invQa = Math.sqrt(0.25 + 1.5 * ci * Math.cos(2 * P) / (ch * ch) + 2.25 * ci * ci / Math.pow(ch, 4));
    return { L2: [nd.fM2 / Ra, nd.uM2 - R], M1: [nd.fO1 * invQa, nd.xi - nd.nu + Q - p * D2R] };
  }
  function tideModel(harcon, z0) {
    var cons = [];
    harcon.forEach(function (c) { var k = c.name.toUpperCase(); if (DOOD[k] && c.amplitude) cons.push({ k: k, A: c.amplitude, G: c.phase_GMT }); });
    return { cons: cons, z0: z0 };
  }
  function tideAt(model, date) {
    var a = astro(date), nd = nodal(a.N), pd = nodalPdep(nd, a.p), hgt = model.z0;
    model.cons.forEach(function (c) {
      var d = DOOD[c.k], V = d[0] * a.tau + d[1] * a.s + d[2] * a.h + d[3] * a.p + d[4] * a.Np + d[5] * a.p1 + d[6];
      var fu = nd.F[c.k] || pd[c.k] || [1, 0];
      hgt += fu[0] * c.A * Math.cos((V + fu[1] * R2D - c.G) * D2R);
    });
    return hgt;
  }
  function tideExtremes(model, t0, hours) {
    var out = [], step = 6 * 60000, prev = tideAt(model, new Date(t0.getTime() - step)), cur = tideAt(model, t0);
    for (var k = 1; k <= hours * 10; k++) {
      var t = new Date(t0.getTime() + k * step), nx = tideAt(model, t);
      if ((cur > prev && cur >= nx) || (cur < prev && cur <= nx)) {
        // refine with a parabola through the three points
        var tc = t0.getTime() + (k - 1) * step, den = prev - 2 * cur + nx, off = den ? 0.5 * (prev - nx) / den : 0;
        var tt = new Date(tc + off * step), hv = tideAt(model, tt);
        out.push({ t: tt, h: hv, high: cur > prev });
      }
      prev = cur; cur = nx;
    }
    return out;
  }

  return { toUTM: toUTM, fromUTM: fromUTM, toMGRS: toMGRS, fromMGRS: fromMGRS, parse: parse, dms: dms, inverse: inverse, destination: destination,
    sunPos: sunPos, sunAlt: sunAlt, sunTimes: sunTimes, moonPos: moonPos, moonPhase: moonPhase, moonTimes: moonTimes,
    wmmLoad: wmmLoad, wmm: wmm, tideModel: tideModel, tideAt: tideAt, tideExtremes: tideExtremes, astro: astro, DOOD: DOOD };
})();
if (typeof module !== "undefined") module.exports = NAV;
