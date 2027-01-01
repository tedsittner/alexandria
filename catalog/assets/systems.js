// Systems: live readings for the Pi and the Jetson (Home's Systems section and the System page), and the
// PIN-protected controls on the System page. Data from alx-sys.service at /api/sys/ (sys-setup.sh on the Pi).
(function () {
  "use strict";
  var API = "/api/sys/";
  var home = document.getElementById("syscards"), detail = document.getElementById("sysdetail");
  if (!home && !detail) return;
  var last = null, timer = null, hist = null, histT = 0, waiting = null;

  function $(s, el) { return (el || document).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function n0(v) { return v == null ? "—" : Math.round(v); }
  function u0(v, unit) { return v == null ? "—" : Math.round(v) + unit; }
  function gb(b) { return b == null ? "—" : b >= 1e12 ? (b / 1e12).toFixed(2) + " TB" : (b / 1e9).toFixed(b >= 1e10 ? 0 : 1) + " GB"; }
  function up(s) {
    if (s == null) return "";
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return d ? d + (d === 1 ? " day " : " days ") + h + " h" : h ? h + " h " + m + " min" : m + " min";
  }
  function maxTemp(t) { var m = null; for (var k in (t || {})) if (m == null || t[k] > m) m = t[k]; return m; }
  function lvl(v, warn, bad) { return v == null ? "" : v >= bad ? "bad" : v >= warn ? "warn" : ""; }
  function get(path) {
    return fetch(API + path, { cache: "no-store" }).then(function (r) { if (!r.ok) throw r.status; return r.json(); });
  }

  // ---------------------------------------------------------------- the two cards (Home and the System page top)
  function gauge(el, val, text, pct, cls) {
    if (!el) return;
    $("b", el).textContent = text;
    var u = $("u", el);
    if (u) u.style.width = (pct == null ? 0 : Math.max(2, Math.min(100, pct))) + "%";
    el.className = "gauge" + (cls ? " " + cls : "") + (val == null ? " none" : "");
  }
  function card(c, d, which) {
    var dot = $(".dot", c), note = $("[data-f=note]", c), upEl = $("[data-f=up]", c);
    if (!d || !d.ok) {
      $$(".gauge", c).forEach(function (g) { gauge(g, null, "—", 0); });
      dot.className = "dot off";
      upEl.textContent = "";
      note.textContent = which === "jetson" ? "Not answering. Ask Alex uses the Pi's own model (slower)." : "No live readings.";
      return;
    }
    var g = function (k) { return $("[data-f=" + k + "]", c); };
    if (which === "pi") {
      var lib = d.disk_library || {};
      gauge(g("cpu"), d.cpu, u0(d.cpu, "%"), d.cpu, lvl(d.cpu, 85, 97));
      gauge(g("mem"), d.mem_pct, u0(d.mem_pct, "%"), d.mem_pct, lvl(d.mem_pct, 85, 93));
      gauge(g("temp"), d.temp, u0(d.temp, " °C"), d.temp, lvl(d.temp, 72, 80));
      gauge(g("disk"), lib.pct, u0(lib.pct, "%"), lib.pct, lvl(lib.pct, 75, 90));
      var bits = [];
      if (d.wifi) bits.push(d.wifi.clients + (d.wifi.clients === 1 ? " device" : " devices") + " on the WiFi");
      if (d.pmic && d.pmic.supply_v) bits.push("supply " + d.pmic.supply_v.toFixed(2) + " V");
      note.textContent = bits.join(" · ");
    } else {
      var gp = d.gpu || {}, t = maxTemp(d.temps), ll = d.llama || {};
      gauge(g("gpu"), gp.pct, gp.pct == null ? "—" : n0(gp.pct) + "%", gp.pct, "");
      gauge(g("mem"), d.mem_pct, u0(d.mem_pct, "%"), d.mem_pct, lvl(d.mem_pct, 90, 96));
      gauge(g("temp"), t, u0(t, " °C"), t, lvl(t, 80, 90));
      gauge(g("watts"), d.watts, d.watts == null ? "—" : d.watts.toFixed(1) + " W", d.watts == null ? null : d.watts / 25 * 100, "");
      var model = (ll.model || "").replace(/\.gguf$/, "");
      note.textContent = "Ask Alex's model: " + ({ ready: "ready", loading: "loading" }[ll.health] || "not answering") +
        (model ? " (" + model + ")" : "");
    }
    upEl.textContent = "up " + up(d.uptime);
    var w = (last && last.warnings || []).filter(function (x) { return x.level !== "info" && x.who === which; });
    dot.className = "dot " + (w.some(function (x) { return x.level === "bad"; }) ? "bad" : w.length ? "warn" : "ok");
  }
  function warnings(box, list) {
    if (!box) return;
    var ws = (list || []).filter(function (w) { return w.level !== "info" || box.dataset.all; });
    box.hidden = !ws.length;
    box.innerHTML = ws.map(function (w) { return '<p class="w-' + w.level + '">' + esc(w.text) + "</p>"; }).join("");
  }

  // ---------------------------------------------------------------- System page detail
  function kv(rows) {
    return rows.filter(function (r) { return r && r[1] != null && r[1] !== ""; }).map(function (r) {
      return '<div class="kv"><span>' + esc(r[0]) + '</span><b class="' + (r[2] || "") + '">' + esc(r[1]) + "</b></div>";
    }).join("");
  }
  function unitChips(units) {
    return (units || []).map(function (u) {
      var s = u.state === "active" ? "ok" : u.state === "failed" ? "bad" : "";
      return '<span class="uchip ' + s + '"><i></i>' + esc(u.unit.replace(/\.service$/, "")) + (u.state === "active" ? "" : " · " + esc(u.state)) + "</span>";
    }).join("");
  }
  function piRows(d) {
    var th = d.throttled || {}, pm = d.pmic || {}, lib = d.disk_library || {}, root = d.disk_root || {};
    var pon = th.power_on || [], rest = (th.flags || []).filter(function (f) { return pon.indexOf(f) < 0; });
    var limits = rest.join(", ") + (pon.length ? (rest.length ? "; " : "") + "at power-on only: " +
      pon.map(function (f) { return f.replace(/ since start$/, "").toLowerCase(); }).join(", ") : "");
    var eth = d.eth0, gl = d.gpulink;
    return [
      ["CPU", n0(d.cpu) + "% · cores " + (d.cores || []).map(n0).join(" / ") + " · load " + (d.load || []).join(" ")],
      ["Memory", d.mem_total ? gb(d.mem_total - d.mem_avail) + " of " + gb(d.mem_total) + " (" + n0(d.mem_pct) + "%)" : null],
      ["Swap (zram)", d.swap_total ? gb(d.swap_used) + " of " + gb(d.swap_total) : null],
      ["Temperature", d.temp == null ? null : d.temp.toFixed(1) + " °C", lvl(d.temp, 72, 80)],
      ["Fan", d.fan_rpm == null ? null : n0(d.fan_rpm) + " rpm"],
      ["Speed and power limits", th.raw == null ? null : limits ? limits.charAt(0).toUpperCase() + limits.slice(1) : "None since start",
        rest.length ? "warn" : pon.length ? "" : "ok"],
      ["Supply", pm.supply_v == null ? null : pm.supply_v.toFixed(2) + " V", pm.supply_v != null && pm.supply_v < 4.85 ? "warn" : ""],
      ["Board chips draw", pm.chip_w == null ? null : "about " + pm.chip_w.toFixed(1) + " W (USB devices and the drive not included)"],
      ["Clock battery", pm.rtc_batt_v == null ? null : pm.rtc_batt_v.toFixed(2) + " V"],
      ["Drive temperature", d.nvme_temp == null ? null : d.nvme_temp.toFixed(0) + " °C", lvl(d.nvme_temp, 65, 75)],
      ["Library partition", lib.total ? gb(lib.free) + " free of " + gb(lib.total) + " (" + n0(lib.pct) + "% used)" : null, lvl(lib.pct, 75, 90)],
      ["System partition", root.total ? gb(root.free) + " free of " + gb(root.total) : null],
      ["Library WiFi", d.wifi ? d.wifi.clients + (d.wifi.clients === 1 ? " device" : " devices") + " joined" : null],
      ["House network (Ethernet)", eth ? (eth.up ? "connected" + (eth.ips.length ? ", " + eth.ips.join(", ") : "") : "unplugged") : null],
      ["Cable to the Jetson", gl ? (gl.up ? "connected" + (gl.speed > 0 ? ", " + gl.speed + " Mb/s" : "") : "no link") : null, gl && !gl.up ? "warn" : ""],
      ["Running for", up(d.uptime)],
      ["System", [d.model, d.os].filter(Boolean).join(" · ")]
    ];
  }
  function jetRows(d) {
    var gp = d.gpu || {}, ll = d.llama || {}, dk = d.disk || {}, f = d.fan;
    var temps = Object.keys(d.temps || {}).sort().map(function (k) { return k.toUpperCase() + " " + n0(d.temps[k]); }).join(" · ");
    var rails = Object.keys(d.power || {}).filter(function (k) { return k !== "VDD_IN"; }).map(function (k) {
      return { VDD_CPU_GPU_CV: "CPU and GPU", VDD_SOC: "rest of the chip" }[k] + " " + d.power[k].toFixed(1) + " W";
    }).join(", ");
    return [
      ["Ask Alex's model", ({ ready: "Ready", loading: "Loading" }[ll.health] || "Not answering") + (ll.model ? " · " + ll.model.replace(/\.gguf$/, "") : ""),
        ll.health === "ready" ? "ok" : ll.health === "loading" ? "" : "warn"],
      ["GPU", gp.pct == null ? "no reading" : n0(gp.pct) + "%" + (gp.mhz ? " at " + gp.mhz + " MHz" : "")],
      ["CPU", n0(d.cpu) + "% · load " + (d.load || []).join(" ")],
      ["Memory (shared with the GPU)", d.mem_total ? gb(d.mem_total - d.mem_avail) + " of " + gb(d.mem_total) + " (" + n0(d.mem_pct) + "%)" : null],
      ["Temperatures (°C)", temps || null, lvl(maxTemp(d.temps), 80, 90)],
      ["Fan", f ? (f.pct != null ? f.pct + "%" : "") + (f.rpm ? " · " + n0(f.rpm) + " rpm" : "") : null],
      ["Power in", d.watts == null ? null : d.watts.toFixed(1) + " W" + (rails ? " (" + rails + ")" : "")],
      ["Power mode", d.power_mode],
      ["Drive", dk.total ? gb(dk.free) + " free of " + gb(dk.total) : null],
      ["Running for", up(d.uptime)],
      ["System", [d.l4t, d.kernel].filter(Boolean).join(" · ")]
    ];
  }
  function detailFill(d) {
    ["pi", "jetson"].forEach(function (w) {
      var box = $("[data-sys=" + w + "]", detail), x = d[w] || {};
      if (!box) return;
      $("[data-f=kv]", box).innerHTML = x.ok ? kv(w === "pi" ? piRows(x) : jetRows(x)) :
        '<p class="note">' + (w === "jetson" ? "The Jetson isn't answering" + (x.last_ok ? " (last heard " + new Date(x.last_ok * 1000).toLocaleString() + ")" : "") +
          ". Ask Alex is using the Pi's own model. If the Jetson is on and still doesn't answer, check its cable to the Pi's USB adapter, then unplug its power for 10 seconds."
          : "No readings.") + "</p>";
      $("[data-f=units]", box).innerHTML = x.ok ? unitChips(x.units) : "";
      $$("button[data-act]", box).forEach(function (b) { b.disabled = !x.ok && w === "jetson"; });
    });
    var sel = $("#sysunit");
    if (sel && !sel.options.length && d.restartable) {
      sel.innerHTML = Object.keys(d.restartable).map(function (k) { return '<option value="' + k + '">' + esc(d.restartable[k]) + "</option>"; }).join("");
    }
    var hn = $("#syshttps");
    if (hn) hn.hidden = d.https;
    clock(d);
    var pn = $("#sysnopin");
    if (pn) pn.hidden = d.pin_set;
  }

  // The library's date against this device's. Shown when they differ, or when the Pi has lost the date (then it
  // needs no PIN and works on plain http, because the https certificate may be out of date).
  function when(ms) { return new Date(ms).toLocaleString([], { weekday: "short", month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" }); }
  function clock(d) {
    var box = $("#sysclock"), c = d.clock;
    if (!box || !c) return;
    var off = Math.abs(d.time * 1000 - Date.now()) > 120000, free = c.state === "lost" || c.state === "open";
    box.hidden = !(off || c.state === "lost");
    if (box.hidden) return;
    $("p", box).textContent = (c.state === "lost" ? "The library lost track of the date while it was off. " : "The library's clock and this device don't agree. ") +
      "The library says " + when(d.time * 1000) + ". This device says " + when(Date.now()) + ". " +
      (c.state === "net" ? "The library's is set from the internet, so check the date on this device." :
        "If this device is right, set the library's clock from it." + (free || d.https ? "" : " That needs the secure address below."));
    var b = $("button", box);
    b.hidden = c.state === "net" || !(free || d.https);
    b.dataset.free = free ? "1" : "";
  }

  // ---------------------------------------------------------------- 24-hour graphs (one measure each, one axis)
  var GRAPHS = { pi: [["pc", "CPU", "%", 100], ["pt", "Temperature", "°C", null], ["pm", "Memory", "%", 100]],
                 jetson: [["jg", "GPU", "%", 100], ["jt", "Temperature", "°C", null], ["jw", "Power in", "W", null]] };
  function spark(h, key, label, unit, fixedMax) {
    var W = 300, H = 74, P = 4, ts = h.t, vs = h[key], pts = [], lo = Infinity, hi = -Infinity;
    for (var i = 0; i < vs.length; i++) if (vs[i] != null) { lo = Math.min(lo, vs[i]); hi = Math.max(hi, vs[i]); }
    if (!isFinite(lo)) return '<figure class="spark"><figcaption><span>' + esc(label) + '</span><b>—</b></figcaption><p class="note">No readings in the last 24 hours.</p></figure>';
    var ymax = fixedMax || Math.max(hi * 1.15, lo + 1), ymin = fixedMax ? 0 : Math.max(0, Math.floor(lo * 0.85));
    var t0 = ts[0], t1 = ts[ts.length - 1] || t0 + 1, seg = [];
    for (i = 0; i < vs.length; i++) {
      if (vs[i] == null || (i && ts[i] - ts[i - 1] > 600)) { if (seg.length) pts.push(seg); seg = []; if (vs[i] == null) continue; }
      seg.push([(P + (W - 2 * P) * (ts[i] - t0) / Math.max(1, t1 - t0)).toFixed(1), (H - P - (H - 2 * P) * (vs[i] - ymin) / (ymax - ymin)).toFixed(1)]);
    }
    if (seg.length) pts.push(seg);
    var lines = pts.map(function (s) { return '<polyline points="' + s.map(function (p) { return p.join(","); }).join(" ") + '"/>'; }).join("");
    var now = vs.filter(function (v) { return v != null; }).slice(-1)[0];
    return '<figure class="spark" data-k="' + key + '" data-u="' + esc(unit) + '" data-lo="' + ymin + '" data-hi="' + ymax + '">' +
      '<figcaption><span>' + esc(label) + '</span><b>' + n0(now) + " " + esc(unit) + '</b></figcaption>' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="none" role="img" aria-label="' + esc(label) + ', last 24 hours, from ' + n0(lo) + " to " + n0(hi) + " " + esc(unit) + '">' +
      '<line class="base" x1="0" x2="' + W + '" y1="' + (H - P) + '" y2="' + (H - P) + '"/>' + lines +
      '<g class="hover" visibility="hidden"><line class="cross" y1="0" y2="' + H + '" x1="0" x2="0"/><circle class="pt" r="4" cx="0" cy="0"/></g></svg>' +
      '<div class="axis"><span>24 h ago</span><span>low ' + n0(lo) + " · high " + n0(hi) + '</span><span>now</span></div><output class="tip" hidden></output></figure>';
  }
  function bindSpark(fig, h) {
    var svg = $("svg", fig); if (!svg) return;
    var key = fig.dataset.k, unit = fig.dataset.u, lo = +fig.dataset.lo, hi = +fig.dataset.hi, tip = $(".tip", fig);
    function at(ev) {
      var r = svg.getBoundingClientRect(), x = ((ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left) / r.width;
      var t = h.t[0] + x * (h.t[h.t.length - 1] - h.t[0]), best = 0;
      for (var i = 1; i < h.t.length; i++) if (Math.abs(h.t[i] - t) < Math.abs(h.t[best] - t)) best = i;
      var v = h[key][best]; if (v == null) return;
      var cx = 4 + 292 * (h.t[best] - h.t[0]) / Math.max(1, h.t[h.t.length - 1] - h.t[0]), cy = 70 - 66 * (v - lo) / (hi - lo);
      $(".cross", svg).setAttribute("x1", cx); $(".cross", svg).setAttribute("x2", cx);
      $(".pt", svg).setAttribute("cx", cx); $(".pt", svg).setAttribute("cy", cy);
      $(".hover", svg).setAttribute("visibility", "visible");
      tip.hidden = false;
      tip.textContent = new Date(h.t[best] * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) + ": " + (Math.round(v * 10) / 10) + " " + unit;
    }
    function off() { tip.hidden = true; $(".hover", svg).setAttribute("visibility", "hidden"); }
    svg.addEventListener("pointermove", at); svg.addEventListener("pointerdown", at); svg.addEventListener("pointerleave", off);
  }
  function graphs() {
    if (!detail || Date.now() - histT < 60000) return;
    histT = Date.now();
    get("history?hours=24").then(function (h) {
      hist = h;
      ["pi", "jetson"].forEach(function (w) {
        var el = $("[data-sys=" + w + "] [data-f=spark]", detail); if (!el) return;
        el.innerHTML = h.t.length > 1 ? GRAPHS[w].map(function (g) { return spark(h, g[0], g[1], g[2], g[3]); }).join("") :
          '<p class="note">Graphs fill in as readings build up (one a minute).</p>';
        $$(".spark", el).forEach(function (f) { bindSpark(f, h); });
      });
    }).catch(function () {});
    get("events").then(function (e) {
      var box = $("#sysev"); if (!box) return;
      box.innerHTML = e.events.length ? e.events.slice(0, 15).map(function (x) {
        return '<div class="kv"><span>' + esc(new Date(x.t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })) +
          '</span><b class="' + (x.kind === "pin" || x.kind === "fail" || x.kind === "down" ? "warn" : "") + '">' + esc(x.text) + "</b></div>";
      }).join("") : '<p class="note">Nothing yet.</p>';
    }).catch(function () {});
  }

  // ---------------------------------------------------------------- polling
  function fallback() {                      // the monitor isn't installed or is down: the Pi's minute file still works
    fetch((home ? "status/" : "") + "live.json", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (l) {
      var c = home && $("[data-card=pi]", home);
      if (c) {
        gauge($("[data-f=temp]", c), l.temp_c, u0(l.temp_c, " °C"), l.temp_c, lvl(l.temp_c, 72, 80));
        $("[data-f=up]", c).textContent = l.uptime ? "up " + l.uptime : "";
        $("[data-f=note]", c).textContent = "Temperature only: the system monitor isn't answering.";
      }
    }).catch(function () {});
  }
  function tick() {
    get("now").then(function (d) {
      last = d;
      if (home) {
        $$("[data-card]", home).forEach(function (c) { card(c, d[c.dataset.card], c.dataset.card); });
        warnings($("#syswarn"), d.warnings);
      }
      if (detail) {
        $$("#sysdetail [data-card]").forEach(function (c) { card(c, d[c.dataset.card], c.dataset.card); });
        warnings($("#syswarn"), d.warnings);
        detailFill(d);
        graphs();
      }
      if (waiting) watch(d);
    }).catch(function () {
      if (detail) ctlOff();                  // no monitor, no controls: don't offer buttons that can't work
      if (home && !last) {
        $$("[data-card]", home).forEach(function (c) { card(c, null, c.dataset.card); });
        fallback();
      }
      if (waiting) watch(null);
    });
  }
  function ctlOff() { $$("button[data-act]", detail).forEach(function (b) { b.disabled = true; }); }
  if (detail) ctlOff();                      // until the first reading arrives (detailFill turns them on)
  function start() {
    if (timer) return;
    tick();
    timer = setInterval(tick, detail ? 3000 : 5000);
  }
  function stop() { clearInterval(timer); timer = null; }
  document.addEventListener("visibilitychange", function () { document.hidden ? stop() : start(); });
  start();

  // ---------------------------------------------------------------- controls (System page only)
  if (!detail) return;
  var sheet = $("#pinsheet"), form = $("#pinform"), pin = $("#pin"), msg = $("#pinmsg"), cur = null;
  var TEXT = {
    "pi:reboot": ["Restart the Pi?", "Every page, the WiFi and Ask Alex go away for about a minute, then come back by themselves. Games in progress are kept.", "Restart"],
    "pi:poweroff": ["Shut down the Pi?", "The library stops and stays off. To start it again, press its power button once (PI POWER on the case), or turn its power off and back on. Do this before unplugging it to store it.", "Shut down"],
    "pi:restart": ["Restart one part?", "", "Restart"],
    "pi:clock": ["Set the library's clock?", "It takes the date and time of this device, so check that they're right first.", "Set the clock"],
    "jetson:reboot": ["Restart the Jetson?", "Ask Alex switches to the Pi's own model (slower) for about two minutes while the Jetson starts again and loads its model.", "Restart"],
    "jetson:poweroff": ["Shut down the Jetson?", "It stays off until someone unplugs its power and plugs it back in; it can't be started from here. Ask Alex keeps working on the Pi's slower model.", "Shut down"],
    "jetson:restart-llama": ["Restart Ask Alex's model?", "For when answers stop coming from the Jetson. Takes under a minute; the Pi answers in the meantime.", "Restart"]
  };
  function open(act) {
    cur = act;
    var t = TEXT[act], u = $("#sysunit");
    $("#pintitle").textContent = act === "pi:restart" ? "Restart " + u.options[u.selectedIndex].text + "?" : t[0];
    $("#pintext").textContent = act === "pi:restart" ? "It stops for a few seconds and starts again. Anyone using it may need to reload the page." : t[1];
    $("#pingo").textContent = t[2];
    $("#pingo").className = "btn" + (/poweroff/.test(act) ? " danger" : "");
    msg.textContent = ""; pin.value = ""; sheet.hidden = false;
    setTimeout(function () { pin.focus(); }, 50);
  }
  function close() { sheet.hidden = true; cur = null; }
  $$("button[data-act]", detail).forEach(function (b) { b.addEventListener("click", function () { open(b.dataset.act); }); });
  var cb = $("#sysclock button");
  if (cb) cb.addEventListener("click", function () {
    if (!cb.dataset.free) { open("pi:clock"); return; }
    cb.disabled = true;
    fetch(API + "act", { method: "POST", headers: { "Content-Type": "application/json" },
                         body: JSON.stringify({ target: "pi", action: "clock", time: Math.round(Date.now() / 1000) }) })
      .then(function (r) { return r.json().then(function (j) { cb.disabled = false; status(r.ok ? j.message : j.error || "That didn't work.", !r.ok); if (r.ok) tick(); }); })
      .catch(function () { cb.disabled = false; status("The Pi didn't answer. Try again.", true); });
  });
  $("#pincancel").addEventListener("click", close);
  sheet.addEventListener("click", function (e) { if (e.target === sheet) close(); });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!cur) return;
    var p = cur.split(":"), body = { target: p[0], action: p[1], pin: pin.value };
    if (p[1] === "restart") body.unit = $("#sysunit").value;
    if (p[1] === "clock") body.time = Math.round(Date.now() / 1000);
    $("#pingo").disabled = true; msg.textContent = "Checking…";
    fetch(API + "act", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return [r.ok, j]; }); })
      .then(function (a) {
        $("#pingo").disabled = false;
        if (!a[0]) { msg.textContent = a[1].error || "That didn't work."; pin.value = ""; pin.focus(); return; }
        close();
        if (p[1] === "reboot") waiting = { target: p[0], boot: a[1].boot_id, t: Date.now(), gone: false };
        status(a[1].message + (p[1] === "reboot" ? (p[0] === "pi" ? " This page will come back by itself." : " Watching for it to come back…") : ""));
      }).catch(function () { $("#pingo").disabled = false; msg.textContent = "The Pi didn't answer. Try again."; });
  });
  function status(t, bad) { var s = $("#sysstatus"); s.textContent = t; s.hidden = !t; s.className = "sysstatus" + (bad ? " bad" : ""); }
  function watch(d) {
    var x = d && d[waiting.target], secs = Math.round((Date.now() - waiting.t) / 1000);
    var name = waiting.target === "pi" ? "The Pi" : "The Jetson";
    if (!x || !x.ok) { waiting.gone = true; status(name + " is restarting… (" + secs + " s)"); }
    else if (x.boot_id && x.boot_id !== waiting.boot) { status(name + " is back after " + secs + " s."); waiting = null; histT = 0; }
    else if (secs > 300) { status(name + " hasn't restarted after 5 minutes. If it's stuck, unplug its power for 10 seconds."); waiting = null; }
  }
})();
