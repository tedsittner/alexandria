/* Picture logic (nonograms): tap or drag along a row or column to fill squares, or switch to X to mark squares
   you know are empty. The Pi makes each puzzle (always solvable by logic) and checks it (rules/nonogram.py). */
(function () {
  var el, ctx, g = null, L = null, mode = 1, msg = "", drag = null, confirmGiveUp = false;
  var TXT = { easy: "5 by 5. Learn how it works.", medium: "10 by 10.", hard: "15 by 15. Takes a while." };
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
    var n = g.n, maxR = Math.max.apply(null, g.rows.map(function (r) { return r.length; })), maxC = Math.max.apply(null, g.cols.map(function (c) { return c.length; }));
    var availW = L.width - 8, availH = L.landscape ? L.height - 60 : L.height - 200;
    var cell = Math.floor(Math.min(availW / (n + maxR * 0.62), availH / (n + maxC * 0.62)));
    cell = Math.max(18, Math.min(56, cell));
    var wrong = {}; g.wrong.forEach(function (i) { wrong[i] = 1; });
    var o = '<div class="sdbar"><span class="sdlvl">' + n + "&times;" + n + '</span><span class="sdtime" id="ngtime">' + elapsed() + "</span>" +
      (g.hints ? '<span class="meta">' + g.hints + " hint" + (g.hints === 1 ? "" : "s") + "</span>" : "") + '<span class="sdmsg">' + G.esc(msg) + "</span></div>";
    o += '<div class="ngwrap" style="--nc:' + cell + 'px"><table class="ng"><tr><td class="corner"></td>';
    for (var c = 0; c < n; c++) o += '<td class="cc' + (g.done_c[c] ? " done" : "") + (c % 5 === 4 && c < n - 1 ? " b5" : "") + '">' + g.cols[c].join("<br>") + "</td>";
    o += "</tr>";
    for (var r = 0; r < n; r++) {
      o += '<tr><td class="rc' + (g.done_r[r] ? " done" : "") + '">' + g.rows[r].join(" ") + "</td>";
      for (var c2 = 0; c2 < n; c2++) {
        var i = r * n + c2, v = g.cells[i];
        o += '<td class="ngc' + (v === 1 ? " f" : v === 2 ? " x" : "") + (wrong[i] ? " wrong" : "") + (c2 % 5 === 4 && c2 < n - 1 ? " b5" : "") + (r % 5 === 4 && r < n - 1 ? " bb5" : "") + '" data-i="' + i + '"></td>';
      }
      o += "</tr>";
    }
    o += "</table></div>";
    if (!g.result) o += '<div class="sdtools ngtools"><button class="btn' + (mode === 1 ? " primary" : "") + '" data-t="fill">Fill</button><button class="btn' + (mode === 2 ? " primary" : "") + '" data-t="cross">X (empty)</button>' +
      '<button class="btn" data-t="undo"' + (g.can_undo ? "" : " disabled") + '>Undo</button><button class="btn" data-t="hint">Hint</button><button class="btn" data-t="check">Check</button>' +
      '<button class="btn ' + (confirmGiveUp ? "danger" : "quiet") + '" data-t="give_up">' + (confirmGiveUp ? "Really give up?" : "Give up") + "</button></div>";
    el.innerHTML = o;
  }
  function send(a) { return ctx.send(a, true).catch(function (e) { msg = e.message; draw(); }); }
  function cellAt(x, y) { var t = document.elementFromPoint(x, y); return t && t.closest ? t.closest(".ngc[data-i]") : null; }
  function paintLocal(list, v) { list.forEach(function (i) { var td = el.querySelector('.ngc[data-i="' + i + '"]'); if (td) td.className = td.className.replace(/ f| x/g, "") + (v === 1 ? " f" : v === 2 ? " x" : ""); }); }
  window.GAME_UI.nonogram = {
    draws: false, resign: false, fullWidth: true,
    chip: function () { return '<span class="gchip" style="background:#6db3d9"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="ngz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (!g) return;
        var lv = ev.target.closest("[data-diff]");
        if (lv) { send({ type: "start", diff: lv.getAttribute("data-diff") }); el.innerHTML = '<p class="note">Making your puzzle&hellip;</p>'; return; }
        var t = ev.target.closest("[data-t]");
        if (!t || t.disabled || g.result) return;
        var k = t.getAttribute("data-t");
        if (k !== "give_up") confirmGiveUp = false;
        msg = "";
        if (k === "fill") { mode = 1; draw(); return; }
        if (k === "cross") { mode = 2; draw(); return; }
        if (k === "check") { send({ type: "check" }).then(function () { msg = g.wrong.length ? g.wrong.length + " square" + (g.wrong.length === 1 ? " is" : "s are") + " wrong (in red)." : "No mistakes so far."; draw(); }); return; }
        if (k === "give_up") { if (!confirmGiveUp) { confirmGiveUp = true; draw(); return; } confirmGiveUp = false; send({ type: "give_up" }); return; }
        send({ type: k });
      });
      el.addEventListener("pointerdown", function (ev) {
        var td = ev.target.closest && ev.target.closest(".ngc[data-i]");
        if (!td || !g || g.result) return;
        ev.preventDefault();
        var i = +td.getAttribute("data-i"), cur = g.cells[i];
        drag = { start: i, v: cur === mode ? 0 : mode, list: [i], axis: null };
        paintLocal(drag.list, drag.v);
      });
      el.addEventListener("pointermove", function (ev) {
        if (!drag) return;
        var td = cellAt(ev.clientX, ev.clientY);
        if (!td) return;
        var i = +td.getAttribute("data-i"), n = g.n, r0 = Math.floor(drag.start / n), c0 = drag.start % n, r = Math.floor(i / n), c = i % n;
        if (i === drag.start) return;
        if (!drag.axis) drag.axis = r === r0 ? "r" : c === c0 ? "c" : null;
        if (!drag.axis) return;
        var list = [];
        if (drag.axis === "r") { for (var k = Math.min(c, c0); k <= Math.max(c, c0); k++) list.push(r0 * n + k); }
        else { for (var k2 = Math.min(r, r0); k2 <= Math.max(r, r0); k2++) list.push(k2 * n + c0); }
        drag.list.forEach(function (j) { var td2 = el.querySelector('.ngc[data-i="' + j + '"]'); if (td2) { var v0 = g.cells[j]; td2.className = td2.className.replace(/ f| x/g, "") + (v0 === 1 ? " f" : v0 === 2 ? " x" : ""); } });
        drag.list = list;
        paintLocal(list, drag.v);
      });
      function end() { if (!drag) return; var d = drag; drag = null; msg = ""; send({ type: "paint", cells: d.list, v: d.v }); }
      el.addEventListener("pointerup", end);
      el.addEventListener("pointercancel", end);
      el.addEventListener("pointerleave", end);
      setInterval(function () { var t = document.getElementById("ngtime"); if (t && g && g.phase === "play") t.textContent = elapsed(); }, 1000);
    },
    update: function (view, seat, px, layout) { g = view; L = layout; draw(); },
    status: function (v, seat, rm) {
      g = v;
      if (rm.status === "over") return { text: v.result && v.result.winner === 0 ? "Picture complete!" : "Game over" };
      if (v.phase === "pick") return { text: "Pick a size", you: true, sub: "5, 10 or 15 squares across." };
      return { text: "Find the picture", you: true, sub: mode === 1 ? "Fill: tap or drag along a line." : "X: mark squares that must be empty." };
    },
    info: function () { return '<span class="counts">The numbers beside each row and above each column are the runs of filled squares in that line, in order, with at least one empty square between runs. A line whose numbers are done turns faint.</span>'; }
  };
})();
