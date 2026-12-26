/* Last Card table: tap a card that fits to play it (tap twice; wilds ask for a colour), or tap the deck to draw.
   The Pi shuffles, deals and checks every play (rules/lastcard.py). */
(function () {
  var HEX = { R: "#d9463b", G: "#3f9a4f", B: "#2f6fc4", Y: "#e3b324", W: "#1b1b19" };
  var NAME = { R: "red", G: "green", B: "blue", Y: "yellow" };
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, wild = null, key = "", busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function sym(c) { var k = c.charAt(1); return k === "S" ? "&#8856;" : k === "R" ? "&#8644;" : k === "D" ? "+2" : k === "F" ? "+4" : k === "W" ? "&#9733;" : k; }
  function ucard(c, cls) {
    var col = c.charAt(0), inner = col === "W" ? '<span class="wheel"></span><b>' + (c.charAt(1) === "F" ? "+4" : "") + "</b>" : "<b>" + sym(c) + "</b>";
    return '<span class="uc' + (cls || "") + '" data-card="' + c + '" style="--uc:' + HEX[col] + '"><span class="corner">' + sym(c) + '</span><span class="oval">' + inner + "</span></span>";
  }
  function myTurn() { return you !== null && g.phase === "play" && g.turn === you && !g.result; }

  function oppsHTML() {
    var o = "";
    for (var s = 0; s < g.n; s++) {
      if (s === you) continue;
      var backs = "";
      for (var k = 0; k < Math.min(g.counts[s], 12); k++) backs += '<span class="ub"></span>';
      o += '<div class="uopp' + (g.turn === s && g.phase === "play" ? " cur" : "") + '"><span class="n">' + G.esc(nameOf(s)) +
        (g.counts[s] === 1 ? ' <span class="onetag">1 card</span>' : "") + '</span><span class="ubacks">' + backs + '</span><span class="meta">' + g.counts[s] + " cards &middot; " + g.scores[s] + " pts</span></div>";
    }
    return '<div class="uopps">' + o + "</div>";
  }

  function tableHTML() {
    var l = g.last, msg = "";
    if (l && l.card) msg = G.esc(nameOf(l.seat)) + " played " + ucard(l.card, " tiny") + (l.card.charAt(0) === "W" ? " and chose " + NAME[l.color] : "");
    else if (l && l.draw) msg = G.esc(nameOf(l.seat)) + (l.seat === you ? " draw" : " drew") + " a card";
    return '<div class="utable"><button class="udeck' + (myTurn() && !g.drawn ? " can" : "") + '" data-uact="draw"' + (myTurn() && !g.drawn ? "" : " disabled") + '><span class="ub big"></span><span class="meta">' + g.deck + " left</span></button>" +
      '<div class="upile">' + ucard(g.top, " pile") + '<span class="ucol" style="background:' + HEX[g.color] + '">' + NAME[g.color] + "</span></div>" +
      '<div class="udir">' + (g.dir === 1 ? "&#8635;" : "&#8634;") + '<span class="meta">' + (g.n > 2 ? (g.dir === 1 ? "clockwise" : "counter-clockwise") : "") + "</span></div></div>" +
      '<div class="umsg">' + msg + "</div>";
  }

  function handHTML(W, w) {
    if (you === null) return "";
    var h = g.hand || [], n = h.length;
    var step = n > 1 ? Math.min(W + 6, Math.floor((w - W - 4) / (n - 1))) : 0;
    var o = '<div class="ufan" style="height:' + Math.round(W * 1.5 + 14) + 'px">';
    h.forEach(function (c, i) {
      var can = (g.playable || []).indexOf(c) >= 0, cls = can ? " tap" : (myTurn() ? " dim" : "");
      if (sel === i) cls += " up";
      if (g.drawn === c && can) cls += " drawn";
      o += ucard(c, cls).replace('class="uc', 'data-i="' + i + '" style="left:' + (i * step) + 'px;--uc:' + HEX[c.charAt(0)] + '" class="uc');
    });
    o += "</div>";
    var b = "";
    if (wild) {
      b = '<div class="upick"><span>Pick a color</span>' + "RGBY".split("").map(function (c) { return '<button class="btn" data-color="' + c + '" style="background:' + HEX[c] + ';color:#fff">' + NAME[c] + "</button>"; }).join("") +
        '<button class="btn quiet" data-color="">Cancel</button></div>';
    } else if (myTurn()) {
      if (g.drawn) b = '<button class="btn primary" data-uact="play"' + (sel !== null ? "" : " disabled") + ">Play the card you drew</button><button class=\"btn\" data-uact=\"keep\">Keep it</button>";
      else if (g.playable.length) b = '<button class="btn primary" data-uact="play"' + (sel !== null ? "" : " disabled") + ">" + (sel !== null ? "Play this card" : "Tap a card, then tap it again") + "</button>";
      else b = '<button class="btn primary" data-uact="draw">Nothing fits: draw a card</button>';
    } else if (g.phase === "between" && g.ready.indexOf(you) < 0 && !g.result) b = '<button class="btn primary" data-uact="ready">Next round</button>';
    return o + (b ? '<div class="handbar">' + b + "</div>" : "");
  }

  function betweenHTML() {
    var r = g.round_result;
    return '<div class="ures"><b>' + G.esc(nameOf(r.winner)) + (r.winner === you ? " win" : " wins") + " the round: +" + r.points + "</b>" +
      r.hands.map(function (h, s) { return s === r.winner ? "" : '<div class="urow"><span>' + G.esc(nameOf(s)) + "</span>" + h.map(function (c) { return ucard(c, " tiny"); }).join("") + "</div>"; }).join("") +
      '<span class="meta">' + range(g.n).map(function (s) { return G.esc(nameOf(s)) + " " + g.scores[s]; }).join(" &middot; ") + " &middot; first to " + g.target + "</span></div>";
  }
  function range(n) { var a = []; for (var i = 0; i < n; i++) a.push(i); return a; }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 820 : 640));
    var W = Math.floor(w / 7.5);
    if (L.landscape) W = Math.min(W, Math.floor((L.height - 46 - 190) / 1.6));
    W = Math.max(44, Math.min(80, W));
    el.style.width = w + "px";
    el.style.setProperty("--uw", W + "px");
    el.innerHTML = oppsHTML() + (g.phase === "between" && g.round_result ? betweenHTML() : tableHTML()) + handHTML(W, w);
  }

  function send(a) { busy = true; sel = null; wild = null; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); draw(); }
  function playSel() {
    var c = g.hand[sel];
    if (c.charAt(0) === "W") { wild = c; draw(); return; }
    send({ type: "play", card: c });
  }

  window.GAME_UI.lastcard = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#d9463b", "#2f6fc4", "#3f9a4f", "#e3b324"][i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.counts[i] + " CARDS</span><span class=\"badge\">" + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="uz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var cb = ev.target.closest("[data-color]");
        if (cb) { var col = cb.getAttribute("data-color"); if (!col) { wild = null; draw(); return; } send({ type: "play", card: wild, color: col }); return; }
        var b = ev.target.closest("[data-uact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-uact");
          if (k === "play") { if (sel !== null) playSel(); }
          else send({ type: k });
          return;
        }
        var cd = ev.target.closest(".ufan .uc.tap");
        if (!cd) return;
        var i = +cd.getAttribute("data-i");
        if (sel === i) playSel(); else { sel = i; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = (view.hand || []).join() + "|" + view.turn + "|" + view.drawn;
      if (k !== key) { sel = null; wild = null; }
      key = k;
      g = view; you = seat; L = layout; room = rm;
      if (g.drawn && sel === null && g.playable.length) sel = g.hand.indexOf(g.drawn);
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "between") return { text: "Round " + v.round + " over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.drawn ? "The card you drew fits: play it or keep it." : v.playable.length ? "Play a card that matches " + NAME[v.color] + " or the symbol." : "Nothing fits: draw a card." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Round " + v.round };
    },
    info: function () { return ""; }
  };
})();
