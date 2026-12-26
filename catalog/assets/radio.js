// Alexandria radio finder: every frequency source in one table (data from /radio/radio.json, built by radio.py).
(function () {
  "use strict";
  var KEY = "alx-radio-finder", D = null, CN = {};
  var st = { c: "", q: "", t: "f", tx: "", v: "", m: "", so: "g", sw: true, off: [] };
  try { var sv = JSON.parse(localStorage.getItem(KEY) || "{}");
    ["c", "t", "so", "sw", "off"].forEach(function (k) { if (k in sv) st[k] = sv[k]; }); } catch (e) {}
  function save() { try { localStorage.setItem(KEY, JSON.stringify({ c: st.c, t: st.t, so: st.so, sw: st.sw, off: st.off })); } catch (e) {} }
  var $ = function (id) { return document.getElementById(id); };
  function e(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function f(x) { if (!x) return ""; var t = x.toFixed(5).replace(/0+$/, ""), d = t.split(".")[1] || ""; return d.length < 3 ? x.toFixed(3) : t; }
  function enc(n) { return n == 2 ? ' <span class="enc">encrypted</span>' : n == 1 ? ' <span class="enc">partly encrypted</span>' : ""; }
  function miles(a, b, c, d) { var r = Math.PI / 180, x = Math.sin((c - a) * r / 2), y = Math.sin((d - b) * r / 2);
    return 3958.8 * 2 * Math.asin(Math.sqrt(x * x + Math.cos(a * r) * Math.cos(c * r) * y * y)); }
  var SRC = {}, ANALOG = { FM: "FM", FMN: "NFM", AM: "AM", "FM / digital": "FM" };

  fetch("/radio/radio.json").then(function (r) { return r.json(); }).then(function (d) {
    D = d; d.sources.forEach(function (s) { SRC[s[0]] = s[1]; });
    if (location.hash === "#repeaters") { st.off = d.sources.map(function (s) { return s[0]; }).filter(function (k) { return k !== "rep"; }); st.t = "f"; }
    var homes = Object.keys(d.home);
    $("fc").innerHTML = '<option value="">All of Washington</option>' + homes.map(function (c) { return '<option value="' + e(c) + '">' + e(c) + '</option>'; }).join("") +
      '<option disabled>&mdash;&mdash;&mdash;&mdash;</option>' + d.counties.map(function (c) { return '<option value="' + e(c) + '">' + e(c) + '</option>'; }).join("");
    $("fc").value = st.c; if ($("fc").value !== st.c) { st.c = ""; $("fc").value = ""; }
    $("fsrc").innerHTML = d.sources.map(function (s) { var n = d.rows.filter(function (r) { return r[0] === s[0]; }).length;
      return n ? '<label><input type="checkbox" value="' + s[0] + '"' + (st.off.indexOf(s[0]) < 0 ? " checked" : "") + '> ' + e(s[1]) + ' <small>' + n + '</small></label>' : ""; }).join("");
    $("ftx").innerHTML = '<option value="">Any use</option>' + Object.keys(d.tx).map(function (k) { return '<option value="' + k + '">' + e(d.tx[k]) + '</option>'; }).join("");
    var sv = {}, mo = {};
    d.rows.forEach(function (r) { if (r[10]) r[10].split(", ").forEach(function (x) { sv[x] = 1; }); if (r[7]) mo[r[7]] = 1; });
    $("fsv").innerHTML = '<option value="">All services</option>' + Object.keys(sv).sort().map(function (x) { return '<option>' + e(x) + '</option>'; }).join("");
    $("fmo").innerHTML = '<option value="">All modes</option>' + Object.keys(mo).sort().map(function (x) { return '<option>' + e(x) + '</option>'; }).join("");
    $("fso").value = st.so; $("fsw").checked = st.sw;
    homesStrip();
    var cr = d.credits, pl = Object.keys(cr.plans || {}).map(function (k) { return k + ": " + cr.plans[k]; });
    $("fcredits").textContent = "Sources: " + [cr.wx, cr.rr, cr.rep].concat(pl).filter(Boolean).join(" · ") +
      ". Frequencies change; volunteer databases can be out of date. Control channels of trunked sites are in bold.";
    draw();
  }).catch(function () { $("fcount").textContent = "The frequency list could not be loaded."; });

  function homesStrip() {
    $("homes").innerHTML = Object.keys(D.home).map(function (c) { var h = D.home[c];
      var wx = D.rows.filter(function (r) { return r[0] === "wx" && r[1].indexOf(c) >= 0; });
      return '<div class="home"><h3>' + e(h.label) + '</h3><span class="same">SAME <b>' + e(h.same) + '</b></span>' +
        wx.map(function (r) { return '<span class="wx"><b>' + f(r[4]) + '</b><span>' + e(r[8]) + ' &middot; ' + e(r[9].replace(/ transmitter.*/, "")) + '</span></span>'; }).join("") + '</div>'; }).join("");
  }

  $("fc").addEventListener("change", function () { st.c = this.value; save(); draw(); });
  $("fq").addEventListener("input", function () { st.q = this.value.trim().toLowerCase(); draw(); });
  $("ftx").addEventListener("change", function () { st.tx = this.value; draw(); });
  $("fsv").addEventListener("change", function () { st.v = this.value; draw(); });
  $("fmo").addEventListener("change", function () { st.m = this.value; draw(); });
  $("fso").addEventListener("change", function () { st.so = this.value; save(); draw(); });
  $("fsw").addEventListener("change", function () { st.sw = this.checked; save(); draw(); });
  $("fsrc").addEventListener("change", function () {
    st.off = [].slice.call(this.querySelectorAll("input")).filter(function (i) { return !i.checked; }).map(function (i) { return i.value; }); save(); draw(); });
  $("ftab").addEventListener("click", function (ev) { var b = ev.target.closest("button"); if (!b) return; st.t = b.dataset.t; save(); draw(); });
  $("fprint").addEventListener("click", function () {
    $("fprinthead").textContent = "Alexandria radio list — " + (st.c ? st.c + " County" : "Washington") + (st.q ? ", search “" + st.q + "”" : "") +
      " — printed " + new Date().toLocaleDateString();
    if (st.t === "s") document.querySelectorAll("details.sys").forEach(function (dt) { dt.open = true; });
    window.print(); });
  $("fchirp").addEventListener("click", chirp);

  function words() { return st.q ? st.q.split(/\s+/) : []; }
  function hit(hay, w) { hay = hay.toLowerCase(); return w.every(function (x) { return hay.indexOf(x) >= 0; }); }
  function inCounty(cs) {
    if (!cs.length) return true;                      // a channel plan: usable anywhere
    if (cs[0] === "*") return st.sw;                  // statewide agency
    if (!st.c) return true;
    return cs.indexOf(st.c) >= 0;
  }
  function place(cs) { return !cs.length ? "Anywhere" : cs[0] === "*" ? "Statewide" : cs[0] === "?" ? "" : cs.length > 3 ? cs.length + " counties" : cs.join(", "); }
  function rows() {
    var w = words();
    var R = D.rows.filter(function (r) {
      if (st.off.indexOf(r[0]) >= 0 || !inCounty(r[1])) return false;
      if (st.tx && r[12] !== st.tx) return false;
      if (st.v && (", " + r[10] + ", ").indexOf(", " + st.v + ", ") < 0) return false;
      if (st.m && r[7] !== st.m) return false;
      return !w.length || hit([SRC[r[0]], r[2], r[3], r[8], r[9], r[10], place(r[1]), f(r[4]), f(r[5])].join(" "), w);
    });
    R.forEach(function (r) { delete r.dist; });
    if (st.so === "f") R.sort(function (a, b) { return a[4] - b[4]; });
    else if (D.home[st.so]) { var h = D.home[st.so];
      R = R.map(function (r) { return [r, r[13] != null ? miles(h.lat, h.lon, r[13], r[14]) : 1e9]; })
        .sort(function (a, b) { return a[1] - b[1] || a[0][4] - b[0][4]; }).map(function (x) { x[0].dist = x[1]; return x[0]; }); }
    return R;
  }
  function systems() {
    var w = words();
    if (st.off.indexOf("rr") >= 0) return [];
    return D.systems.map(function (s) {
      if (st.c && s.c.indexOf(st.c) < 0) return null;
      var own = !w.length || hit([s.n, s.t, s.city, s.id].join(" "), w);
      var tg = w.length && !own ? s.tg.filter(function (t) { return hit([t[0], t[1], t[2], t[4], t[6]].join(" "), w); }) : s.tg;
      var sites = w.length && !own ? s.sites.filter(function (x) { return hit([x[2], x[3]].concat(x[6].map(function (q) { return f(q[0]); })).join(" "), w); }) : s.sites;
      if (!own && !tg.length && !sites.length) return null;
      return { s: s, tg: tg, sites: sites };
    }).filter(Boolean);
  }
  var LAST = [];
  function draw() {
    if (!D) return;
    document.querySelectorAll("#ftab button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.t === st.t)); });
    var R = rows(), S = systems(); LAST = R;
    $("ftab").children[0].textContent = "Channels (" + R.length + ")"; $("ftab").children[1].textContent = "Trunked systems (" + S.length + ")";
    ["ftx", "fsv", "fmo", "fso", "fchirp"].forEach(function (id) { $(id).hidden = st.t !== "f"; });
    $("ff").hidden = st.t !== "f"; $("fs").hidden = st.t !== "s";
    var where = st.c ? st.c + " County" : "Washington", same = st.c && D.same[st.c] ? " · weather radio SAME code " : "";
    var info = e(where) + (same ? same.replace("code ", "code <b>") + e(D.same[st.c]) + "</b>" : "");
    if (st.t === "f") {
      var last = "", h = [], n = Math.min(R.length, 2500), grp = st.so === "g";
      for (var i = 0; i < n; i++) { var r = R[i];
        if (grp) { var g = SRC[r[0]] + (r[1][0] === "*" ? " · Statewide" : !st.c && r[0] === "rr" ? " · " + r[1][0] : "") +
            (r[2] && r[2] !== SRC[r[0]] && r[2] !== "NOAA Weather Radio" && r[2] !== "Ham repeaters" ? " · " + r[2] : "") + (r[3] ? " · " + r[3] : "");
          if (g !== last) { h.push('<tr class="grp"><td colspan="8">' + e(g) + '</td></tr>'); last = g; } }
        var tx = r[12] === "l" ? '<span class="tx l">listen only</span>' : r[5] ? f(r[5]) : '<span class="tx">same</span>';
        var pl = place(r[1]) + (r.dist != null && r.dist < 1e8 ? " <small>" + Math.round(r.dist) + " mi</small>" : "");
        h.push("<tr><td class=mono>" + f(r[4]) + "</td><td class=mono>" + tx + "</td><td class=mono>" + (r[6] ? e(r[6]) : "&mdash;") +
          "</td><td>" + e(r[7]) + "</td><td class=mono>" + e(r[8]) + "</td><td class=wr>" + e(r[9]) + enc(r[11]) + "</td><td>" + pl +
          "</td><td>" + e(r[10]) + (r[12] !== "l" ? ' <span class="tx">' + e(D.tx[r[12]]) + "</span>" : "") + "</td></tr>"); }
      $("ffbody").innerHTML = h.join("");
      $("fcount").innerHTML = R.length + " channels, " + info + (R.length > n ? " (first 2,500 shown; narrow the search)" : "");
    } else {
      $("fs").innerHTML = S.map(function (x, i) { var s = x.s; return '<details class="sys" data-i="' + i + '"><summary><b>' + e(s.n) + '</b><span>' +
        e([s.t, s.v, s.city].filter(Boolean).join(" · ")) + '</span><span class="mono">' + x.sites.length + " sites · " + x.tg.length + " talkgroups" +
        (s.multi ? " (Washington part)" : "") + '</span></summary><div class="sysbody"></div></details>'; }).join("") || '<p class="cinfo">No trunked systems match.</p>';
      $("fs").querySelectorAll("details.sys").forEach(function (dt) { dt.addEventListener("toggle", function () { if (!dt.open || dt.dataset.done) return; dt.dataset.done = 1; sysBody(dt, S[+dt.dataset.i]); }); });
      $("fcount").innerHTML = S.length + " trunked systems serving " + info;
    }
  }
  function sysBody(dt, x) {
    var c = st.c, sites = x.sites.slice().sort(function (a, b) { return (b[3] === c) - (a[3] === c); });
    dt.querySelector(".sysbody").innerHTML = (x.s.id ? '<p class="cinfo mono">' + e(x.s.id) + '</p>' : "") +
      (sites.length ? '<div class="tablewrap"><table class="fx"><thead><tr><th>RFSS-Site</th><th>Site</th><th>County</th><th>Code</th><th>Frequencies</th></tr></thead><tbody>' +
        sites.map(function (t) { return "<tr" + (c && t[3] === c ? ' class="here"' : "") + "><td class=mono>" + e((t[0] != null ? t[0] + "-" : "") + (t[1] != null ? t[1] : "")) +
          "</td><td>" + e(t[2]) + "</td><td>" + e(t[3]) + "</td><td class=mono>" + e(t[4]) + "</td><td class='mono wr'>" +
          t[6].map(function (q) { return q[1] ? "<b>" + f(q[0]) + "c</b>" : f(q[0]); }).join(" ") + "</td></tr>"; }).join("") + "</tbody></table></div>" : "") +
      (x.tg.length ? '<div class="tablewrap"><table class="fx"><thead><tr><th>Talkgroup</th><th>Alpha tag</th><th>Description</th><th>Mode</th><th>Service</th><th>Group</th></tr></thead><tbody>' +
        x.tg.map(function (t) { return "<tr><td class=mono>" + e(t[0]) + "</td><td class=mono>" + e(t[1]) + "</td><td class=wr>" + e(t[2]) + enc(t[5]) + "</td><td>" +
          e({ D: "Digital", T: "TDMA", A: "Analog", E: "Encrypted" }[t[3]] || t[3]) + "</td><td>" + e(t[4]) + "</td><td>" + e(t[6]) + "</td></tr>"; }).join("") + "</tbody></table></div>" : "");
  }

  // ---- CHIRP export: the channels on screen that an analog radio can use, as a CHIRP CSV
  function chirp() {
    var R = LAST.filter(function (r) { return ANALOG[r[7]] && !r[11]; }), skipped = LAST.length - R.length, MAX = 200;
    var head = "Location,Name,Frequency,Duplex,Offset,Tone,rToneFreq,cToneFreq,DtcsCode,DtcsPolarity,Mode,TStep,Skip,Comment,URCALL,RPT1CALL,RPT2CALL,DVCODE";
    var lines = [head];
    R.slice(0, MAX).forEach(function (r, i) {
      var out = r[4], inp = r[5], dup = "", off = 0, tone = "", rt = "88.5", ct = "88.5", dc = "023", dp = "NN";
      if (r[12] === "l") dup = "off";
      else if (inp && Math.abs(inp - out) > 0.00001) { var df = inp - out;
        if (Math.abs(df) < 70) { dup = df > 0 ? "+" : "-"; off = Math.abs(df); } else { dup = "split"; off = inp; } }
      var t = r[6] || "", m;
      if ((m = /^D?(\d{3})\s*([NI])?\b/.exec(t)) && /^D|DCS|[NI]$/.test(t)) { tone = "DTCS"; dc = m[1]; dp = m[2] === "I" ? "RR" : "NN"; }
      else if ((m = /(\d{2,3}\.\d)/.exec(t))) { if (r[0] === "rep" && !/TSQL/.test(t)) { tone = "Tone"; rt = m[1]; } else { tone = "TSQL"; rt = ct = m[1]; } }
      var k = Math.round(out * 1e5), step = k % 500 === 0 ? "5.00" : k % 625 === 0 ? "6.25" : "2.50";
      var name = String(r[8] || r[9]).replace(/[^A-Za-z0-9 \-\/.]/g, "").trim().slice(0, 16);
      var cmt = (SRC[r[0]] + " " + (r[9] || "")).replace(/"/g, "'").slice(0, 60);
      lines.push([i + 1, name, out.toFixed(6), dup, off.toFixed(6), tone, rt, ct, dc, dp, ANALOG[r[7]], step, "", '"' + cmt + '"', "", "", "", ""].join(","));
    });
    if (lines.length === 1) { alertBox("None of the channels on screen can be programmed into an analog radio."); return; }
    var blob = new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv" }), a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "alexandria-" + (st.c || "washington").toLowerCase().replace(/\W+/g, "-") + "-chirp.csv";
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    alertBox("Saved " + (lines.length - 1) + " channels for CHIRP" + (R.length > MAX ? " (the first " + MAX + "; most handhelds hold 128 to 200)" : "") +
      (skipped ? "; " + skipped + " digital or encrypted channels left out" : "") + ". Listen-only channels are saved with transmit turned off.");
  }
  function alertBox(msg) { $("fcount").textContent = msg; }
})();
