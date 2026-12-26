/* Shared helpers for the game pages. Plain ES2017, no libraries. */
var G = (function () {
  function store(k, v) {
    try {
      if (v === undefined) return window.localStorage.getItem(k);
      if (v === null) window.localStorage.removeItem(k); else window.localStorage.setItem(k, v);
    } catch (e) { return null; }
  }
  function tokens() {
    try { return JSON.parse(store("alx.games.tokens") || "{}") || {}; } catch (e) { return {}; }
  }
  function setToken(code, token) {
    var t = tokens();
    if (token) t[code] = token; else delete t[code];
    store("alx.games.tokens", JSON.stringify(t));
  }
  function name() { return store("alx.games.name") || ""; }
  function api(path, body) {
    var opts = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return fetch("/api/games/" + path, opts).then(function (r) {
      return r.json().catch(function () { return { error: "The Pi sent an unreadable answer (" + r.status + ")." }; })
        .then(function (d) { if (!r.ok || d.error) throw new Error(d.error || ("Error " + r.status)); return d; });
    }, function () { throw new Error("Can't reach the Pi. Is this tablet on the library WiFi?"); });
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function cap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }
  var SUIT = { S: "\u2660\uFE0E", H: "\u2665\uFE0E", D: "\u2666\uFE0E", C: "\u2663\uFE0E" };
  /* playing cards ("QS", "TD"): sized by the --w variable on a container; classes big | mid | sm | mini */
  function card(c, cls, attrs) {
    var r = c.charAt(0) === "T" ? "10" : c.charAt(0), s = c.charAt(1), red = s === "H" || s === "D";
    return '<span class="kc' + (red ? " red" : "") + (cls ? " " + cls : "") + '" data-card="' + c + '"' + (attrs || "") +
      '><span class="ix">' + r + "<br>" + SUIT[s] + '</span><span class="pip">' + SUIT[s] + "</span></span>";
  }
  function back(cls) { return '<span class="kc back' + (cls ? " " + cls : "") + '"></span>'; }
  function cardLabel(c) { return (c.charAt(0) === "T" ? "10" : c.charAt(0)) + SUIT[c.charAt(1)]; }
  /* seconds left on a Pi deadline, using the Pi's clock (tablets offline may have the wrong time) */
  var skew = 0;
  function clock(piNow) { if (piNow) skew = piNow * 1000 - Date.now(); }
  function left(deadline) { return Math.max(0, deadline - (Date.now() + skew) / 1000); }
  var PIPS = { 1: [5], 2: [1, 9], 3: [1, 5, 9], 4: [1, 3, 7, 9], 5: [1, 3, 5, 7, 9], 6: [1, 3, 4, 6, 7, 9] };
  /* a die face (1-6, or 0 for blank); sized by --d on a container */
  function die(v, i, cls) {
    var face = "";
    for (var k = 1; k <= 9; k++) face += '<span class="pip' + (v && PIPS[v].indexOf(k) >= 0 ? " on" : "") + '"></span>';
    return '<span class="die' + (v ? "" : " blank") + (cls || "") + '" data-die="' + i + '">' + face + "</span>";
  }
  /* the Rules sheet: plain-language rules from the Pi (rules/howto.py), over the page */
  function showRules(game) {
    var old = document.getElementById("rulesheet");
    if (old) old.remove();
    var box = document.createElement("div");
    box.id = "rulesheet";
    box.className = "rulesheet";
    box.innerHTML = '<div class="rs-panel"><div class="rs-head"><span class="h1">Rules</span><button class="btn" data-close="1">Close</button></div><div class="rs-body"><p class="note">Loading&hellip;</p></div></div>';
    document.body.appendChild(box);
    function close() { box.remove(); document.removeEventListener("keydown", onKey); }
    function onKey(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", onKey);
    box.addEventListener("click", function (e) { if (e.target === box || e.target.closest("[data-close]")) close(); });
    api("rules/" + game).then(function (d) {
      box.querySelector(".h1").textContent = d.title + ": how to play";
      box.querySelector(".rs-body").innerHTML = d.sections.map(function (s) {
        return "<h3>" + esc(s[0]) + "</h3><ul>" + s[1].map(function (l) { return "<li>" + esc(l) + "</li>"; }).join("") + "</ul>";
      }).join("") || '<p class="note">No rules written for this game yet.</p>';
    }).catch(function (e) { box.querySelector(".rs-body").innerHTML = '<p class="err">' + esc(e.message) + "</p>"; });
  }
  function showDefine(word) {
    var old = document.getElementById("rulesheet");
    if (old) old.remove();
    var box = document.createElement("div");
    box.id = "rulesheet";
    box.className = "rulesheet";
    box.innerHTML = '<div class="rs-panel"><div class="rs-head"><span class="h1"></span><button class="btn" data-close="1">Close</button></div><div class="rs-body"><p class="note">Looking it up in the library&rsquo;s dictionary&hellip;</p></div></div>';
    box.querySelector(".h1").textContent = String(word).toUpperCase();
    document.body.appendChild(box);
    function close() { box.remove(); document.removeEventListener("keydown", onKey); }
    function onKey(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", onKey);
    box.addEventListener("click", function (e) { if (e.target === box || e.target.closest("[data-close]")) close(); });
    api("define?w=" + encodeURIComponent(word)).then(function (d) {
      var h = "", pos = null;
      (d.defs || []).forEach(function (x) {
        if (x[0] !== pos) { if (pos !== null) h += "</ol>"; pos = x[0]; h += "<h3>" + esc(pos || "Meaning") + "</h3><ol>"; }
        h += "<li>" + esc(x[1]) + "</li>";
      });
      if (pos !== null) h += "</ol>";
      if (!h) h = '<p class="note">' + esc(d.error || "No definition found.") + "</p>";
      if (d.link) h += '<p><a class="btn" href="' + esc(d.link) + '" target="_blank">Open the full Wiktionary entry</a></p>';
      box.querySelector(".rs-body").innerHTML = h;
    }).catch(function (e) { box.querySelector(".rs-body").innerHTML = '<p class="err">' + esc(e.message) + "</p>"; });
  }
  // any element with data-define="WORD" opens the definition sheet
  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-define]");
    if (t) { e.preventDefault(); showDefine(t.getAttribute("data-define")); }
  });
  function defWord(w) { return '<span class="defw" data-define="' + esc(w) + '">' + esc(w) + "</span>"; }
  return { showRules: showRules, showDefine: showDefine, defWord: defWord, die: die, store: store, tokens: tokens, setToken: setToken, name: name, api: api, esc: esc, cap: cap,
           card: card, back: back, cardLabel: cardLabel, SUIT: SUIT, clock: clock, left: left };
})();
