/* Backgammon board. Tap a highlighted checker, then a highlighted point (or the tray to bear off). Each step is
   checked on the Pi, which also enforces using both dice (rules/backgammon.py). Undo puts the turn back. */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, key = "", busy = false;
  var BAR = 24, OFF = -1;

  function me() { return you === null ? 0 : you; }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "The computer" : x.name) : "Player " + (s + 1); }
  function myTurn() { return you !== null && g.turn === you && !g.result; }
  // screen slot (0-11 bottom row right-to-left, 12-23 top row left-to-right) -> board index, from my side
  function idxAt(slot) { return me() === 0 ? slot : 23 - slot; }
  function sources() { var s = {}; g.steps.forEach(function (st) { s[st[0]] = 1; }); return s; }
  function dests() { var d = {}; if (sel !== null) g.steps.forEach(function (st) { if (st[0] === sel) d[st[1]] = 1; }); return d; }
  function pointNo(i) { return me() === 0 ? i + 1 : 24 - i; }

  function stack(n, color, max) {
    var o = "", k = Math.min(n, max);
    for (var j = 0; j < k; j++) o += '<span class="bgc ' + color + '"></span>';
    if (n > max) o += '<span class="bgmore">' + n + "</span>";
    return o;
  }

  function pointHTML(slot, top) {
    var i = idxAt(slot), n = g.pts[i], src = sources(), dst = dests();
    var color = n > 0 ? "w" : "b", cnt = Math.abs(n);
    var cls = "bgp " + (top ? "bgt" : "bgb") + " " + (slot % 2 ? "alt" : "") + (src[i] && myTurn() ? " src" : "") + (sel === i ? " sel" : "") + (dst[i] ? " dst" : "");
    return '<div class="' + cls + '" data-i="' + i + '"><span class="tri"></span><span class="stk">' + stack(cnt, color, 5) + '</span><span class="pn">' + pointNo(i) + "</span></div>";
  }

  function boardHTML() {
    var o = '<div class="bgboard">';
    // top row: slots 12..23 left to right, bar between 17 and 18
    o += '<div class="bgrow bgt">';
    for (var s = 12; s < 24; s++) { o += pointHTML(s, true); if (s === 17) o += barHTML(1 - me(), true); }
    o += "</div>";
    o += '<div class="bgrow bgb">';
    for (var s2 = 11; s2 >= 0; s2--) { o += pointHTML(s2, false); if (s2 === 6) o += barHTML(me(), false); }
    o += "</div>";
    var dst = dests();
    o += '<div class="bgtray' + (dst[OFF] ? " dst" : "") + '" data-i="-1"><span class="cap">OFF</span><span class="o bgt">' + stack(g.off[1 - me()], me() === 0 ? "b" : "w", 15) +
      '</span><span class="o bgb">' + stack(g.off[me()], me() === 0 ? "w" : "b", 15) + "</span></div>";
    return o + "</div>";
  }
  function barHTML(seat, top) {
    var n = g.bar[seat], src = sources();
    var cls = "bgbar " + (top ? "bgt" : "bgb") + (seat === you && src[BAR] && myTurn() ? " src" : "") + (sel === BAR && seat === you ? " sel" : "");
    return '<div class="' + cls + '"' + (seat === you ? ' data-i="24"' : "") + '><span class="stk">' + stack(n, seat === 0 ? "w" : "b", 4) + "</span></div>";
  }

  function controls() {
    var dice = (g.dice || []).map(function (d, k) { return G.die(d, -1, ""); }).join("");
    var left = g.left.length ? '<span class="sub">Left to move: ' + g.left.join(", ") + "</span>" : "";
    var b = "";
    if (myTurn()) {
      if (g.phase === "roll") b = '<button class="btn primary" data-bgact="roll">Roll</button>';
      else {
        if (g.can_end) b += '<button class="btn primary" data-bgact="end">' + (g.done.length ? "End turn" : "No moves: end turn") + "</button>";
        if (g.can_undo) b += '<button class="btn" data-bgact="undo">Undo</button>';
      }
    }
    return '<div class="bgctl"><div class="bgdice">' + (g.phase === "move" || g.phase === "roll" && g.dice ? dice : "") + "</div>" + left +
      '<span class="sub">Pips: you ' + g.pips[me()] + " &middot; " + G.esc(nameOf(1 - me())) + " " + g.pips[1 - me()] + "</span>" +
      '<div class="handbar">' + b + "</div></div>";
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 760 : 640));
    var h = L.landscape ? Math.min(L.height - 70, w * 0.68) : w * 0.72;
    el.style.width = w + "px";
    el.style.setProperty("--bgh", Math.round(h) + "px");
    el.style.setProperty("--bgck", Math.max(14, Math.floor(Math.min(w / 16, (h - 12) / 12.5))) + "px");
    el.style.setProperty("--d", "38px");
    el.innerHTML = boardHTML() + controls();
  }

  function send(a) { busy = true; ctx.send(a).then(function () { busy = false; }, function () { busy = false; sel = null; draw(); }); }

  window.GAME_UI.backgammon = {
    draws: false,
    chip: function (i) { return '<span class="gchip bgchip ' + (i === 0 ? "w" : "b") + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + g.off[i] + " OFF</span><span class=\"badge\">" + g.pips[i] + " PIPS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="bgz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !myTurn()) return;
        var b = ev.target.closest("[data-bgact]");
        if (b) { sel = null; send({ type: b.getAttribute("data-bgact") }); return; }
        var p = ev.target.closest("[data-i]");
        if (!p) return;
        var i = +p.getAttribute("data-i"), d = dests();
        if (sel !== null && d[i]) { var f = sel; sel = null; send({ type: "step", from: f, to: i }); return; }
        var src = sources();
        sel = src[i] && sel !== i ? i : null;
        // only one place to go? go there straight away
        if (sel !== null) {
          var only = g.steps.filter(function (s) { return s[0] === sel; });
          var uniq = {}; only.forEach(function (s) { uniq[s[1]] = 1; });
          if (Object.keys(uniq).length === 1) { var to = only[0][1], fr = sel; sel = null; send({ type: "step", from: fr, to: to }); return; }
        }
        draw();
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = JSON.stringify(view.pts) + view.bar + view.turn + view.left;
      if (k !== key) sel = null;
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.phase === "roll" ? "Roll the dice." : (v.steps.length ? "Tap a glowing checker, then where it goes." : "Done: end your turn.") };
      return { text: nameOf(v.turn) + "'s turn", sub: (v.turn === 0 ? "White" : "Black") + (v.phase === "roll" ? " to roll" : " moving") };
    },
    info: function () { return '<span class="counts">You move toward your home at the bottom right, then bear off into the tray.</span>'; }
  };
})();
