/* Cribbage table for the room page. The Pi deals, checks every play and does all the counting
   (rules/cribbage.py); this page shows the table and sends taps. */
(function () {
  var SUIT = { S: "♠︎", H: "♥︎", D: "♦︎", C: "♣︎" };
  var PEG = ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"];
  var el, ctx, g = null, you = null, room = null, L = null, sel = [], lastKey = "", nPlayers = 2, busy = false;

  function rk(c) { return c.charAt(0) === "T" ? "10" : c.charAt(0); }
  function red(c) { return c.charAt(1) === "H" || c.charAt(1) === "D"; }
  function card(c, cls, extra) {
    return '<span class="kc' + (red(c) ? " red" : "") + (cls ? " " + cls : "") + '" data-card="' + c + '"' + (extra || "") +
      '><span class="ix">' + rk(c) + "<br>" + SUIT[c.charAt(1)] + '</span><span class="pip">' + SUIT[c.charAt(1)] + "</span></span>";
  }
  function back(cls) { return '<span class="kc back' + (cls ? " " + cls : "") + '"></span>'; }
  function label(c) { return rk(c) + SUIT[c.charAt(1)]; }
  function team(s) { return g && g.teams ? s % 2 : s; }
  function color(s) { return PEG[g && g.teams ? s % 2 : s]; }
  function nameOf(s) {
    if (s === you) return "You";
    var x = room.seats[s];
    return x ? (x.bot ? "Computer" + (nPlayers > 2 ? " " + (s + 1) : "") : x.name) : "Seat " + (s + 1);
  }
  function teamName(t) {
    if (!g.teams) return nameOf(t);
    return you !== null ? (team(you) === t ? "Your team" : "Other team") : "Seats " + (t + 1) + " & " + (t + 3);
  }
  function teamMembers(t) { return nameOf(t) + " & " + nameOf(t + 2); }

  /* ---------------- scoreboard: one lane per player (or partnership) */
  function board(w) {
    var lanes = g.score.length, lh = L.compact ? 24 : 30, pad = L.compact ? 5 : 8, x0 = 112, x1 = w - 34, H = lanes * lh + pad * 2;
    var X = function (s) { return x0 + (x1 - x0) * s / g.game; };
    var o = '<svg class="cboard" viewBox="0 0 ' + w + " " + H + '" width="' + w + '" height="' + H + '">';
    for (var t = 0; t < lanes; t++) {
      var y = pad + t * lh + lh / 2, col = PEG[t];
      var me = you !== null && team(you) === t;
      o += '<text x="4" y="' + (y + 4) + '" class="lane' + (me ? " me" : "") + '">' + G.esc(teamName(t)).slice(0, 15) + "</text>";
      o += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" class="track"/>';
      for (var s = 5; s <= 120; s += 5) {
        var big = s % 30 === 0;
        o += '<line x1="' + X(s) + '" y1="' + (y - (big ? 7 : 3)) + '" x2="' + X(s) + '" y2="' + (y + (big ? 7 : 3)) + '" class="tick' + (big ? " big" : "") + '"/>';
      }
      o += '<line x1="' + X(g.game) + '" y1="' + (y - 9) + '" x2="' + X(g.game) + '" y2="' + (y + 9) + '" class="tick end"/>';
      if (g.back[t] !== g.score[t]) o += '<circle cx="' + X(g.back[t]) + '" cy="' + y + '" r="4.5" fill="none" stroke="' + col + '" stroke-width="2"/>';
      o += '<circle cx="' + X(g.score[t]) + '" cy="' + y + '" r="6.5" fill="' + col + '" stroke="#101110" stroke-width="1.5"/>';
      o += '<text x="' + (w - 2) + '" y="' + (y + 5) + '" class="pts" text-anchor="end">' + g.score[t] + "</text>";
    }
    return o + "</svg>";
  }

  function logLine(e) {
    if (e.pts) return '<b style="color:' + color(e.seat) + '">' + G.esc(nameOf(e.seat)) + "</b> " + G.esc(e.why) + " for " + e.pts;
    if (e.go) return G.esc(nameOf(e.seat)) + (e.seat === you ? " can't play: go" : " says go");
    if (e.card) return G.esc(nameOf(e.seat)) + " played " + label(e.card) + " (" + e.count + ")";
    if (e.reset) return "The count starts again";
    if (e.starter) return "Starter: " + label(e.starter);
    if (e.deal !== undefined) return G.esc(nameOf(e.deal)) + (e.deal === you ? " deal" : " deals");
    return "";
  }

  function opponents() {
    var o = "";
    for (var s = 0; s < g.n; s++) {
      if (s === you) continue;
      var badges = (s === g.dealer ? '<span class="badge">DEALER</span>' : "") +
        (g.teams && you !== null && team(s) === team(you) ? '<span class="badge">PARTNER</span>' : "") +
        (g.phase === "discard" ? (g.discarded[s] ? '<span class="badge ok">CRIB &#10003;</span>' : "") : "") +
        (g.peg && g.peg.go.indexOf(s) >= 0 ? '<span class="badge">GO</span>' : "");
      var backs = "";
      for (var k = 0; k < g.counts[s]; k++) backs += back("mini");
      var turn = g.waiting.indexOf(s) >= 0 && g.phase === "play";
      o += '<div class="opp' + (turn ? " turn" : "") + '"><span class="who"><span class="dotc" style="background:' + color(s) + '"></span>' +
        G.esc(nameOf(s)) + badges + '</span><span class="backs">' + backs + "</span></div>";
    }
    return '<div class="opps">' + o + "</div>";
  }

  function centre(W) {
    var starter = g.starter ? card(g.starter, "mid") : back("mid");
    var crib = '<div class="pilebox"><span class="cap">' + (g.dealer === you ? "YOUR" : G.esc(nameOf(g.dealer)).toUpperCase() + "'S") +
      " CRIB</span>" + (g.crib_count ? back("mid") + '<span class="cnt">' + g.crib_count + "</span>" : '<span class="empty-slot mid"></span>') + "</div>";
    var o = '<div class="table"><div class="pilebox"><span class="cap">STARTER</span>' + starter + "</div>" + crib;
    if (g.peg) {
      var pile = g.peg.pile.map(function (c, i) {
        var who = g.peg.played[g.peg.played.length - g.peg.pile.length + i][0];
        return '<span class="pl" style="border-color:' + color(who) + '">' + card(c, "mid") + "</span>";
      }).join("");
      o += '<div class="pilebox grow"><span class="cap">THE PLAY</span><div class="pile">' + (pile || '<span class="empty-slot mid"></span>') +
        '</div></div><div class="countbox"><span class="cap">COUNT</span><span class="count">' + g.peg.count + "</span></div>";
    }
    return o + "</div>";
  }

  function showHTML() {
    var rows = g.show.map(function (h) {
      var who = h.crib ? (h.seat === you ? "Your crib" : nameOf(h.seat) + "'s crib") : (h.seat === you ? "Your hand" : nameOf(h.seat) + "'s hand");
      var lines = h.lines.length ? h.lines.map(function (l) { return G.esc(l[0]) + " <b>" + l[1] + "</b>"; }).join(" &middot; ") : "Nineteen (nothing)";
      return '<div class="showrow' + (h.counted ? "" : " skipped") + '"><span class="dotc" style="background:' + color(h.seat) + '"></span>' +
        '<span class="cards">' + h.cards.map(function (c) { return card(c, "sm"); }).join("") + '<span class="plus">+</span>' + card(g.starter, "sm starter") +
        '</span><span class="what"><b>' + G.esc(who) + '</b><span class="lines">' + (h.counted ? lines : "not counted: the game was over") +
        '</span></span><span class="tot">' + h.total + "</span></div>";
    }).join("");
    return '<div class="show">' + rows + "</div>";
  }

  function handHTML(W) {
    if (you === null) return "";
    var cards = g.hand || [];
    var o = '<div class="hand" style="--w:' + W + 'px">';
    var can = g.phase === "play" ? g.playable || [] : null;
    cards.forEach(function (c) {
      var cls = "big";
      if (sel.indexOf(c) >= 0) cls += " up";
      if (g.phase === "play" && g.waiting[0] === you && can.indexOf(c) < 0) cls += " dim";
      if ((g.phase === "discard" && !g.discarded[you]) || (can && can.indexOf(c) >= 0)) cls += " tap";
      o += card(c, cls);
    });
    if (!cards.length && g.kept && g.phase === "play") o += '<span class="note">All your cards are played.</span>';
    o += "</div>";
    var btn = "";
    if (g.phase === "discard" && !g.discarded[you]) {
      var whose = g.dealer === you ? "your crib" : (g.teams && team(g.dealer) === team(you) ? "your partner's crib" : nameOf(g.dealer) + "'s crib");
      btn = '<button class="btn primary" data-cact="discard"' + (sel.length === g.need ? "" : " disabled") + ">Send " +
        (sel.length === g.need ? sel.map(label).join(" ") : g.need + " card" + (g.need > 1 ? "s" : "")) + " to " + G.esc(whose) + "</button>";
    } else if (g.phase === "play" && g.waiting[0] === you) {
      btn = '<button class="btn primary" data-cact="play"' + (sel.length === 1 ? "" : " disabled") + ">" +
        (sel.length === 1 ? "Play " + label(sel[0]) : "Tap a card to play") + "</button>";
    } else if (g.phase === "show" && g.ready.indexOf(you) < 0) {
      btn = '<button class="btn primary" data-cact="ready">Next hand</button>';
    }
    return o + (btn ? '<div class="handbar">' + btn + "</div>" : "");
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 900 : 640));
    // landscape: the side panel already lists the players, so the table drops its own row of them
    L.compact = L.landscape && L.height < 640;
    var lanes = g.score.length, fixed = L.landscape ? (lanes * (L.compact ? 24 : 30) + 16) + 38 + (L.compact ? 22 : 44) + 12 + 46 + 36 : 0;
    var W = Math.floor((w - 20) / 6.8);
    if (L.landscape) W = Math.min(W, Math.floor((L.height - fixed) / 2.4));
    W = Math.max(46, Math.min(L.landscape ? 80 : 84, W));
    el.style.width = w + "px";
    el.style.setProperty("--w", W + "px");
    el.className = "crib" + (L.compact ? " compact" : "");
    var log = g.log.slice(L.compact ? -1 : -3).map(logLine).filter(Boolean).reverse();
    var middle = (g.phase === "show" || g.phase === "over") && g.show ? showHTML() : centre(W);
    el.innerHTML = board(w) + (L.landscape ? "" : opponents()) + middle +
      '<div class="ticker">' + log.map(function (l, i) { return '<span class="' + (i ? "old" : "") + '">' + l + "</span>"; }).join("") + "</div>" +
      handHTML(W);
  }

  function tapCard(c) {
    if (you === null || busy) return;
    if (g.phase === "discard" && !g.discarded[you]) {
      var i = sel.indexOf(c);
      if (i >= 0) sel.splice(i, 1);
      else { sel.push(c); if (sel.length > g.need) sel.shift(); }
      draw();
    } else if (g.phase === "play" && (g.playable || []).indexOf(c) >= 0) {
      if (sel.length === 1 && sel[0] === c) return send({ type: "play", card: c });   // second tap plays it
      sel = [c];
      draw();
    }
  }
  function send(a) {
    busy = true;
    ctx.send(a).then(function () { busy = false; }, function () { busy = false; sel = []; draw(); });
  }

  window.GAME_UI.cribbage = {
    draws: false,
    seatExtra: function (i) {
      if (!g || i >= g.n) return "";
      var b = "";
      if (i === g.dealer) b += '<span class="badge">DEALER</span>';
      if (g.teams && you !== null && i !== you && team(i) === team(you)) b += '<span class="badge">PARTNER</span>';
      if (g.phase === "discard" && g.discarded[i]) b += '<span class="badge ok">CRIB &#10003;</span>';
      if (g.peg && g.peg.go.indexOf(i) >= 0) b += '<span class="badge">GO</span>';
      if (g.phase === "play" && i !== you) b += '<span class="badge">' + g.counts[i] + " LEFT</span>";
      return b ? '<span class="xb">' + b + "</span>" : "";
    },
    chip: function (i) { return '<span class="gchip" style="background:' + PEG[nPlayers === 4 ? i % 2 : i] + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="crib"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var b = ev.target.closest("[data-cact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-cact");
          if (k === "discard") send({ type: "discard", cards: sel.slice() });
          else if (k === "play") send({ type: "play", card: sel[0] });
          else send({ type: "ready" });
          return;
        }
        var cd = ev.target.closest(".hand .kc");
        if (cd) tapCard(cd.getAttribute("data-card"));
      });
    },
    update: function (view, seat, px, layout, rm) {
      var key = view.phase + "|" + view.hand_no + "|" + (view.hand || []).join(",") + "|" + JSON.stringify(view.playable || []) + "|" + seat;
      if (key !== lastKey) sel = [];
      lastKey = key;
      g = view; you = seat; L = layout; room = rm; nPlayers = view.n;
      draw();
    },
    status: function (v, seat, rm) {
      room = rm; g = v; you = seat;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "discard") {
        if (seat !== null && !v.discarded[seat])
          return { text: "Choose for the crib", you: true, sub: "Tap " + v.need + " card" + (v.need > 1 ? "s" : "") + " to send to " +
            (v.dealer === seat ? "your own crib." : nameOf(v.dealer) + "'s crib.") };
        var left = v.waiting.map(nameOf);
        return { text: "Waiting for the crib", sub: left.join(", ") + (left.length > 1 ? " are" : " is") + " still choosing." };
      }
      if (v.phase === "play") {
        if (v.waiting[0] === seat) return { text: "Your play", you: true, sub: "Tap a card, then tap it again (or press Play). The count can't pass 31." };
        return { text: nameOf(v.waiting[0]) + (v.waiting[0] === seat ? "" : "'s play"), sub: "Count " + v.peg.count };
      }
      if (v.phase === "show") {
        if (seat !== null && v.ready.indexOf(seat) < 0) return { text: "The show", you: true, sub: "Hands are counted for you. Press Next hand when you've seen them." };
        return { text: "The show", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      }
      return { text: "" };
    },
    info: function (v) {
      var t = v.score.map(function (s, i) { return G.esc(teamName(i)) + (v.teams ? " (" + G.esc(teamMembers(i)) + ")" : "") + " " + s; }).join(" &middot; ");
      return '<span class="counts">' + t + " &middot; hand " + v.hand_no + "</span>" +
        (v.teams ? '<span class="counts">Partners sit across: seats 1 &amp; 3 against 2 &amp; 4</span>' : "");
    }
  };
})();
