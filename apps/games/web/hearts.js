/* Hearts table: you at the bottom, the others clockwise (left, across, right). The Pi deals, checks every
   card and keeps score (rules/hearts.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, sel = [], key = "", busy = false;
  var POS = ["bottom", "left", "up", "right"];

  function me() { return you === null ? 0 : you; }
  function pos(s) { return POS[(s - me() + 4) % 4]; }
  function nameOf(s) {
    if (s === you) return "You";
    var x = room.seats[s];
    return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Seat " + (s + 1);
  }
  function dirName(d) { return { left: "left", right: "right", across: "across" }[d] || ""; }

  function tableHTML(W) {
    var o = '<div class="felt' + (g.phase === "summary" && g.summary ? " sum" : "") + '">';
    for (var s = 0; s < 4; s++) {
      var p = pos(s), turn = g.phase === "play" && g.turn === s;
      var extra = g.phase === "pass" ? (g.passed[s] ? '<span class="badge ok">PASSED</span>' : "") : '<span class="badge">' + g.taken[s] + " PTS</span>";
      if (s !== me() || you === null) {
        o += '<div class="tag ' + p + (turn ? " turn" : "") + '"><b>' + G.esc(nameOf(s)) + "</b>" + extra +
          '<span class="meta">' + g.counts[s] + " cards &middot; " + g.scores[s] + "</span></div>";
      } else {
        o += '<div class="tag ' + p + " mine" + (turn ? " turn" : "") + '"><b>You</b>' + extra + '<span class="meta">' + g.scores[s] + " total</span></div>";
      }
    }
    if (g.phase === "summary" && g.summary) {
      var sm = g.summary;
      o += '<div class="tsum"><b>' + (sm.moon !== null ? G.esc(nameOf(sm.moon)) + " shot the moon!" : "Hand " + g.hand_no + " scores") + "</b>" +
        [0, 1, 2, 3].map(function (s) { return '<span>' + G.esc(nameOf(s)) + ": +" + sm.added[s] + " &rarr; <b>" + g.scores[s] + "</b></span>"; }).join("") + "</div>";
    } else {
      o += '<div class="trick">';
      g.trick.forEach(function (t) { o += '<span class="tc ' + pos(t[0]) + '">' + G.card(t[1], "mid") + "</span>"; });
      o += "</div>";
      if (g.last_trick && !g.trick.length) {
        o += '<div class="lasttrick"><span class="cap">LAST: ' + G.esc(nameOf(g.last_trick.winner)).toUpperCase() + (g.last_trick.points ? " +" + g.last_trick.points : "") + "</span>" +
          g.last_trick.cards.map(function (t) { return G.card(t[1], "sm"); }).join("") + "</div>";
      }
    }
    return o + "</div>";
  }

  function handHTML(W, w) {
    if (you === null) return "";
    var h = g.hand || [], n = h.length;
    var step = n > 1 ? Math.min(W + 6, Math.floor((w - W - 4) / (n - 1))) : 0;
    var o = '<div class="fan" style="height:' + Math.round(W * 1.4 + 14) + 'px">';
    h.forEach(function (c, i) {
      var cls = "big";
      var playable = g.phase === "play" && g.turn === you && g.legal.indexOf(c) >= 0;
      var passing = g.phase === "pass" && !g.passed[you];
      if (sel.indexOf(c) >= 0) cls += " up";
      if (g.phase === "play" && g.turn === you && !playable) cls += " dim";
      if (playable || passing) cls += " tap";
      if ((g.received || []).indexOf(c) >= 0) cls += " new";
      o += G.card(c, cls, ' style="left:' + (i * step) + 'px"');
    });
    o += "</div>";
    var btn = "";
    if (g.phase === "pass" && !g.passed[you]) {
      btn = '<button class="btn primary" data-hact="pass"' + (sel.length === 3 ? "" : " disabled") + ">" +
        (sel.length === 3 ? "Pass " + sel.map(G.cardLabel).join(" ") : "Pick 3 cards") + " to " + G.esc(nameOf(g.pass_to)) + " (" + dirName(g.pass_dir) + ")</button>";
    } else if (g.phase === "pass") {
      btn = '<button class="btn" disabled>Waiting for the others to pass</button>';
    } else if (g.phase === "play" && g.turn === you) {
      btn = '<button class="btn primary" data-hact="play"' + (sel.length === 1 ? "" : " disabled") + ">" + (sel.length === 1 ? "Play " + G.cardLabel(sel[0]) : "Tap a card, then tap it again") + "</button>";
    } else if (g.phase === "summary" && g.ready.indexOf(you) < 0 && !g.result) {
      btn = '<button class="btn primary" data-hact="ready">Next hand</button>';
    }
    return o + (btn ? '<div class="handbar">' + btn + "</div>" : "");
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 820 : 640));
    var W = Math.floor(w / 7.5);
    if (L.landscape) W = Math.min(W, Math.floor((L.height - 46 - 40) / 3.9));
    W = Math.max(46, Math.min(84, W));
    el.style.width = w + "px";
    el.style.setProperty("--w", W + "px");
    el.innerHTML = tableHTML(W) + handHTML(W, w);
    var felt = el.querySelector(".felt");
    felt.style.height = Math.max(170, Math.round(W * 2.5 + 30)) + "px";
  }

  function send(a) { busy = true; ctx.send(a).then(function () { busy = false; }, function () { busy = false; sel = []; draw(); }); }

  window.GAME_UI.hearts = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="hz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var b = ev.target.closest("[data-hact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-hact");
          if (k === "pass") send({ type: "pass", cards: sel.slice() });
          else if (k === "play") send({ type: "play", card: sel[0] });
          else send({ type: "ready" });
          return;
        }
        var cd = ev.target.closest(".fan .kc.tap");
        if (!cd) return;
        var c = cd.getAttribute("data-card");
        if (g.phase === "pass") {
          var i = sel.indexOf(c);
          if (i >= 0) sel.splice(i, 1); else { sel.push(c); if (sel.length > 3) sel.shift(); }
          draw();
        } else if (sel.length === 1 && sel[0] === c) send({ type: "play", card: c });
        else { sel = [c]; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      g = view; you = seat; L = layout; room = rm;
      var k = view.phase + "|" + view.hand_no + "|" + (view.hand || []).length + "|" + view.turn;
      if (k !== key) sel = [];
      key = k;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "pass") return seat !== null && !v.passed[seat] ? { text: "Pass three cards", you: true, sub: "Pass " + dirName(v.pass_dir) + " this hand." } :
        { text: "Passing", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      if (v.phase === "play") return v.turn === seat ? { text: "Your play", you: true, sub: v.first && !v.trick.length ? "Lead the 2 of clubs." : (v.broken ? "Hearts are broken." : "Hearts not broken yet.") } :
        { text: nameOf(v.turn) + "'s play", sub: "Hand " + v.hand_no };
      return { text: "Hand over", sub: seat !== null && v.ready.indexOf(seat) < 0 ? "Press Next hand when ready." : "Waiting for " + v.waiting.map(nameOf).join(", ") };
    },
    info: function (v) { return '<span class="counts">Game ends at 100; lowest score wins.</span>'; }
  };
})();
