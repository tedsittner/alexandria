/* Gin Rummy table. The Pi arranges your melds for you and checks knocks (rules/gin.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, key = "", busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "The computer" : x.name) : "Player " + (s + 1); }
  function myTurn() { return you !== null && g.phase === "play" && g.turn === you && !g.result; }
  function other() { return you === null ? 1 : 1 - you; }

  function groups(melds, dead, cls, extra) {
    return melds.map(function (m) { return '<span class="ggroup meld">' + m.map(function (c) { return G.card(c, cls + (extra ? extra(c) : "")); }).join("") + "</span>"; }).join("") +
      (dead.length ? '<span class="ggroup dead">' + dead.map(function (c) { return G.card(c, cls + (extra ? extra(c) : "")); }).join("") + "</span>" : "");
  }

  function tableHTML() {
    var backs = "";
    for (var k = 0; k < g.counts[other()]; k++) backs += G.back("mini");
    var canDraw = myTurn() && !g.drew;
    return '<div class="gopp"><b>' + G.esc(nameOf(other())) + '</b><span class="backs">' + backs + '</span><span class="meta">' + g.scores[other()] + " pts</span></div>" +
      '<div class="gtable"><button class="gstock' + (canDraw ? " can" : "") + '" data-gact="stock"' + (canDraw ? "" : " disabled") + ">" + G.back("mid") + '<span class="meta">' + g.stock + " in stock</span></button>" +
      '<button class="gdisc' + (canDraw && g.top ? " can" : "") + '" data-gact="discard"' + (canDraw && g.top ? "" : " disabled") + ">" + (g.top ? G.card(g.top, "mid") : '<span class="empty-slot mid"></span>') + '<span class="meta">discard</span></button>' +
      (g.taken[other()].length ? '<div class="gtaken"><span class="cap">' + G.esc(nameOf(other())).toUpperCase() + " PICKED UP</span>" + g.taken[other()].map(function (c) { return G.card(c, "sm"); }).join("") + "</div>" : "") + "</div>";
  }

  function handHTML() {
    if (you === null) return "";
    var o = '<div class="ghand">' + groups(g.melds, g.dead, "big", function (c) {
      return (myTurn() && g.drew ? " tap" : "") + (sel === c ? " up" : "") + (g.just_drew === c ? " new" : "");
    }) + "</div>";
    var b = "", d = g.deadwood;
    o += '<div class="gdw">Deadwood: <b>' + d + "</b>" + (g.melds.length ? " &middot; " + g.melds.length + " meld" + (g.melds.length > 1 ? "s" : "") : "") + "</div>";
    if (myTurn()) {
      if (!g.drew) b = '<span class="sub">Tap the stock or the discard pile to draw.</span>';
      else {
        var kw = g.knock_with || {};
        b = '<button class="btn primary" data-gact="throw"' + (sel ? "" : " disabled") + ">" + (sel ? "Discard " + G.cardLabel(sel) : "Tap a card to discard") + "</button>";
        if (sel && kw[sel] !== undefined) b += '<button class="btn" data-gact="knock">' + (kw[sel] === 0 ? "Discard " + G.cardLabel(sel) + " and go Gin!" : "Discard " + G.cardLabel(sel) + " and knock (" + kw[sel] + ")") + "</button>";
        else if (Object.keys(kw).length) b += '<span class="sub">You can knock: pick a card that leaves 10 or less.</span>';
      }
    } else if (g.phase === "summary" && g.ready.indexOf(you) < 0 && !g.result) b = '<button class="btn primary" data-gact="ready">Next hand</button>';
    return o + (b ? '<div class="handbar">' + b + "</div>" : "");
  }

  function summaryHTML() {
    var s = g.summary;
    if (s.draw) return '<div class="gsum"><b>The stock ran out: no score this hand.</b></div>';
    var o = '<div class="gsum"><b>' + G.esc(nameOf(s.winner)) + (s.winner === you ? " score " : " scores ") + s.points + " (" + s.why + ")</b>";
    [0, 1].forEach(function (p) {
      o += '<div class="gsrow"><span class="n">' + G.esc(nameOf(p)) + (p === s.knocker ? " knocked" : "") + " &middot; deadwood " + s.deadwood[p] + "</span>" +
        '<div class="ghand small">' + groups(s.melds[p], s.dead[p], "sm", function (c) { return s.laid.indexOf(c) >= 0 ? " laid" : ""; }) + "</div></div>";
    });
    if (s.laid.length) o += '<span class="meta">Laid off: ' + s.laid.map(G.cardLabel).join(" ") + "</span>";
    return o + "</div>";
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 820 : 640));
    var W = Math.floor((w - 40) / 8.6);
    if (L.landscape) W = Math.min(W, Math.floor((L.height - 46 - 180) / 1.55));
    W = Math.max(40, Math.min(76, W));
    el.style.width = w + "px";
    el.style.setProperty("--w", W + "px");
    el.innerHTML = (g.phase === "summary" ? summaryHTML() : tableHTML()) + handHTML();
  }

  function send(a) { busy = true; sel = null; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); draw(); }

  window.GAME_UI.gin = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + g.scores[i] + " / " + g.target + "</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="gz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var b = ev.target.closest("[data-gact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-gact");
          if (k === "stock" || k === "discard") send({ type: "draw", from: k });
          else if (k === "throw") send({ type: "discard", card: sel });
          else if (k === "knock") send({ type: "discard", card: sel, knock: true });
          else send({ type: "ready" });
          return;
        }
        var cd = ev.target.closest(".ghand .kc.tap");
        if (!cd) return;
        var c = cd.getAttribute("data-card");
        if (sel === c && !(g.knock_with || {})[c] && (g.knock_with || {})[c] !== 0) send({ type: "discard", card: c });
        else { sel = c; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = (view.hand || []).join() + "|" + view.turn + "|" + view.phase;
      if (k !== key) sel = null;
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "summary") return { text: "Hand " + v.hand_no + " over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.drew ? "Discard a card (tap it, then tap again)." : "Draw from the stock or the discard pile." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Hand " + v.hand_no + " · first to " + v.target };
    },
    info: function () { return '<span class="counts">Face cards 10, aces 1. Knock at 10 or less; gin = no deadwood.</span>'; }
  };
})();
