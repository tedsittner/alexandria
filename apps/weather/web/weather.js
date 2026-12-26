/* Alexandria weather page: current conditions, graphs and day-by-day table from the Pi's weather service. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var S = { now: null, sel: null, hours: 24, hist: null };
  var STALE = 10 * 60;           // seconds without a report before the station is called stale
  var SVGNS = "http://www.w3.org/2000/svg";
  function cssv(name, dflt) { var v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return v || dflt; }
  var DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];

  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function api(p) { return fetch("/api/weather/" + p, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }
  function n(v) { return typeof v === "number" && isFinite(v) ? v : null; }
  function f(v, d) { v = n(v); return v === null ? "–" : v.toFixed(d || 0); }
  function txt(id, s) { $(id).textContent = s; }
  function dir16(d) { return DIRS[Math.round(((d % 360) + 360) % 360 / 22.5) % 16]; }
  function ago(sec) {
    if (sec < 90) return "just now";
    if (sec < 3600) return Math.round(sec / 60) + " min ago";
    if (sec < 86400 * 2) return Math.round(sec / 3600) + " h ago";
    return Math.round(sec / 86400) + " days ago";
  }
  function clock(t) { return new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); }

  // ---- weather arithmetic (NWS formulas, °F and mph) ----
  function dewpoint(t, rh) {
    if (n(t) === null || !(rh > 0)) return null;
    var c = (t - 32) / 1.8, a = 17.625, b = 243.04, g = Math.log(rh / 100) + a * c / (b + c);
    return b * g / (a - g) * 1.8 + 32;
  }
  function heatIndex(t, rh) {
    var hi = 0.5 * (t + 61 + (t - 68) * 1.2 + rh * 0.094);
    if ((hi + t) / 2 < 80) return hi;
    hi = -42.379 + 2.04901523 * t + 10.14333127 * rh - 0.22475541 * t * rh - 0.00683783 * t * t -
      0.05481717 * rh * rh + 0.00122874 * t * t * rh + 0.00085282 * t * rh * rh - 0.00000199 * t * t * rh * rh;
    if (rh < 13 && t >= 80 && t <= 112) hi -= (13 - rh) / 4 * Math.sqrt((17 - Math.abs(t - 95)) / 17);
    else if (rh > 85 && t >= 80 && t <= 87) hi += (rh - 85) / 10 * ((87 - t) / 5);
    return hi;
  }
  function feels(t, rh, w) {
    if (n(t) === null) return null;
    if (t <= 50 && w > 3) return 35.74 + 0.6215 * t - 35.75 * Math.pow(w, 0.16) + 0.4275 * t * Math.pow(w, 0.16);
    if (t >= 80 && rh > 0) return heatIndex(t, rh);
    return t;
  }

  // ---- stations ----
  function load() {
    return api("now").then(function (d) {
      S.now = d;
      var sts = d.stations;
      if (S.sel && !sts.some(function (s) { return s.mac === S.sel; })) S.sel = null;
      $("msg").hidden = sts.length > 0;
      if (!sts.length) {
        $("msg").textContent = "No weather station has reported yet. See “Connecting a weather station” below.";
        ["current", "graphs", "dayssec"].forEach(function (id) { $(id).hidden = true; });
        txt("updated", "");
        $("stations").textContent = "";
        online();
        return false;
      }
      if (!S.sel || !sts.some(function (s) { return s.mac === S.sel; })) {
        var saved = store("alx-weather-station");
        var pick = sts.filter(function (s) { return s.mac === saved; })[0];
        if (!pick) pick = sts.slice().sort(function (a, b) { return (b.last_seen || 0) - (a.last_seen || 0); })[0];
        S.sel = pick.mac;
      }
      chips();
      current();
      online();
      return true;
    }).catch(function (e) {
      $("msg").hidden = false;
      $("msg").textContent = "The weather service isn't answering (" + e.message + "). Try again in a minute.";
    });
  }
  function station() { return S.now.stations.filter(function (s) { return s.mac === S.sel; })[0]; }

  function chips() {
    var box = $("stations");
    box.textContent = "";
    S.now.stations.forEach(function (s) {
      var b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-pressed", s.mac === S.sel ? "true" : "false");
      b.title = (s.model || s.stationtype || "") + " " + s.mac;
      var led = document.createElement("span");
      led.className = "led" + (S.now.now - (s.ts || 0) > STALE ? " stale" : "");
      b.appendChild(led);
      b.appendChild(document.createTextNode(s.name));
      b.onclick = function () {
        S.sel = s.mac; store("alx-weather-station", s.mac);
        chips(); current(); graphs(); daysTable();
      };
      box.appendChild(b);
    });
  }

  function current() {
    var s = station(), L = s.latest || {}, now = S.now.now;
    $("current").hidden = false; $("graphs").hidden = false; $("dayssec").hidden = false;
    var age = s.ts ? now - s.ts : null;
    txt("updated", s.ts ? (s.name + (s.model ? " (" + s.model + ")" : "") + " · reported " + ago(age) + " at " + clock(s.ts) +
      (s.source === "awn" ? " · via ambientweather.net" : " · direct from the console")) : "");
    var t = n(L.tempf), rh = n(L.humidity), w = n(L.windspeedmph);
    txt("c-temp", f(t, 1));
    var fl = feels(t, rh, w || 0);
    txt("c-feels", fl !== null && Math.abs(fl - t) >= 1 ? "Feels like " + f(fl) + "°" : "");
    var td = s.today || {};
    txt("c-hilo", td.high != null ? "Today: high " + f(td.high) + "°, low " + f(td.low) + "°" : "");
    txt("c-wind", f(w));
    var bits = [];
    if (n(L.windgustmph) !== null) bits.push("gust " + f(L.windgustmph));
    if (n(L.maxdailygust) !== null) bits.push("top today " + f(L.maxdailygust));
    if (n(L.winddir) !== null) bits.unshift("from " + dir16(L.winddir) + " (" + f(L.winddir) + "°)");
    txt("c-wind2", bits.join(" · "));
    compass(n(L.winddir), w);
    txt("c-baro", f(L.baromrelin, 2));
    txt("c-trend", trend(n(L.baromrelin), n(s.baro_3h_ago)).text);
    txt("c-hum", f(rh));
    var dp = dewpoint(t, rh);
    txt("c-dew", dp !== null ? "Dew point " + f(dp) + "°" : "");
    txt("c-rain", f(L.dailyrainin, 2));
    var r2 = [];
    if (n(L.hourlyrainin) > 0) r2.push(f(L.hourlyrainin, 2) + " in/hr now");
    if (n(L.eventrainin) !== null) r2.push("storm " + f(L.eventrainin, 2));
    if (n(L.weeklyrainin) !== null) r2.push("week " + f(L.weeklyrainin, 2));
    if (n(L.monthlyrainin) !== null) r2.push("month " + f(L.monthlyrainin, 2));
    var yr = n(L.yearlyrainin) !== null ? L.yearlyrainin : L.totalrainin;
    if (n(yr) !== null) r2.push("year " + f(yr, 2));
    txt("c-rain2", r2.join(" · "));
    txt("c-uv", f(L.uv));
    txt("c-solar", n(L.solarradiation) !== null ? f(L.solarradiation) + " W/m² sunlight" : "");
    txt("c-in", f(L.tempinf, 1));
    txt("c-in2", n(L.humidityin) !== null ? f(L.humidityin) + "% humidity inside" : "");
    alerts(s, age, t, fl, rh);
  }

  // status of the online source (ambientweather.net), shown in the "Connecting" section
  function online() {
    var o = S.now.online || {}, el = $("online"), t;
    if (!o.configured) t = "Online source: not set up. The library only has what the consoles send it directly.";
    else if (o.error && (!o.last_ok || o.last_error > o.last_ok)) t = "Online source: paused, " + o.error + ". The consoles' direct reports still arrive.";
    else if (o.last_ok) t = "Online source: connected to ambientweather.net, last checked " + ago(S.now.now - o.last_ok) + ".";
    else t = "Online source: starting.";
    var s = station();
    if (o.configured && s && s.history_from) t += " History for " + s.name + " goes back to " +
      new Date(s.history_from * 1000).toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" }) +
      (s.history_complete ? "." : " so far (still loading older readings).");
    el.textContent = t;
  }

  function trend(p, p3) {
    if (p === null || p3 === null) return { text: "", d: 0 };
    var d = p - p3, a = Math.abs(d), word;
    if (a < 0.02) word = "Steady";
    else if (a < 0.06) word = d > 0 ? "Rising slowly" : "Falling slowly";
    else if (a < 0.18) word = d > 0 ? "Rising" : "Falling";
    else word = d > 0 ? "Rising fast" : "Falling fast";
    return { text: word + " (" + (d >= 0 ? "+" : "") + d.toFixed(2) + " in 3 h)", d: d };
  }

  function alerts(s, age, t, fl, rh) {
    var box = $("c-alerts"), L = s.latest || {};
    box.textContent = "";
    function add(msg, bad) { var d = document.createElement("div"); d.className = "alert" + (bad ? " bad" : ""); d.textContent = msg; box.appendChild(d); }
    if (age !== null && age > STALE) add("No report from " + s.name + " since " + ago(age) + ". These readings are old: " +
      (s.source === "awn" ? "the library has no internet right now, and this console isn't sending to the library directly (see Connecting a weather station below)."
        : "check the console's WiFi and its Customized setting."), true);
    if (L.battout === 0) add("Outdoor sensor battery is low.", true);
    if (L.battin === 0) add("Indoor sensor battery is low.");
    if (t !== null && t <= 34) add("Near or below freezing: frost likely. Protect pipes, plants and animals' water.");
    if (fl !== null && fl >= 90) add("Heat index " + f(fl) + "°F: heat stress likely with work in the sun.", fl >= 103);
    if (fl !== null && t !== null && t <= 50 && fl <= 0) add("Wind chill " + f(fl) + "°F: frostbite possible on exposed skin.", true);
    if (n(L.windgustmph) >= 40) add("Gusts of " + f(L.windgustmph) + " mph.", n(L.windgustmph) >= 58);
    var tr = trend(n(L.baromrelin), n(s.baro_3h_ago));
    if (tr.d <= -0.18) add("Pressure falling fast: wind or a storm is likely within hours.");
  }

  function compass(d, w) {
    var svg = $("c-compass"), h = "";
    var line = cssv("--line", "#2d3238"), muted = cssv("--muted", "#9aa2ab"), tape = cssv("--tape", "#e3b21f");
    h += '<circle r="44" fill="none" stroke="' + line + '" stroke-width="2"/>';
    [["N", 0], ["E", 90], ["S", 180], ["W", 270]].forEach(function (p) {
      var a = p[1] * Math.PI / 180;
      h += '<text x="' + (34 * Math.sin(a)).toFixed(1) + '" y="' + (-34 * Math.cos(a) + 4).toFixed(1) +
        '" text-anchor="middle" font-size="11" fill="' + muted + '">' + p[0] + '</text>';
    });
    if (d !== null) {
      // arrow comes in from the direction the wind blows from, pointing downwind
      h += '<g transform="rotate(' + d + ')"><path d="M0,-44 L7,-28 L2,-28 L2,18 L-2,18 L-2,-28 L-7,-28 Z" fill="' +
        (w > 0 ? tape : muted) + '" transform="rotate(180 0 -13)"/></g>';
    }
    svg.innerHTML = h;
  }

  // ---- graphs ----
  var CHARTS = [
    { id: "temp", title: "Temperature", unit: "°F", series: [
      { k: "tempf", name: "Outside", color: "#f4a261" },
      { k: "dew", name: "Dew point", color: "#6fa8dc" }] },
    { id: "wind", title: "Wind", unit: "mph", zero: true, series: [
      { k: "windspeedmph", name: "Average", color: "#5ec4c8" },
      { k: "gust", name: "Top gust", color: "#e3b21f", dots: true }] },
    { id: "baro", title: "Pressure", unit: "inHg", dec: 2, series: [{ k: "baromrelin", name: "Pressure", color: "#c9b3f5" }] },
    { id: "rain", title: "Rain", unit: "in", dec: 2, zero: true, bars: true, series: [{ k: "rain", name: "Rain", color: "#6fa8dc" }] },
    { id: "hum", title: "Humidity", unit: "%", series: [
      { k: "humidity", name: "Outside", color: "#6fcf8f" },
      { k: "humidityin", name: "Inside", color: "#9aa2ab" }] },
    { id: "sun", title: "Sunlight", unit: "W/m²", zero: true, series: [{ k: "solarradiation", name: "Sunlight", color: "#e3b21f" }] }
  ];

  function graphs() {
    if (!S.sel) return;
    var want = S.sel + "/" + S.hours;
    api("history?station=" + encodeURIComponent(S.sel) + "&hours=" + S.hours).then(function (h) {
      if (S.sel + "/" + S.hours !== want) return;
      h.points.forEach(function (p) { p.dew = dewpoint(p.tempf, p.humidity); });
      S.hist = h;
      drawAll();
    });
  }

  function drawAll() {
    var box = $("charts"), h = S.hist;
    box.textContent = "";
    CHARTS.forEach(function (c) {
      var has = h.points.some(function (p) { return c.series.some(function (s) { return n(p[s.k]) !== null; }); });
      if (!has && c.id !== "temp") return;
      var el = document.createElement("div");
      el.className = "chart";
      el.innerHTML = '<div class="head"><span class="title"></span><span class="read"></span></div><svg></svg><div class="key"></div>';
      el.querySelector(".title").textContent = c.title + (c.bars ? " (total " + sum(h.points, "rain").toFixed(2) + " in)" : "");
      var key = el.querySelector(".key");
      if (c.series.length > 1) c.series.forEach(function (s) {
        var sp = document.createElement("span"); sp.innerHTML = '<i style="background:' + s.color + '"></i>';
        sp.appendChild(document.createTextNode(s.name)); key.appendChild(sp);
      });
      box.appendChild(el);
      if (!has) { el.querySelector("svg").outerHTML = '<div class="nodata">No readings in this period.</div>'; return; }
      draw(el, c, h);
    });
  }
  function sum(pts, k) { return pts.reduce(function (a, p) { return a + (n(p[k]) || 0); }, 0); }

  function niceStep(span, count) {
    var raw = span / count, mag = Math.pow(10, Math.floor(Math.log10(raw))), r = raw / mag;
    return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * mag;
  }

  function draw(el, c, h) {
    var svg = el.querySelector("svg"), W = Math.max(280, svg.clientWidth || 560), H = 190;
    var L = 44, R = 8, T = 8, B = 22, pw = W - L - R, ph = H - T - B;
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    var t0 = h.since, t1 = h.now, pts = h.points;
    var lo = Infinity, hi = -Infinity;
    pts.forEach(function (p) { c.series.forEach(function (s) { var v = n(p[s.k]); if (v !== null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }); });
    if (c.zero) lo = Math.min(0, lo);
    if (hi - lo < (c.dec ? 0.1 : 2)) { var m = (hi + lo) / 2, half = c.dec ? 0.05 : 1; lo = c.zero ? 0 : m - half; hi = m + half; }
    var step = niceStep(hi - lo, 4);
    lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    var X = function (t) { return L + (t - t0) / (t1 - t0) * pw; };
    var Y = function (v) { return T + (hi - v) / (hi - lo) * ph; };
    var out = "", gl = cssv("--line", "#2d3238"), ink = cssv("--ink", "#e8eaed");
    for (var v = lo; v <= hi + step / 2; v += step) {
      out += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '" stroke="' + gl + '"/>';
      out += '<text x="' + (L - 6) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end">' + (+v.toFixed(c.dec || (step < 1 ? 1 : 0))) + '</text>';
    }
    var lastX = -1e9;
    xticks(t0, t1).forEach(function (tk) {
      if (X(tk.t) - lastX < 48) return;      // keep labels from running into each other
      lastX = X(tk.t);
      var x = lastX.toFixed(1);
      out += '<line x1="' + x + '" x2="' + x + '" y1="' + T + '" y2="' + (T + ph) + '" stroke="' + gl + '" stroke-opacity=".5"/>';
      out += '<text x="' + x + '" y="' + (H - 6) + '" text-anchor="middle">' + tk.label + '</text>';
    });
    var gap = h.bucket * 3.5;
    c.series.forEach(function (s) {
      if (c.bars) {
        var bw = Math.max(1, pw * h.bucket / (t1 - t0) - 1);
        pts.forEach(function (p) {
          var v = n(p[s.k]); if (!v) return;
          out += '<rect x="' + (X(p.t) - bw / 2).toFixed(1) + '" y="' + Y(v).toFixed(1) + '" width="' + bw.toFixed(1) +
            '" height="' + (Y(lo) - Y(v)).toFixed(1) + '" fill="' + s.color + '"/>';
        });
        return;
      }
      if (s.dots) {
        pts.forEach(function (p) { var v = n(p[s.k]); if (v !== null) out += '<circle cx="' + X(p.t).toFixed(1) + '" cy="' + Y(v).toFixed(1) + '" r="1.6" fill="' + s.color + '"/>'; });
        return;
      }
      var d = "", prev = null;
      pts.forEach(function (p) {
        var v = n(p[s.k]); if (v === null) { prev = null; return; }
        d += (prev === null || p.t - prev > gap ? "M" : "L") + X(p.t).toFixed(1) + "," + Y(v).toFixed(1);
        prev = p.t;
      });
      out += '<path d="' + d + '" fill="none" stroke="' + s.color + '" stroke-width="2" stroke-linejoin="round"/>';
    });
    out += '<line class="xh" x1="0" x2="0" y1="' + T + '" y2="' + (T + ph) + '" stroke="' + ink + '" stroke-width="1" visibility="hidden"/>';
    svg.innerHTML = out;
    var xh = svg.querySelector(".xh"), read = el.querySelector(".read");
    function at(ev) {
      var r = svg.getBoundingClientRect(), x = (ev.clientX - r.left) * W / r.width;
      var t = t0 + (x - L) / pw * (t1 - t0), best = null, bd = Infinity;
      pts.forEach(function (p) { var dd = Math.abs(p.t - t); if (dd < bd) { bd = dd; best = p; } });
      if (!best || bd > h.bucket * 2) { xh.setAttribute("visibility", "hidden"); read.textContent = ""; return; }
      var xx = X(best.t).toFixed(1);
      xh.setAttribute("x1", xx); xh.setAttribute("x2", xx); xh.setAttribute("visibility", "visible");
      var when = new Date(best.t * 1000).toLocaleString([], (t1 - t0) > 3 * 86400 ?
        { weekday: "short", month: "short", day: "numeric", hour: "numeric" } : { weekday: "short", hour: "numeric", minute: "2-digit" });
      var parts = c.series.map(function (s) {
        var v = n(best[s.k]); return (c.series.length > 1 ? s.name + " " : "") + (v === null ? "–" : v.toFixed(c.dec || (c.bars ? 2 : 0))) + " " + c.unit;
      });
      if (c.id === "wind" && n(best.winddir) !== null) parts.push("from " + dir16(best.winddir));
      if (c.id === "temp" && n(best.tmax) !== null && S.hours > 24) parts.push("range " + f(best.tmin) + "–" + f(best.tmax));
      read.textContent = when + ": " + parts.join(" · ");
    }
    svg.addEventListener("pointerdown", at);
    svg.addEventListener("pointermove", at);
  }

  function xticks(t0, t1) {
    var span = t1 - t0, out = [], d = new Date(t0 * 1000), stepH;
    if (span <= 26 * 3600) stepH = 3; else if (span <= 80 * 3600) stepH = 12; else stepH = 24;
    if (span > 40 * 86400) {      // monthly
      d = new Date(d.getFullYear(), d.getMonth() + 1, 1);
      while (d.getTime() / 1000 < t1) { out.push({ t: d.getTime() / 1000, label: d.toLocaleDateString([], { month: "short" }) }); d = new Date(d.getFullYear(), d.getMonth() + 1, 1); }
      return out;
    }
    var every = span > 10 * 86400 ? 5 : 1;
    d = new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, 0, 0);
    var i = 0;
    while (d.getTime() / 1000 < t1) {
      var t = d.getTime() / 1000;
      if (t > t0) {
        var hr = d.getHours();
        if (stepH < 24 || (hr === 0 && (d.getDate() - 1) % every === 0)) {
          var label = hr === 0 ? d.toLocaleDateString([], stepH < 24 ? { weekday: "short" } : (every > 1 ? { month: "short", day: "numeric" } : { weekday: "short", day: "numeric" }))
            : d.toLocaleTimeString([], { hour: "numeric" });
          out.push({ t: t, label: label });
        }
      }
      d = new Date(d.getFullYear(), d.getMonth(), d.getDate(), d.getHours() + stepH, 0, 0);
      if (++i > 500) break;
    }
    return out;
  }

  // ---- day table ----
  function daysTable() {
    if (!S.sel) return;
    var sel = S.sel;
    $("csv7").href = "/api/weather/csv?station=" + encodeURIComponent(sel) + "&days=7";
    $("csv365").href = "/api/weather/csv?station=" + encodeURIComponent(sel) + "&days=365";
    api("days?station=" + encodeURIComponent(sel) + "&days=60").then(function (d) {
      if (sel !== S.sel) return;
      var tb = $("days").querySelector("tbody");
      tb.textContent = "";
      d.days.forEach(function (o) {
        var tr = document.createElement("tr");
        var dt = new Date(o.date + "T12:00:00");
        [[dt.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }), ""],
         [o.high == null ? "–" : f(o.high) + "°", "hi"], [o.low == null ? "–" : f(o.low) + "°", "lo"],
         [o.rain ? o.rain.toFixed(2) + " in" : "0", ""], [o.gust == null ? "–" : f(o.gust) + " mph", ""]].forEach(function (c) {
          var td = document.createElement("td"); td.textContent = c[0]; if (c[1]) td.className = c[1]; tr.appendChild(td);
        });
        tb.appendChild(tr);
      });
      if (!d.days.length) tb.innerHTML = '<tr><td colspan="5" class="nodata">No readings yet.</td></tr>';
    });
  }

  // ---- start ----
  var saved = +store("alx-weather-hours");
  if ([24, 72, 168, 720, 8760].indexOf(saved) >= 0) S.hours = saved;
  Array.prototype.forEach.call($("ranges").querySelectorAll("button"), function (b) {
    b.setAttribute("aria-pressed", +b.dataset.h === S.hours ? "true" : "false");
    b.onclick = function () {
      S.hours = +b.dataset.h; store("alx-weather-hours", String(S.hours));
      Array.prototype.forEach.call($("ranges").querySelectorAll("button"), function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      graphs();
    };
  });
  var tick = 0;
  function cycle() {
    load().then(function (ok) {
      if (!ok) return;
      if (tick === 0 || S.hours <= 168) graphs();
      if (tick % 10 === 0) daysTable();
      tick++;
    });
  }
  cycle();
  setInterval(cycle, 60000);
  var rt;
  window.addEventListener("resize", function () { clearTimeout(rt); rt = setTimeout(function () { if (S.hist) drawAll(); }, 200); });
  window.__alxWeather = { S: S, dewpoint: dewpoint, feels: feels, trend: trend, dir16: dir16 };
})();
