/* Hidden Armies board. Only your own ranks are sent to this tablet; enemy pieces show once they've fought
   (rules/hiddenarmies.py). Setup: tap two of your pieces to swap them. */
(function () {
  var SHORT = { 10: "10", 9: "9", 8: "8", 7: "7", 6: "6", 5: "5", 4: "4", 3: "3", 2: "2", 1: "S", 11: "B", 0: "F" };
  var LAKES = { 42: 1, 43: 1, 52: 1, 53: 1, 46: 1, 47: 1, 56: 1, 57: 1 };
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, key = "", busy = false;

  function me() { return you === null ? 0 : you; }
  function cellSq(i) { return me() === 1 ? 99 - i : i; }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "The computer" : x.name) : (s ? "Blue" : "Red"); }
  function rname(r) { return g.names[r] + (r >= 1 && r <= 10 ? " (" + SHORT[r] + ")" : ""); }
  function inZone(i) { return me() === 0 ? i >= 60 : i < 40; }

  function piece(p) {
    var cls = "sp " + (p.o === 0 ? "red" : "blue") + (p.o !== me() && p.r === null ? " hidden" : "") + (p.o === me() && p.rv ? " known" : "");
    var face = p.r === null ? "" : '<b>' + (p.r === 0 ? "&#9873;" : p.r === 11 ? "&#128163;&#xFE0E;" : SHORT[p.r]) + "</b><i>" + (g.names[p.r] || "") + "</i>";
    if (p.r === 11) face = "<b>B</b><i>Bomb</i>";
    return '<span class="' + cls + '">' + face + "</span>";
  }

  function boardHTML(cell) {
    var moves = g.moves || [], targets = {}, movable = {}, last = g.last || {};
    moves.forEach(function (m) { movable[m[0]] = 1; if (m[0] === sel) targets[m[1]] = 1; });
    var o = '<div class="sboard10" style="--sc:' + cell + 'px">';
    for (var k = 0; k < 100; k++) {
      var i = cellSq(k), p = g.board[i], cls = "sc" + (LAKES[i] ? " lake" : "");
      if (g.phase === "setup" && inZone(i)) cls += " zone";
      if (sel === i) cls += " sel";
      if (targets[i]) cls += p ? " tgt atk" : " tgt";
      if (sel === null && movable[i]) cls += " can";
      if (last.from === i || last.to === i) cls += " last";
      o += '<div class="' + cls + '" data-i="' + i + '">' + (p ? piece(p) : "") + "</div>";
    }
    return o + "</div>";
  }

  function lastHTML() {
    var l = g.last;
    if (!l) return "";
    if (!l.battle) return G.esc(nameOf(l.seat)) + " moved" + (l.piece === 2 ? " a scout" : "") + ".";
    var mine = l.seat === me();
    var a = rname(l.att), d = rname(l.dfn), who = G.esc(nameOf(l.seat));
    var outcome = { att: (mine ? "You" : who) + " won", def: (mine ? "You" : who) + " lost", both: "Both pieces were removed", flag: "The flag was captured!" }[l.battle];
    return who + "'s <b>" + a + "</b> attacked " + (mine ? "their" : "your") + " <b>" + d + "</b>. " + outcome + ".";
  }

  function lostHTML() {
    function list(s) {
      var c = {};
      g.lost[s].forEach(function (r) { c[r] = (c[r] || 0) + 1; });
      return Object.keys(c).sort(function (a, b) { return b - a; }).map(function (r) { return '<span class="badge">' + SHORT[r] + (c[r] > 1 ? "&times;" + c[r] : "") + "</span>"; }).join("") || '<span class="meta">none</span>';
    }
    return '<div class="slost"><span class="cap">YOU LOST</span><div>' + list(me()) + '</div><span class="cap">THEY LOST</span><div>' + list(1 - me()) + "</div></div>";
  }

  function draw() {
    var land = L.landscape;
    var px = land ? Math.min(L.height - 4, L.width - 210) : Math.min(L.width, 600);
    var cell = Math.max(26, Math.floor((px - 4) / 10));
    el.className = "stz" + (land ? " land" : "");
    var side = "";
    if (g.phase === "setup") {
      var ready = you !== null && g.ready[you];
      side = '<p class="sub">' + (ready ? "Ready. Waiting for your opponent&hellip;" : "Arrange your army: tap two of your pieces to swap them. The flag is F, bombs are B, S is the spy.") + "</p>" +
        (you !== null ? '<div class="ramt">' + (ready ? '<button class="btn" data-sact="unready">Change my setup</button>' :
          '<button class="btn" data-sact="shuffle">New random setup</button><button class="btn primary" data-sact="ready">Ready</button>') + "</div>" : "");
    } else side = '<p class="slast">' + lastHTML() + "</p>" + lostHTML();
    el.innerHTML = boardHTML(cell) + '<div class="stside">' + side + "</div>";
  }

  function send(a) { busy = true; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }

  window.GAME_UI.hiddenarmies = {
    draws: true,
    chip: function (i) { return '<span class="gchip" style="background:' + (i === 0 ? "#c8463c" : "#3a6fc0") + '"></span>'; },
    seatExtra: function (i) { return g && g.phase === "setup" ? '<span class="xb"><span class="badge' + (g.ready[i] ? " ok" : "") + '">' + (g.ready[i] ? "READY" : "SETTING UP") + "</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="stz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var b = ev.target.closest("[data-sact]");
        if (b) { sel = null; send({ type: b.getAttribute("data-sact") }); return; }
        var c = ev.target.closest(".sc");
        if (!c) return;
        var i = +c.getAttribute("data-i");
        if (g.phase === "setup") {
          if (g.ready[you] || !inZone(i)) return;
          if (sel === null) { sel = i; draw(); return; }
          if (sel === i) { sel = null; draw(); return; }
          var a = sel; sel = null; send({ type: "swap", a: a, b: i }); return;
        }
        if (!g.moves.length) return;
        if (sel !== null && g.moves.some(function (m) { return m[0] === sel && m[1] === i; })) { var f = sel; sel = null; send({ type: "move", from: f, to: i }); return; }
        sel = g.moves.some(function (m) { return m[0] === i; }) && sel !== i ? i : null;
        draw();
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.turn + "|" + JSON.stringify(view.last);
      if (k !== key && view.phase === "play") sel = null;
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "setup") return seat !== null && !v.ready[seat] ? { text: "Set up your army", you: true, sub: "Swap pieces, then press Ready." } : { text: "Setting up", sub: "Waiting for " + nameOf(1 - me()) };
      if (v.turn === seat) return { text: "Your move", you: true, sub: "Tap a piece, then where it goes. Moving onto an enemy attacks it." };
      return { text: nameOf(v.turn) + "'s move", sub: v.turn === 0 ? "Red to move" : "Blue to move" };
    },
    info: function () { return '<span class="counts">10 Marshal &middot; 9 General &middot; 8 Colonel &middot; 7 Major &middot; 6 Captain &middot; 5 Lieutenant &middot; 4 Sergeant &middot; 3 Miner (defuses bombs) &middot; 2 Scout (runs) &middot; S Spy (beats the Marshal when attacking)</span>'; }
  };
})();
