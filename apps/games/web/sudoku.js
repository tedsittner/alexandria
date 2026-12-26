/* Sudoku: tap a square, then a number. Pencil mode puts small notes instead. The Pi makes and grades the
   puzzles, keeps the answer, and does hints and checking (rules/sudoku.py). */
(function () {
  var el, ctx, g = null, L = null, sel = null, pencil = false, msg = "", timer = null, confirmGiveUp = false;
  var DIFF_TEXT = {
    easy: "Lots of numbers to start. Every square can be worked out one at a time.",
    medium: "Fewer numbers. Still solvable one square at a time, but you have to look harder.",
    hard: "Needs pencil marks: spotting where a number must go in a box, row or column.",
    expert: "Few clues and advanced techniques. Every puzzle still has exactly one answer."
  };

  function rc(i) { return [Math.floor(i / 9), i % 9]; }
  function boxOf(i) { return Math.floor(i / 27) * 3 + Math.floor((i % 9) / 3); }
  function nowPi() { return 1e12 - G.left(1e12); }   // the Pi's clock (G.left measures against it)
  function elapsed() {
    var end = g.ended_at || null;
    var s = Math.max(0, Math.floor((end || nowPi()) - g.started));
    return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2);
  }

  function pickHTML() {
    return '<div class="sdpick"><span class="h1">Pick a puzzle</span>' + g.diffs.map(function (d) {
      return '<button class="btn sdlevel" data-diff="' + d + '"><b>' + G.cap(d) + "</b><span>" + DIFF_TEXT[d] + "</span></button>";
    }).join("") + "</div>";
  }

  function gridHTML(cell) {
    var conf = {}, wrong = {}, s = sel !== null ? rc(sel) : null, sv = sel !== null ? g.vals[sel] : 0;
    g.conflicts.forEach(function (i) { conf[i] = 1; });
    g.wrong.forEach(function (i) { wrong[i] = 1; });
    var o = '<div class="sdgrid" style="--sc:' + cell + 'px">';
    for (var i = 0; i < 81; i++) {
      var p = rc(i), v = g.vals[i], cls = "sdc";
      if (p[1] % 3 === 2 && p[1] < 8) cls += " br";
      if (p[0] % 3 === 2 && p[0] < 8) cls += " bb";
      if (g.given[i]) cls += " giv";
      if (s && (p[0] === s[0] || p[1] === s[1] || boxOf(i) === boxOf(sel))) cls += " peer";
      if (sv && v === sv) cls += " same";
      if (i === sel) cls += " sel";
      if (conf[i]) cls += " conf";
      if (wrong[i]) cls += " wrong";
      if (i === g.hint_cell) cls += " hinted";
      var inner = "";
      if (v) inner = v;
      else if (g.notes[i]) {
        inner = '<span class="sdn">';
        for (var d = 1; d <= 9; d++) inner += "<i" + (sv && d === sv ? ' class="on"' : "") + ">" + (g.notes[i] >> (d - 1) & 1 ? d : "") + "</i>";
        inner += "</span>";
      }
      o += '<div class="' + cls + '" data-i="' + i + '">' + inner + "</div>";
    }
    return o + "</div>";
  }

  function padHTML(land, btn) {
    var o = '<div class="sdpad' + (land ? " land" : "") + '" style="--sb:' + btn + 'px">';
    for (var d = 1; d <= 9; d++) {
      var left = 9 - g.counts[d - 1];
      o += '<button class="sdnum' + (left <= 0 ? " done" : "") + '" data-d="' + d + '">' + d + "<small>" + (left > 0 ? left : "") + "</small></button>";
    }
    o += "</div>";
    var over = !!g.result;
    var tools = '<div class="sdtools' + (land ? " land" : "") + '">' +
      '<button class="btn' + (pencil ? " primary" : "") + '" data-t="pencil">Pencil ' + (pencil ? "on" : "off") + "</button>" +
      '<button class="btn" data-t="clear">Erase</button>' +
      '<button class="btn" data-t="undo"' + (g.can_undo ? "" : " disabled") + ">Undo</button>" +
      '<button class="btn" data-t="hint">Hint</button>' +
      '<button class="btn" data-t="check">Check</button>' +
      '<button class="btn" data-t="autonotes">Fill notes</button>' +
      '<button class="btn ' + (confirmGiveUp ? "danger" : "quiet") + '" data-t="give_up">' + (confirmGiveUp ? "Really give up?" : "Give up") + "</button></div>";
    return over ? "" : o + tools;
  }

  function barHTML() {
    return '<div class="sdbar"><span class="sdlvl">' + G.cap(g.diff) + '</span><span class="sdtime" id="sdtime">' + elapsed() + "</span>" +
      (g.hints ? '<span class="meta">' + g.hints + " hint" + (g.hints === 1 ? "" : "s") + "</span>" : "") +
      '<span class="sdmsg">' + G.esc(msg) + "</span></div>";
  }

  function draw() {
    if (!g) return;
    if (g.phase === "pick") { el.className = "sd"; el.innerHTML = pickHTML(); return; }
    var land = L.landscape, cell, btn;
    if (land) {
      cell = Math.floor(Math.min((L.height - 40) / 9, (L.width - 300) / 9));
      btn = Math.max(44, Math.min(76, Math.floor((L.height - 190) / 3)));
    } else {
      cell = Math.floor(Math.min((L.width - 8) / 9, (L.height - 250) / 9));
      btn = Math.max(40, Math.min(72, Math.floor((L.width - 16) / 9) - 4));
    }
    cell = Math.max(28, Math.min(72, cell));
    el.className = "sd" + (land ? " land" : "");
    el.innerHTML = '<div class="sdleft">' + barHTML() + gridHTML(cell) + "</div>" + '<div class="sdright">' + padHTML(land, btn) + "</div>";
  }

  function tick() {
    var t = document.getElementById("sdtime");
    if (t && g && g.phase === "play") t.textContent = elapsed();
  }

  function send(a) {
    return ctx.send(a, true).catch(function (e) { msg = e.message; draw(); });
  }

  function enter(d) {
    if (sel === null) { msg = "Tap a square first."; draw(); return; }
    if (g.given[sel]) { msg = "That number is part of the puzzle."; draw(); return; }
    msg = "";
    if (pencil && !g.vals[sel]) send({ type: "note", i: sel, d: d });
    else send({ type: "set", i: sel, d: d });
  }

  function tool(t) {
    if (t !== "give_up") confirmGiveUp = false;
    msg = "";
    if (t === "pencil") { pencil = !pencil; draw(); return; }
    if (t === "clear") { if (sel === null) { msg = "Tap a square first."; draw(); return; } send({ type: "clear", i: sel }); return; }
    if (t === "hint") { send({ type: "hint", i: sel }).then(function () { if (g.hint_cell !== null) sel = g.hint_cell; draw(); }); return; }
    if (t === "check") {
      send({ type: "check" }).then(function () {
        msg = g.wrong.length ? g.wrong.length + " number" + (g.wrong.length === 1 ? " is" : "s are") + " wrong (shown in red)." : "Everything so far is right.";
        draw();
      });
      return;
    }
    if (t === "give_up") {
      if (!confirmGiveUp) { confirmGiveUp = true; draw(); return; }
      confirmGiveUp = false; send({ type: "give_up" }); return;
    }
    send({ type: t });
  }

  window.GAME_UI.sudoku = {
    draws: false,
    resign: false,
    fullWidth: true,
    chip: function () { return '<span class="gchip" style="background:#5a7fbf"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="sd"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (!g) return;
        var lv = ev.target.closest("[data-diff]");
        if (lv) { send({ type: "start", diff: lv.getAttribute("data-diff") }); el.innerHTML = '<p class="note">Making your puzzle&hellip;</p>'; return; }
        if (g.result) return;
        var c2 = ev.target.closest(".sdc[data-i]");
        if (c2) { var i = +c2.getAttribute("data-i"); sel = sel === i ? null : i; msg = ""; confirmGiveUp = false; draw(); return; }
        var n = ev.target.closest("[data-d]");
        if (n) { enter(+n.getAttribute("data-d")); return; }
        var t = ev.target.closest("[data-t]");
        if (t && !t.disabled) tool(t.getAttribute("data-t"));
      });
      document.addEventListener("keydown", function (ev) {
        if (!g || g.phase !== "play" || g.result || document.getElementById("rulesheet")) return;
        var k = ev.key;
        if (k >= "1" && k <= "9") { enter(+k); ev.preventDefault(); return; }
        if (k === "Backspace" || k === "Delete" || k === "0") { tool("clear"); ev.preventDefault(); return; }
        if (k === "p" || k === "P") { tool("pencil"); return; }
        var mv = { ArrowUp: -9, ArrowDown: 9, ArrowLeft: -1, ArrowRight: 1 }[k];
        if (mv) {
          ev.preventDefault();
          if (sel === null) sel = 40;
          else { var r = Math.floor(sel / 9), cc = sel % 9; if (mv === -9) r = (r + 8) % 9; if (mv === 9) r = (r + 1) % 9; if (mv === -1) cc = (cc + 8) % 9; if (mv === 1) cc = (cc + 1) % 9; sel = r * 9 + cc; }
          draw();
        }
      });
      timer = setInterval(tick, 1000);
    },
    update: function (view, seat, px, layout) {
      g = view; L = layout;
      if (g.result) { sel = null; msg = ""; }
      draw();
    },
    status: function (v, seat, rm) {
      g = v;
      if (rm.status === "over") return { text: v.result && v.result.winner === 0 ? "Solved!" : "Game over" };
      if (v.phase === "pick") return { text: "Pick a puzzle", you: true, sub: "Easy, medium, hard or expert." };
      return { text: "Fill the grid", you: true, sub: pencil ? "Pencil is on: numbers go in as small notes." : "Tap a square, then a number." };
    },
    info: function () { return '<span class="counts">Each row, column and 3&times;3 box needs 1 to 9 exactly once. Red numbers clash with another in the same row, column or box. The small number on each key is how many are left to place.</span>'; }
  };
})();
