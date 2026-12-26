/* American mahjong table: the Charleston, then draw and discard into one shared pile. Your closest hands on
   the card are listed under your tiles, and the whole card opens from the button. The Pi checks every pass,
   call, joker swap and winning hand against the card (rules/amjong.py). */
(function () {
  var WNAME = { wE: "East", wS: "South", wW: "West", wN: "North" };
  var SUITC = { A: "#c0392b", B: "#2e8b57", C: "#2f6fc4" };
  var el, ctx, g = null, you = null, room = null, L = null, sel = [], key = "", busy = false, showCard = false, card = null;

  function me() { return you === null ? 0 : you; }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Seat " + (s + 1); }
  var MJCODE = { wE: "z1", wS: "z2", wW: "z3", wN: "z4", dW: "z5", dG: "z6", dR: "z7", F: "f1" };
  function tname(t) { return t === "J" ? "Joker" : t === "F" ? "Flower" : window.MJ.name(MJCODE[t] || t); }
  function tile(t, cls, attrs) {
    attrs = ' data-t="' + t + '"' + (attrs || "");
    if (t === "J") return '<span class="mjt jk' + (cls ? " " + cls : "") + '"' + attrs + '><span class="mjhan">J</span><span class="mjc">Jkr</span></span>';
    return window.MJ.tile(MJCODE[t] || t, cls, attrs);
  }
  function back(cls) { return '<span class="mt back' + (cls ? " " + cls : "") + '"></span>'; }
  function expHTML(es, cls, owner) {
    return es.map(function (e, k) {
      var o = '<span class="mmeld">';
      for (var i = 0; i < e.n; i++) o += tile(i < e.j ? "J" : e.tile, cls);
      return o + "</span>";
    }).join("");
  }
  function patHTML(p) {
    return p.split(" ").map(function (tok) {
      var s = /[ABC]$/.test(tok) ? tok.slice(-1) : null, body = s ? tok.slice(0, -1) : tok;
      return '<span class="amg" style="color:' + (s ? SUITC[s] : "var(--ink)") + '">' + body.replace(/O/g, "0") + "</span>";
    }).join(" ");
  }
  function lineHTML(i) { var c = card[i]; return patHTML(c[1]) + ' <span class="amv">' + (c[3] ? "C" : "X") + " " + c[2] + "</span>"; }

  function oppHTML(s) {
    var backs = "";
    for (var k = 0; k < Math.min(g.counts[s], 14); k++) backs += back("xs");
    return '<div class="mopp' + (g.turn === s ? " cur" : "") + '"><div class="mhead"><b>' + G.esc(nameOf(s)) + '</b><span class="badge">' + WNAME[g.winds[s]] + (s === g.dealer ? " &middot; DEALER" : "") +
      '</span><span class="meta">' + g.scores[s] + '</span>' + (g.picked && g.picked[s] ? '<span class="badge ok">PASSED</span>' : "") +
      '</div><div class="mrow">' + backs + '</div><div class="mrow">' + expHTML(g.exposed[s], "sm", s) + "</div></div>";
  }

  function centerHTML() {
    var o = '<div class="mcenter"><span class="meta">Hand ' + g.hand_no + " of " + g.hands + " &middot; " + g.wall + " tiles in the wall</span>";
    var l = g.last;
    if (l && l.exposed) o += "<span>" + G.esc(nameOf(l.seat)) + " called " + tile(l.tile, "xs") + " for a " + { 3: "pung", 4: "kong", 5: "quint" }[l.exposed] + "</span>";
    else if (l && l.swap) o += "<span>" + G.esc(nameOf(l.seat)) + " swapped " + tile(l.swap, "xs") + " for " + (l.owner === l.seat ? "their own" : G.esc(nameOf(l.owner)) + "'s") + " joker</span>";
    else if (l && l.discard) o += "<span>" + G.esc(nameOf(l.seat)) + " discarded " + tile(l.discard, "xs") + " " + tname(l.discard) + "</span>";
    o += "</div>";
    if (g.discards.length) o += '<div class="mdisc ampile">' + g.discards.map(function (d, i) { return tile(d.t, "xs" + (i === g.discards.length - 1 && g.last && g.last.discard ? " hot" : "")); }).join("") + "</div>";
    return o;
  }

  function targetsHTML() {
    if (!g.targets || !g.targets.length) return "";
    return '<div class="amtg"><span class="cap">YOUR CLOSEST HANDS</span>' + g.targets.map(function (t) {
      var need = t.need.slice();
      var row = t.tiles.map(function (x) { var k = need.indexOf(x), miss = k >= 0; if (miss) need.splice(k, 1); return tile(x, "xs" + (miss ? " dim" : "")); }).join("");
      return '<div class="amt"><div>' + lineHTML(t.line) + ' <span class="meta">' + (t.away ? t.away + " away" : "complete") + '</span></div><div class="mrow">' + row + "</div></div>";
    }).join("") + "</div>";
  }

  function cardHTML() {
    var o = '<div class="amcard"><span class="cap">THE CARD &middot; X exposed allowed, C concealed only &middot; colors are three different suits</span>', sec = null;
    card.forEach(function (c, i) {
      if (c[0] !== sec) { sec = c[0]; o += '<b class="amsec">' + G.esc(sec) + "</b>"; }
      o += '<div class="amline">' + lineHTML(i) + "</div>";
    });
    return o + '<p class="note">x, y, z, u, v: any number and the ones after it. F flower, N E W S winds, D the dragon of that suit (red with craks, green with bams, white with dots), 0 white dragon.</p></div>';
  }

  function myHTML(W) {
    if (you === null) return "";
    var hand = g.hand.slice(), drawn = g.drawn, mine = g.phase === "discard" && g.turn === you;
    var charl = g.phase === "charleston" && !g.picked[you];
    if (drawn) { var k = hand.indexOf(drawn); if (k >= 0) hand.splice(k, 1); }
    var tap = mine || charl;
    var o = '<div class="mhand" style="--mw:' + W + 'px">' + (g.exposed[you].length ? '<span class="mmelds">' + expHTML(g.exposed[you], "", you) + "</span>" : "") +
      hand.map(function (t, i) { return tile(t, (tap && !(charl && t === "J") ? "tap" : "") + (sel.indexOf("h" + i) >= 0 ? " up" : ""), ' data-k="h' + i + '"'); }).join("") +
      (drawn ? '<span class="mgap"></span>' + tile(drawn, (mine ? "tap" : "") + " new" + (sel.indexOf("d") >= 0 ? " up" : ""), ' data-k="d"') : "") + "</div>";
    var b = "";
    if (g.phase === "charleston") {
      var court = g.stage === "courtesy";
      if (charl) b = '<div class="mclaim"><span>' + (court ? "Courtesy pass: pick up to three tiles to swap with the player across (the smaller offer counts)." : "Charleston: pick three tiles to pass <b>" + g.stage + "</b>. Jokers can't be passed.") + "</span><div class=\"ramt\">" +
        '<button class="btn primary" data-mact="pass"' + ((court ? sel.length <= 3 : sel.length === 3) ? "" : " disabled") + ">" + (court ? (sel.length ? "Pass " + sel.length + " across" : "Pass nothing") : "Pass " + sel.length + " of 3 " + g.stage) + "</button></div></div>";
      else b = '<p class="note">Passed. Waiting for ' + g.waiting.map(nameOf).join(", ") + "&hellip;</p>";
    } else if (g.phase === "vote") {
      b = g.waiting.indexOf(you) >= 0 ? '<div class="mclaim"><span>First Charleston done. A second one (left, across, right) happens only if everyone wants it.</span><div class="ramt"><button class="btn primary" data-vote="1">Yes, again</button><button class="btn" data-vote="0">No, stop</button></div></div>'
        : '<p class="note">Waiting for ' + g.waiting.map(nameOf).join(", ") + "&hellip;</p>";
    } else if (g.claim_opts && g.claim_opts.length) {
      var c = g.claim;
      b = '<div class="mclaim"><span>' + G.esc(nameOf(c.from)) + " discarded " + tile(c.tile, "sm") + " " + tname(c.tile) + "</span><div class=\"ramt\">" +
        g.claim_opts.map(function (op) {
          if (op === "mahjong") return '<button class="btn small primary" data-claim="mahjong">Mahjong!</button>';
          var n = +op.split(":")[1];
          return '<button class="btn small" data-claim="' + op + '">Expose a ' + { 3: "pung", 4: "kong", 5: "quint" }[n] + "</button>";
        }).join("") + '<button class="btn small quiet" data-claim="pass">Pass</button></div></div>';
    } else if (mine) {
      var st = selected();
      b = '<div class="ramt">' + (g.can_mahjong ? '<button class="btn primary" data-mact="mahjong">Mahjong!</button>' : "") +
        '<button class="btn' + (g.can_mahjong ? "" : " primary") + '" data-mact="discard"' + (st ? "" : " disabled") + ">" + (st ? "Discard " + tname(st) : "Tap a tile, then tap it again") + "</button>" +
        g.swaps.map(function (x) { return '<button class="btn small" data-swap="' + x[0] + ":" + x[1] + '">Swap ' + tile(x[2], "xs") + " for " + (x[0] === you ? "your" : G.esc(nameOf(x[0])) + "'s") + " joker</button>"; }).join("") + "</div>";
    }
    return o + b + targetsHTML();
  }

  function summaryHTML() {
    var s = g.summary, o = '<div class="msum">';
    if (s.draw) o += "<b>Wall game: the wall ran out with no winner.</b>";
    else {
      o += "<b>" + G.esc(nameOf(s.winner)) + (s.winner === you ? " win" : " wins") + (s.self_drawn ? " (self-drawn)" : " on " + G.esc(nameOf(s.discarder)) + "'s discard") + "</b>" +
        '<div class="mhand small">' + expHTML(s.exposed, "sm") + s.hand.map(function (t) { return tile(t, "sm" + (t === s.tile ? " new" : "")); }).join("") + "</div>" +
        '<span class="sub">' + G.esc(s.section) + ": " + lineHTML(s.line) + (s.jokerless ? " &middot; jokerless, counts double" : "") + "</span>" +
        '<span class="sub">' + [0, 1, 2, 3].map(function (i) { return G.esc(nameOf(i)) + " " + (s.pay[i] > 0 ? "+" : "") + s.pay[i]; }).join(" &middot; ") + "</span>";
    }
    if (you !== null && g.ready.indexOf(you) < 0 && !g.result) o += '<button class="btn primary" data-mact="ready">Next hand</button>';
    return o + "</div>";
  }

  function draw() {
    var w = Math.max(320, L.width);
    var W = Math.max(28, Math.min(54, Math.floor((w - 40) / 15.5), L.landscape ? Math.floor((L.height - 290) / 1.35) : 99));
    el.style.setProperty("--mw", W + "px");
    var opps = [1, 2, 3].map(function (k) { return (me() + k) % 4; });
    el.innerHTML = '<div class="mopps">' + opps.map(oppHTML).join("") + "</div>" + centerHTML() + (g.phase === "summary" && g.summary ? summaryHTML() : "") + myHTML(W) +
      '<div class="ramt"><button class="btn small quiet" data-mact="card">' + (showCard ? "Hide the card" : "Show the card") + "</button></div>" + (showCard ? cardHTML() : "");
  }

  function send(a) { busy = true; sel = []; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }
  function tileAt(k) { var hand = g.hand.slice(), d = g.drawn; if (d) hand.splice(hand.indexOf(d), 1); return k === "d" ? d : hand[+k.slice(1)]; }
  function selected() { return sel.length ? tileAt(sel[sel.length - 1]) : null; }

  window.GAME_UI.amjong = {
    draws: false,
    fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#c0392b", "#2f6fc4", "#2e8b57", "#d4a017"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + WNAME[g.winds[i]] + "</span><span class=\"badge\">" + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="mz amz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var b = ev.target.closest("[data-claim],[data-mact],[data-swap],[data-vote]");
        if (b && b.getAttribute("data-mact") === "card") { showCard = !showCard; draw(); return; }
        if (busy || you === null) return;
        if (b) {
          if (b.disabled) return;
          if (b.hasAttribute("data-claim")) send({ type: "claim", choice: b.getAttribute("data-claim") });
          else if (b.hasAttribute("data-vote")) send({ type: "vote", yes: b.getAttribute("data-vote") === "1" });
          else if (b.hasAttribute("data-swap")) { var p = b.getAttribute("data-swap").split(":"); send({ type: "swap", owner: +p[0], index: +p[1] }); }
          else {
            var k = b.getAttribute("data-mact");
            if (k === "discard") send({ type: "discard", tile: selected() });
            else if (k === "pass") send({ type: "pass", tiles: sel.map(tileAt) });
            else send({ type: k });
          }
          return;
        }
        var t = ev.target.closest(".mhand .mjt.tap");
        if (!t) return;
        var kk = t.getAttribute("data-k"), i = sel.indexOf(kk);
        if (g.phase === "charleston") {
          if (i >= 0) sel.splice(i, 1); else if (sel.length < 3) sel.push(kk);
          draw();
        } else if (i >= 0) send({ type: "discard", tile: selected() });
        else { sel = [kk]; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.stage + "|" + view.turn + "|" + (view.hand || []).join();
      if (k !== key) sel = [];
      key = k;
      g = view; you = seat; L = layout; room = rm;
      card = view.card;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "charleston") return seat !== null && v.waiting.indexOf(seat) >= 0 ? { text: v.stage === "courtesy" ? "Courtesy pass" : "Charleston: pass " + v.stage, you: true, sub: "Tap tiles to choose them, then press Pass." } : { text: "Charleston", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      if (v.phase === "vote") return { text: "Second Charleston?", you: seat !== null && v.waiting.indexOf(seat) >= 0, sub: "Everyone must agree." };
      if (v.phase === "summary") return seat !== null && v.ready.indexOf(seat) < 0 ? { text: "Hand " + v.hand_no + " over", you: true, sub: "Press Next hand when you're ready." } : { text: "Hand " + v.hand_no + " over", sub: "Waiting for the others" };
      if (v.phase === "claim") return seat !== null && v.claim_opts && v.claim_opts.length ? { text: "Call it?", you: true, sub: "That discard fits a hand on the card." } : { text: "Waiting for calls", sub: v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.can_mahjong ? "You have Mahjong!" : "Discard a tile." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Hand " + v.hand_no + " of " + v.hands };
    },
    info: function () { return ""; }
  };
})();
