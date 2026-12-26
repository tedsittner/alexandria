/* Go board: tap a point to place a stone. After both players pass, tap groups to mark them dead, then accept.
   The Pi enforces captures, suicide and ko, and counts the score (rules/go.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, busy = false;
  var STAR = { 9: [20, 24, 40, 56, 60], 13: [42, 48, 84, 120, 126], 19: [60, 66, 72, 174, 180, 186, 288, 294, 300] };
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "The computer" : x.name) : ["Black", "White"][s]; }
  function draw(px) {
    if (g.phase === "pick") {
      el.innerHTML = you === 0 ? '<div class="sdpick"><span class="h1">Board size</span>' + g.sizes.map(function (n) {
        return '<button class="btn sdlevel" data-size="' + n + '"><b>' + n + "&times;" + n + "</b><span>" + { 9: "A quick game, 15 to 30 minutes. Best for learning.", 13: "Medium, about an hour.", 19: "The full board. A long game." }[n] + "</span></button>";
      }).join("") + "</div>" : '<p class="note">Black is choosing the board size&hellip;</p>';
      return;
    }
    var n = g.n, S = Math.min(px, 760), cell = S / (n + 1), r = cell * 0.47, dead = {}, o = [];
    g.dead.forEach(function (i) { dead[i] = 1; });
    o.push('<svg viewBox="0 0 ' + S + " " + S + '" width="' + S + '" height="' + S + '" class="goboard">');
    o.push('<rect x="0" y="0" width="' + S + '" height="' + S + '" rx="8" fill="#dcb46a"/>');
    for (var k = 0; k < n; k++) {
      var p = cell * (k + 1);
      o.push('<line x1="' + cell + '" y1="' + p + '" x2="' + cell * n + '" y2="' + p + '" stroke="#3b2a12" stroke-width="1"/>');
      o.push('<line x1="' + p + '" y1="' + cell + '" x2="' + p + '" y2="' + cell * n + '" stroke="#3b2a12" stroke-width="1"/>');
    }
    (STAR[n] || []).forEach(function (i) { o.push('<circle cx="' + cell * (i % n + 1) + '" cy="' + cell * (Math.floor(i / n) + 1) + '" r="' + Math.max(2, cell * 0.09) + '" fill="#3b2a12"/>'); });
    var scoring = g.phase === "score" || g.result;
    for (var i = 0; i < n * n; i++) {
      var x = cell * (i % n + 1), y = cell * (Math.floor(i / n) + 1), s = g.board.charAt(i);
      if (s !== ".") {
        o.push('<circle cx="' + x + '" cy="' + y + '" r="' + r + '" class="gost ' + s + (dead[i] ? " dead" : "") + '"/>');
        if (i === g.last) o.push('<circle cx="' + x + '" cy="' + y + '" r="' + r * 0.38 + '" fill="none" stroke="' + (s === "b" ? "#f4efe2" : "#1d1d1b") + '" stroke-width="2"/>');
      }
      if (scoring && g.owner && g.owner.charAt(i) !== "." && (s === "." || dead[i]))
        o.push('<rect x="' + (x - cell * 0.16) + '" y="' + (y - cell * 0.16) + '" width="' + cell * 0.32 + '" height="' + cell * 0.32 + '" fill="' + (g.owner.charAt(i) === "b" ? "#1d1d1b" : "#f4efe2") + '"/>');
      o.push('<rect x="' + (x - cell / 2) + '" y="' + (y - cell / 2) + '" width="' + cell + '" height="' + cell + '" fill="transparent" data-i="' + i + '"/>');
    }
    o.push("</svg>");
    var bar = "";
    if (you !== null && !g.result) {
      if (g.phase === "play" && g.turn === you) bar = '<button class="btn" data-go="pass">Pass</button>';
      if (g.phase === "score") bar = '<button class="btn primary" data-go="accept"' + (g.accepted.indexOf(you) >= 0 ? " disabled" : "") + ">" + (g.accepted.indexOf(you) >= 0 ? "Accepted: waiting" : "Accept the score") + "</button>" +
        '<button class="btn quiet" data-go="resume">Keep playing instead</button>';
    }
    el.innerHTML = '<div class="gowrap">' + o.join("") + "</div>" + (bar ? '<div class="ramt" style="justify-content:center">' + bar + "</div>" : "");
  }
  window.GAME_UI.go = {
    draws: false,
    chip: function (i) { return '<span class="gchip ' + (i === 0 ? "b" : "w") + '" style="' + (i === 1 ? "background:#f4efe2" : "") + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="goz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null || !g) return;
        var b = ev.target.closest("[data-size],[data-go],[data-i]");
        if (!b || b.disabled) return;
        var a;
        if (b.hasAttribute("data-size")) a = { type: "start", n: +b.getAttribute("data-size") };
        else if (b.hasAttribute("data-go")) a = { type: b.getAttribute("data-go") };
        else if (g.phase === "score") a = { type: "toggle", i: +b.getAttribute("data-i") };
        else if (g.phase === "play" && g.turn === you) a = { type: "move", i: +b.getAttribute("data-i") };
        if (!a) return;
        busy = true;
        ctx.send(a).then(function () { busy = false; }, function () { busy = false; });
      });
    },
    update: function (view, seat, px, L, rm) { g = view; you = seat; room = rm; draw(px); },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "pick") return { text: seat === 0 ? "Pick a board" : "Waiting", you: seat === 0, sub: "9x9, 13x13 or 19x19." };
      if (v.phase === "score") return { text: "Both passed: count the score", you: seat !== null && v.accepted.indexOf(seat) < 0, sub: "Tap any dead group to mark it (tap again to undo), then accept. Black " + v.score[0] + ", White " + v.score[1] + "." };
      var note = v.last === "pass" ? nameOf(1 - v.turn) + " passed. " : v.note ? G.cap(v.note) + ". " : "";
      if (seat === v.turn) return { text: "Your move", you: true, sub: note + "Tap a point." };
      return { text: nameOf(v.turn) + "'s move", sub: note };
    },
    info: function (v) { return v && v.phase !== "pick" ? '<span class="sub">Captured: Black ' + v.caps[0] + ", White " + v.caps[1] + " &middot; komi " + v.komi + "</span>" : ""; }
  };
})();
