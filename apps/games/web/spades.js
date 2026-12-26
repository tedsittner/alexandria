/* Spades table (copied from the Hearts table): you at the bottom, partner across. The Pi deals, checks every
   card and keeps score (rules/spades.py). */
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
      var bid = g.bids[s] === null ? "&hellip;" : g.bids[s] === 0 ? "NIL" : g.bids[s];
      var extra = '<span class="badge' + (s % 2 === me() % 2 ? " ok" : "") + '">BID ' + bid + (g.phase === "bid" ? "" : " &middot; TOOK " + g.tricks[s]) + "</span>";
      if (s !== me() || you === null) {
        o += '<div class="tag ' + p + (turn ? " turn" : "") + '"><b>' + G.esc(nameOf(s)) + "</b>" + extra +
          '<span class="meta">' + (s === (me() + 2) % 4 ? "partner &middot; " : "") + (s === g.dealer ? "dealer &middot; " : "") + g.counts[s] + " cards</span></div>";
      } else {
        o += '<div class="tag ' + p + " mine" + (turn ? " turn" : "") + '"><b>You</b>' + extra + "</div>";
      }
    }
    if (g.phase === "summary" && g.summary) {
      var sm = g.summary;
      o += '<div class="tsum">' + [0, 1].map(function (t) {
        var mine = you !== null && t === you % 2;
        return "<b>" + (mine ? "Your side" : "Other side") + " " + g.scores[t] + "</b>" + sm.lines[t].map(function (l) { return "<span>" + G.esc(l[0]) + " " + (l[1] > 0 ? "+" : "") + l[1] + "</span>"; }).join("");
      }).join("") + "</div>";
    } else {
      o += '<div class="trick">';
      g.trick.forEach(function (t) { o += '<span class="tc ' + pos(t[0]) + '">' + G.card(t[1], "mid") + "</span>"; });
      o += "</div>";
      if (g.last_trick && !g.trick.length) {
        o += '<div class="lasttrick"><span class="cap">LAST: ' + G.esc(nameOf(g.last_trick.winner)).toUpperCase() + "</span>" +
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
      var passing = false;
      if (sel.indexOf(c) >= 0) cls += " up";
      if (g.phase === "play" && g.turn === you && !playable) cls += " dim";
      if (playable || passing) cls += " tap";
      o += G.card(c, cls, ' style="left:' + (i * step) + 'px"');
    });
    o += "</div>";
    var btn = "";
    if (g.phase === "bid" && g.turn === you) {
      btn = '<div class="bids"><span class="cap">YOUR BID (TRICKS YOU\'LL TAKE)</span>';
      for (var b = 0; b <= 13; b++) btn += '<button class="btn small' + (b === 0 ? " quiet" : "") + '" data-bid="' + b + '">' + (b === 0 ? "Nil" : b) + "</button>";
      btn += "</div>";
    } else if (g.phase === "play" && g.turn === you) {
      btn = '<button class="btn primary" data-hact="play"' + (sel.length === 1 ? "" : " disabled") + ">" + (sel.length === 1 ? "Play " + G.cardLabel(sel[0]) : "Tap a card, then tap it again") + "</button>";
    } else if (g.phase === "summary" && g.ready.indexOf(you) < 0 && !g.result) {
      btn = '<button class="btn primary" data-hact="ready">Next hand</button>';
    }
    return o + (btn ? '<div class="handbar' + (g.phase === "bid" ? " bidbar" : "") + '">' + btn + "</div>" : "");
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

  window.GAME_UI.spades = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8"][i % 2] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">BID ' + (g.bids[i] === null ? "&hellip;" : g.bids[i] === 0 ? "NIL" : g.bids[i]) + "</span>" + (i % 2 === (you === null ? 0 : you) % 2 ? '<span class="badge ok">' + (i === you ? "YOU" : "PARTNER") + "</span>" : "") + "</span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="hz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var bb = ev.target.closest("[data-bid]");
        if (bb) { send({ type: "bid", bid: +bb.getAttribute("data-bid") }); return; }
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
      if (v.phase === "bid") return v.turn === seat ? { text: "Your bid", you: true, sub: "How many tricks will you take? Nil = none at all." } : { text: nameOf(v.turn) + " is bidding", sub: "Hand " + v.hand_no };
      if (v.phase === "play") return v.turn === seat ? { text: "Your play", you: true, sub: v.broken ? "Spades are broken." : "Spades not broken yet." } : { text: nameOf(v.turn) + "'s play", sub: "Hand " + v.hand_no };
      return { text: "Hand over", sub: seat !== null && v.ready.indexOf(seat) < 0 ? "Press Next hand when ready." : "Waiting for " + v.waiting.map(nameOf).join(", ") };
    },
    info: function (v) {
      var m = you === null ? 0 : you % 2;
      return '<span class="counts">Your side ' + v.scores[m] + " (" + v.bags[m] + " bags) &middot; Other side " + v.scores[1 - m] + " (" + v.bags[1 - m] + " bags) &middot; to 500</span>";
    }
  };
})();
