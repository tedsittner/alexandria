/* Crossword: tap a square (tap again to switch across/down) or a clue, then type with the letter keys.
   The Pi builds each puzzle with clues from the library's Wiktionary and checks it (rules/crossword.py). */
(function () {
  var el, ctx, g = null, L = null, sel = null, dir = "a", msg = "", confirmGiveUp = false, pending = {};
  var TXT = { easy: "9 by 9, everyday words.", medium: "11 by 11.", hard: "13 by 13, less common words." };
  function nowPi() { return 1e12 - G.left(1e12); }
  function elapsed() { var s = Math.max(0, Math.floor((g.ended_at || nowPi()) - g.started)); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function entryAt(i, d) { return g.entries.filter(function (e) { return e.d === d && e.cells.indexOf(i) >= 0; })[0] || null; }
  function cur() { return sel === null ? null : entryAt(sel, dir) || entryAt(sel, dir === "a" ? "d" : "a"); }
  function fill(i) { return pending[i] !== undefined ? pending[i] : g.fill[i]; }
  function draw() {
    if (!g) return;
    if (g.phase === "pick") {
      el.innerHTML = '<div class="sdpick"><span class="h1">Pick a crossword</span>' + g.diffs.map(function (d) {
        return '<button class="btn sdlevel" data-diff="' + d + '"><b>' + G.cap(d) + "</b><span>" + TXT[d] + "</span></button>";
      }).join("") + '<p class="note">The first one can take up to a minute while the Pi looks up the clues.</p></div>';
      return;
    }
    var n = g.n, e = cur(), on = {}, wrong = {};
    if (e) { dir = e.d; e.cells.forEach(function (i) { on[i] = 1; }); }
    g.wrong.forEach(function (i) { wrong[i] = 1; });
    var land = L.landscape;
    var cell = land ? Math.floor(Math.min((L.height - 70) / n, (L.width * 0.55) / n)) : Math.floor(Math.min((L.width - 8) / n, (L.height * 0.5) / n));
    cell = Math.max(24, Math.min(54, cell));
    var o = '<div class="xwz' + (land ? " land" : "") + '"><div class="xwl"><div class="sdbar"><span class="sdlvl">' + G.cap(g.diff) + '</span><span class="sdtime" id="xwtime">' + elapsed() +
      '</span><span class="sdmsg">' + G.esc(msg) + "</span></div>";
    o += '<div class="xwgrid" style="--xc:' + cell + "px;grid-template-columns:repeat(" + n + "," + cell + 'px)">';
    for (var i = 0; i < n * n; i++) {
      if (!g.open[i]) { o += '<div class="xwb"></div>'; continue; }
      o += '<div class="xwc' + (on[i] ? " on" : "") + (i === sel ? " sel" : "") + (wrong[i] ? " wrong" : "") + '" data-i="' + i + '">' +
        (g.nums[i] ? '<span class="xwn">' + g.nums[i] + "</span>" : "") + '<span class="xwv">' + G.esc(fill(i)) + "</span></div>";
    }
    o += "</div>";
    if (e) o += '<div class="xwcur"><b>' + e.n + (e.d === "a" ? " Across" : " Down") + "</b> " + G.esc(e.clue) + ' <span class="meta">(' + e.len + ")</span></div>";
    if (!g.result) {
      var rows = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];
      o += '<div class="xwkb">' + rows.map(function (r, k) {
        return '<div class="xwkr">' + r.split("").map(function (ch) { return '<button class="xwk" data-k="' + ch + '">' + ch + "</button>"; }).join("") +
          (k === 2 ? '<button class="xwk wide" data-k="DEL">&larr;</button>' : "") + "</div>";
      }).join("") + "</div>" +
        '<div class="sdtools ngtools"><button class="btn small" data-t="check">Check</button><button class="btn small" data-t="reveal_letter">Reveal letter</button>' +
        '<button class="btn small" data-t="reveal_word">Reveal word</button><button class="btn small ' + (confirmGiveUp ? "danger" : "quiet") + '" data-t="give_up">' + (confirmGiveUp ? "Really give up?" : "Give up") + "</button></div>";
    }
    o += '</div><div class="xwclues">' + ["a", "d"].map(function (d) {
      return "<h3>" + (d === "a" ? "Across" : "Down") + "</h3><ol>" + g.entries.filter(function (x) { return x.d === d; }).map(function (x) {
        var done = x.cells.every(function (c) { return fill(c); });
        return '<li class="' + (e && e.n === x.n && e.d === x.d ? "on" : "") + (done ? " done" : "") + '" data-n="' + x.n + '" data-d="' + d + '"><b>' + x.n + "</b> " + G.esc(x.clue) +
          (x.word ? ' <span class="ans">' + x.word.toUpperCase() + "</span>" : "") + "</li>";
      }).join("") + "</ol>";
    }).join("") + "</div></div>";
    el.innerHTML = o;
  }
  function send(a) { return ctx.send(a, true).catch(function (e) { msg = e.message; draw(); }); }
  function advance(back) {
    var e = cur(); if (!e) return;
    var k = e.cells.indexOf(sel) + (back ? -1 : 1);
    if (k >= 0 && k < e.cells.length) sel = e.cells[k];
  }
  function type(ch) {
    if (sel === null || g.result) return;
    msg = "";
    if (ch === "DEL") {
      if (!fill(sel)) advance(true);
      pending[sel] = ""; var i0 = sel; send({ type: "clear", i: i0 }).then(function () { delete pending[i0]; });
    } else {
      var i = sel; pending[i] = ch; send({ type: "letter", i: i, ch: ch }).then(function () { delete pending[i]; draw(); });
      advance(false);
    }
    draw();
  }
  window.GAME_UI.crossword = {
    draws: false, resign: false, fullWidth: true,
    chip: function () { return '<span class="gchip" style="background:#d9a646"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="xwroot"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (!g) return;
        var lv = ev.target.closest("[data-diff]");
        if (lv) { el.innerHTML = '<p class="note">Making your crossword and looking up the clues&hellip;</p>'; send({ type: "start", diff: lv.getAttribute("data-diff") }); return; }
        var k = ev.target.closest("[data-k]"); if (k) { type(k.getAttribute("data-k")); return; }
        var c2 = ev.target.closest(".xwc[data-i]");
        if (c2) { var i = +c2.getAttribute("data-i"); if (i === sel) dir = dir === "a" ? "d" : "a"; sel = i; if (!entryAt(sel, dir)) dir = dir === "a" ? "d" : "a"; confirmGiveUp = false; draw(); return; }
        var li = ev.target.closest("li[data-n]");
        if (li) { var e = g.entries.filter(function (x) { return x.n === +li.getAttribute("data-n") && x.d === li.getAttribute("data-d"); })[0]; if (e) { dir = e.d; sel = e.cells.filter(function (q) { return !fill(q); })[0]; if (sel === undefined) sel = e.cells[0]; draw(); } return; }
        var t = ev.target.closest("[data-t]");
        if (!t || g.result) return;
        var tt = t.getAttribute("data-t");
        if (tt !== "give_up") confirmGiveUp = false;
        msg = "";
        if (tt === "check") { send({ type: "check" }).then(function () { msg = g.wrong.length ? g.wrong.length + " wrong letter" + (g.wrong.length === 1 ? "" : "s") + " (in red)." : "No wrong letters."; draw(); }); return; }
        if (tt === "reveal_letter") { if (sel === null) { msg = "Tap a square first."; draw(); return; } send({ type: "reveal_letter", i: sel }); return; }
        if (tt === "reveal_word") { var ce = cur(); if (!ce) { msg = "Tap a square first."; draw(); return; } send({ type: "reveal_word", n: ce.n, d: ce.d }); return; }
        if (tt === "give_up") { if (!confirmGiveUp) { confirmGiveUp = true; draw(); return; } confirmGiveUp = false; send({ type: "give_up" }); }
      });
      document.addEventListener("keydown", function (ev) {
        if (!g || g.phase !== "play" || g.result || document.getElementById("rulesheet")) return;
        if (/^[a-zA-Z]$/.test(ev.key)) { type(ev.key.toUpperCase()); ev.preventDefault(); }
        else if (ev.key === "Backspace") { type("DEL"); ev.preventDefault(); }
      });
      setInterval(function () { var t = document.getElementById("xwtime"); if (t && g && g.phase === "play") t.textContent = elapsed(); }, 1000);
    },
    update: function (view, seat, px, layout) { g = view; L = layout; if (g.phase === "play" && sel === null && g.entries.length) sel = g.entries[0].cells[0]; draw(); },
    status: function (v, seat, rm) {
      g = v;
      if (rm.status === "over") return { text: v.result && v.result.winner === 0 ? "Solved!" : "Game over" };
      if (v.phase === "pick") return { text: "Pick a crossword", you: true, sub: "Easy, medium or hard." };
      return { text: "Fill the crossword", you: true, sub: "Tap a square or a clue, then type." };
    },
    info: function () { return '<span class="counts">Clues come from the library\'s Wiktionary; ___ stands for the answer itself. Tap a square twice to switch between across and down.</span>'; }
  };
})();
