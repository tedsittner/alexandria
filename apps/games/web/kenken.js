/* Math squares: tap a square, then a number. Notes mode puts small numbers in instead.
   The Pi makes each puzzle (one answer only), keeps the answer and does hints and checking (rules/kenken.py). */
(function () {
  var el, ctx, g = null, L = null, sel = null, pencil = false, msg = "", confirmGiveUp = false;
  var TXT = { easy: "4 by 4. A gentle start.", medium: "5 by 5.", hard: "6 by 6, with bigger cages.", expert: "7 by 7. Takes a while." };
  var OPS = { "+": "+", "x": "×", "-": "−", "/": "÷", "": "" };
  function nowPi() { return 1e12 - G.left(1e12); }
  function elapsed() { var s = Math.max(0, Math.floor((g.ended_at || nowPi()) - g.started)); return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }

  function draw() {
    if (!g) return;
    if (g.phase === "pick") {
      el.innerHTML = '<div class="sdpick"><span class="h1">Pick a size</span>' + g.diffs.map(function (d) {
        return '<button class="btn sdlevel" data-diff="' + d + '"><b>' + G.cap(d) + "</b><span>" + TXT[d] + "</span></button>";
      }).join("") + "</div>";
      return;
    }
    var n = g.n, cageOf = {}, label = {}, bad = {}, wrong = {}, conf = {};
    g.cages.forEach(function (c, k) { c.cells.forEach(function (i) { cageOf[i] = k; }); label[c.cells[0]] = c.target + OPS[c.op]; });
    g.badcages.forEach(function (k) { bad[k] = 1; });
    g.wrong.forEach(function (i) { wrong[i] = 1; });
    g.conflicts.forEach(function (i) { conf[i] = 1; });
    var land = L.landscape;
    var cell = land ? Math.floor(Math.min((L.height - 40) / n, (L.width - 320) / n)) : Math.floor(Math.min((L.width - 8) / n, (L.height - 260) / n));
    cell = Math.max(34, Math.min(96, cell));
    var o = '<div class="sdleft"><div class="sdbar"><span class="sdlvl">' + n + "&times;" + n + '</span><span class="sdtime" id="kktime">' + elapsed() +
      "</span>" + (g.hints ? '<span class="meta">' + g.hints + " hint" + (g.hints === 1 ? "" : "s") + "</span>" : "") + '<span class="sdmsg">' + G.esc(msg) + "</span></div>";
    o += '<div class="kkgrid" style="--kc:' + cell + "px;grid-template-columns:repeat(" + n + "," + cell + 'px)">';
    for (var i = 0; i < n * n; i++) {
      var r = Math.floor(i / n), c = i % n, k = cageOf[i], cls = "kkc";
      if (c === n - 1 || cageOf[i + 1] !== k) cls += " kr";
      if (r === n - 1 || cageOf[i + n] !== k) cls += " kb";
      if (c === 0 || cageOf[i - 1] !== k) cls += " kl";
      if (r === 0 || cageOf[i - n] !== k) cls += " kt";
      if (i === sel) cls += " sel";
      if (bad[k]) cls += " badcage";
      if (conf[i]) cls += " conf";
      if (wrong[i]) cls += " wrong";
      if (i === g.hint_cell) cls += " hinted";
      var inner = label[i] !== undefined ? '<span class="kkl">' + label[i] + "</span>" : "";
      if (g.vals[i]) inner += '<span class="kkv">' + g.vals[i] + "</span>";
      else if (g.notes[i]) {
        var ns = []; for (var d = 1; d <= n; d++) if (g.notes[i] >> (d - 1) & 1) ns.push(d);
        inner += '<span class="kkn">' + ns.join(" ") + "</span>";
      }
      o += '<div class="' + cls + '" data-i="' + i + '">' + inner + "</div>";
    }
    o += "</div></div>";
    if (!g.result) {
      var btn = land ? 60 : Math.max(44, Math.min(70, Math.floor((L.width - 20) / Math.max(n, 5)) - 6));
      o += '<div class="sdright"><div class="sdpad' + (land ? " land" : "") + '" style="--sb:' + btn + 'px;grid-template-columns:repeat(' + (land ? Math.min(n, 4) : n) + ',var(--sb))">';
      for (var d2 = 1; d2 <= n; d2++) o += '<button class="sdnum" data-d="' + d2 + '">' + d2 + "</button>";
      o += '</div><div class="sdtools' + (land ? " land" : "") + '">' +
        '<button class="btn' + (pencil ? " primary" : "") + '" data-t="pencil">Notes ' + (pencil ? "on" : "off") + "</button>" +
        '<button class="btn" data-t="clear">Erase</button><button class="btn" data-t="undo"' + (g.can_undo ? "" : " disabled") + ">Undo</button>" +
        '<button class="btn" data-t="hint">Hint</button><button class="btn" data-t="check">Check</button>' +
        '<button class="btn ' + (confirmGiveUp ? "danger" : "quiet") + '" data-t="give_up">' + (confirmGiveUp ? "Really give up?" : "Give up") + "</button></div></div>";
    }
    el.className = "sd" + (land ? " land" : "");
    el.innerHTML = o;
  }
  function send(a) { return ctx.send(a, true).catch(function (e) { msg = e.message; draw(); }); }
  function enter(d) {
    if (sel === null) { msg = "Tap a square first."; draw(); return; }
    msg = "";
    if (pencil && !g.vals[sel]) send({ type: "note", i: sel, d: d }); else send({ type: "set", i: sel, d: d });
  }
  function tool(t) {
    if (t !== "give_up") confirmGiveUp = false;
    msg = "";
    if (t === "pencil") { pencil = !pencil; draw(); return; }
    if (t === "clear") { if (sel === null) { msg = "Tap a square first."; draw(); return; } send({ type: "clear", i: sel }); return; }
    if (t === "hint") { send({ type: "hint", i: sel }).then(function () { if (g.hint_cell !== null) sel = g.hint_cell; draw(); }); return; }
    if (t === "check") { send({ type: "check" }).then(function () { msg = g.wrong.length ? g.wrong.length + " wrong (in red)." : "Everything so far is right."; draw(); }); return; }
    if (t === "give_up") { if (!confirmGiveUp) { confirmGiveUp = true; draw(); return; } confirmGiveUp = false; send({ type: "give_up" }); return; }
    send({ type: t });
  }
  window.GAME_UI.kenken = {
    draws: false, resign: false, fullWidth: true,
    chip: function () { return '<span class="gchip" style="background:#90b56f"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="sd"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (!g) return;
        var lv = ev.target.closest("[data-diff]");
        if (lv) { send({ type: "start", diff: lv.getAttribute("data-diff") }); el.innerHTML = '<p class="note">Making your puzzle&hellip;</p>'; return; }
        if (g.result) return;
        var c2 = ev.target.closest(".kkc[data-i]");
        if (c2) { var i = +c2.getAttribute("data-i"); sel = sel === i ? null : i; msg = ""; confirmGiveUp = false; draw(); return; }
        var nb = ev.target.closest("[data-d]");
        if (nb) { enter(+nb.getAttribute("data-d")); return; }
        var t = ev.target.closest("[data-t]");
        if (t && !t.disabled) tool(t.getAttribute("data-t"));
      });
      document.addEventListener("keydown", function (ev) {
        if (!g || g.phase !== "play" || g.result || document.getElementById("rulesheet")) return;
        if (ev.key >= "1" && ev.key <= String(g.n)) { enter(+ev.key); ev.preventDefault(); }
        else if (ev.key === "Backspace" || ev.key === "Delete") { tool("clear"); ev.preventDefault(); }
      });
      setInterval(function () { var t = document.getElementById("kktime"); if (t && g && g.phase === "play") t.textContent = elapsed(); }, 1000);
    },
    update: function (view, seat, px, layout) { g = view; L = layout; if (g.result) { sel = null; msg = ""; } draw(); },
    status: function (v, seat, rm) {
      g = v;
      if (rm.status === "over") return { text: v.result && v.result.winner === 0 ? "Solved!" : "Game over" };
      if (v.phase === "pick") return { text: "Pick a size", you: true, sub: "4 by 4 up to 7 by 7." };
      return { text: "Fill the grid", you: true, sub: pencil ? "Notes on: numbers go in small." : "Tap a square, then a number." };
    },
    info: function (v) { return v && v.n ? '<span class="counts">Each row and column needs 1 to ' + v.n + ' once. Each cage\'s numbers make its target with its sign: + add, &times; multiply, &minus; difference, &divide; one divided by the other. A cage outlined in red is full but wrong.</span>' : ""; }
  };
})();
