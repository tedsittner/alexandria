/* Riichi mahjong table: your hand along the bottom, the other three players above with their open sets and
   discards (a riichi discard is marked). Dora indicators and the riichi sticks are in the middle. The Pi deals,
   checks every claim, yaku and furiten, and scores in han and fu (rules/riichi.py). */
(function () {
  var WNAME = { wE: "East", wS: "South", wW: "West", wN: "North" };
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, key = "", busy = false, wantRiichi = false;

  function me() { return you === null ? 0 : you; }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Seat " + (s + 1); }
  var MJCODE = { wE: "z1", wS: "z2", wW: "z3", wN: "z4", dW: "z5", dG: "z6", dR: "z7" };
  function code(t) { return MJCODE[t] || t; }
  function tname(t) { return window.MJ.name(code(t)); }
  function tile(t, cls, attrs) { return window.MJ.tile(code(t), cls, ' data-t="' + t + '"' + (attrs || "")); }
  function back(cls) { return '<span class="mt back' + (cls ? " " + cls : "") + '"></span>'; }
  function meldsHTML(ms, cls) {
    return ms.map(function (m) { return '<span class="mmeld">' + m.t.map(function (t, i) { return m.k === "ckong" && (i === 0 || i === 3) ? back(cls) : tile(t, cls); }).join("") + "</span>"; }).join("");
  }
  function discHTML(s, cls) {
    var last = g.last && g.last.discard && g.last.seat === s;
    return g.discards[s].map(function (t, i) { return tile(t, cls + (g.riichi[s] === i ? " rch" : "") + (last && i === g.discards[s].length - 1 ? " hot" : "")); }).join("");
  }
  function pts(n) { return n.toLocaleString("en-US"); }

  function oppHTML(s) {
    var backs = "";
    for (var k = 0; k < Math.min(g.counts[s], 14); k++) backs += back("xs");
    return '<div class="mopp' + (g.turn === s ? " cur" : "") + '"><div class="mhead"><b>' + G.esc(nameOf(s)) + '</b><span class="badge">' + WNAME[g.winds[s]] + (s === g.dealer ? " &middot; DEALER" : "") +
      "</span>" + (g.riichi[s] !== null ? '<span class="badge rchbadge">RIICHI</span>' : "") + '<span class="meta">' + pts(g.scores[s]) + '</span></div><div class="mrow">' + backs +
      '</div><div class="mrow">' + meldsHTML(g.melds[s], "sm") + '</div><div class="mdisc">' + discHTML(s, "xs") + "</div></div>";
  }

  function centerHTML() {
    var o = '<div class="mcenter"><span class="meta">East ' + g.deals + (g.honba ? " &middot; " + g.honba + " repeat" + (g.honba > 1 ? "s" : "") : "") + " &middot; " + g.wall + " tiles left</span>" +
      '<span class="rdora">Dora indicator' + (g.indicators.length > 1 ? "s" : "") + " " + g.indicators.map(function (t) { return tile(t, "xs"); }).join("") +
      ' &rarr; dora ' + g.dora.map(function (t) { return tile(t, "xs"); }).join("") + "</span>" +
      (g.pot ? '<span class="meta">Riichi sticks on the table: ' + pts(g.pot) + "</span>" : "");
    var l = g.last;
    if (l && l.claimed) o += "<span>" + G.esc(nameOf(l.seat)) + " called <b>" + { pung: "pon", kong: "kan", chow: "chi" }[l.claimed] + "</b> with " + tile(l.tile, "xs") + "</span>";
    else if (l && l.discard) o += "<span>" + G.esc(nameOf(l.seat)) + (l.riichi ? " declared <b>riichi</b> and" : "") + " discarded " + tile(l.discard, "xs") + " " + tname(l.discard) + "</span>";
    return o + "</div>";
  }

  function myHTML(W) {
    if (you === null) return "";
    var o = "";
    if (g.discards[you].length) o += '<div class="mdisc mine"><span class="cap">YOUR DISCARDS</span>' + discHTML(you, "xs") + "</div>";
    var hand = g.hand.slice(), drawn = g.drawn, mine = g.phase === "discard" && g.turn === you, inR = g.riichi[you] !== null;
    if (drawn) { var k = hand.indexOf(drawn); if (k >= 0) hand.splice(k, 1); }
    var can = function (t) { return mine && !inR && (!wantRiichi || g.riichi_ok.indexOf(t) >= 0); };
    o += '<div class="mhand" style="--mw:' + W + 'px">' + (g.melds[you].length ? '<span class="mmelds">' + meldsHTML(g.melds[you], "") + "</span>" : "") +
      hand.map(function (t, i) { return tile(t, (can(t) ? "tap" : mine && wantRiichi ? "dim" : "") + (sel === "h" + i ? " up" : ""), ' data-k="h' + i + '"'); }).join("") +
      (drawn ? '<span class="mgap"></span>' + tile(drawn, (mine && (!wantRiichi || g.riichi_ok.indexOf(drawn) >= 0) ? "tap" : "") + " new" + (sel === "d" ? " up" : ""), ' data-k="d"') : "") + "</div>";
    if (g.waits && g.waits.length) o += '<p class="sub">' + (inR ? "In riichi. " : "Ready! ") + "Waiting on " + g.waits.map(function (t) { return tile(t, "xs"); }).join("") +
      (g.furiten ? ' <b class="bad">Furiten:</b> you can only win by drawing it' : "") + "</p>";
    var b = "";
    if (g.claim_opts && g.claim_opts.length) {
      var c = g.claim;
      b = '<div class="mclaim"><span>' + G.esc(nameOf(c.from)) + " discarded " + tile(c.tile, "sm") + " " + tname(c.tile) + "</span><div class=\"ramt\">" +
        g.claim_opts.map(function (op) {
          var k = op.split(":")[0];
          if (k === "chow") { var f = op.split(":")[1], seq = [0, 1, 2].map(function (i) { return f.charAt(0) + (+f.charAt(1) + i); }); return '<button class="btn small" data-claim="' + op + '">Chi ' + seq.map(function (t) { return tile(t, "xs"); }).join("") + "</button>"; }
          return '<button class="btn small' + (k === "win" ? " primary" : "") + '" data-claim="' + op + '">' + { win: "Ron!", pung: "Pon", kong: "Kan" }[k] + "</button>";
        }).join("") + '<button class="btn small quiet" data-claim="pass">Pass</button></div></div>';
    } else if (mine) {
      var selTile = selected();
      if (inR) b = '<div class="ramt">' + (g.can_tsumo ? '<button class="btn primary" data-mact="tsumo">Tsumo! (win)</button>' : "") +
        '<button class="btn' + (g.can_tsumo ? "" : " primary") + '" data-mact="discard">Discard ' + tname(drawn) + "</button>" +
        g.kongs.map(function (t) { return '<button class="btn small" data-kong="' + t + '">Kan ' + tile(t, "xs") + "</button>"; }).join("") + "</div>";
      else if (wantRiichi) b = '<div class="ramt"><button class="btn primary" data-mact="riichi"' + (selTile && g.riichi_ok.indexOf(selTile) >= 0 ? "" : " disabled") + ">" +
        (selTile && g.riichi_ok.indexOf(selTile) >= 0 ? "Riichi: discard " + tname(selTile) : "Tap the tile to discard") + '</button><button class="btn quiet" data-mact="unriichi">Cancel riichi</button></div>' +
        '<p class="note">Riichi costs 1,000 points. After it you must discard every tile you draw unless it wins.</p>';
      else b = '<div class="ramt">' + (g.can_tsumo ? '<button class="btn primary" data-mact="tsumo">Tsumo! (win)</button>' : "") +
        '<button class="btn' + (g.can_tsumo ? "" : " primary") + '" data-mact="discard"' + (selTile ? "" : " disabled") + ">" + (selTile ? "Discard " + tname(selTile) : "Tap a tile, then tap it again") + "</button>" +
        (g.riichi_ok.length ? '<button class="btn" data-mact="wantriichi">Riichi&hellip;</button>' : "") +
        g.kongs.map(function (t) { return '<button class="btn small" data-kong="' + t + '">Kan ' + tile(t, "xs") + "</button>"; }).join("") + "</div>" +
        (g.no_yaku ? '<p class="note">Your hand is complete but has no yaku, so it can\'t win. Riichi or a yaku is needed.</p>' : "");
    }
    return o + b;
  }

  function summaryHTML() {
    var s = g.summary, o = '<div class="msum">';
    if (s.draw) o += "<b>The wall ran out: no winner this hand.</b><span class=\"sub\">" + (s.tenpai.length ? "Ready hands: " + s.tenpai.map(nameOf).map(G.esc).join(", ") : "Nobody was ready.") + "</span>";
    else {
      o += "<b>" + G.esc(nameOf(s.winner)) + (s.winner === you ? " win" : " wins") + (s.self_drawn ? " by tsumo (self-drawn)" : " by ron on " + G.esc(nameOf(s.discarder)) + "'s discard") + "</b>" +
        '<div class="mhand small">' + meldsHTML(s.melds, "sm") + s.hand.map(function (t) { return tile(t, "sm" + (t === s.tile ? " new" : "")); }).join("") + "</div>" +
        (s.ura && s.ura.length ? '<span class="sub">Ura dora indicator ' + s.ura.map(function (t) { return tile(t, "xs"); }).join("") + "</span>" : "") +
        '<span class="sub">' + s.yaku.map(function (l) { return G.esc(l[0]) + " " + l[1]; }).join(" &middot; ") + "</span>" +
        '<span class="sub"><b>' + (s.limit === "Yakuman" ? "Yakuman" : s.han + " han" + (s.fu ? " " + s.fu + " fu" : "") + (s.limit ? " (" + s.limit + ")" : "")) + "</b></span>";
    }
    o += '<span class="sub">' + [0, 1, 2, 3].map(function (i) { return G.esc(nameOf(i)) + " " + (s.pay[i] > 0 ? "+" : "") + pts(s.pay[i]); }).join(" &middot; ") + "</span>";
    if (you !== null && g.ready.indexOf(you) < 0 && !g.result) o += '<button class="btn primary" data-mact="ready">Next hand</button>';
    return o + "</div>";
  }

  function draw() {
    var w = Math.max(320, L.width);
    var W = Math.max(30, Math.min(58, Math.floor((w - 40) / 15.5), L.landscape ? Math.floor((L.height - 270) / 1.35) : 99));
    el.style.setProperty("--mw", W + "px");
    var opps = [1, 2, 3].map(function (k) { return (me() + k) % 4; });
    el.innerHTML = '<div class="mopps">' + opps.map(oppHTML).join("") + "</div>" + centerHTML() + (g.phase === "summary" && g.summary ? summaryHTML() : "") + myHTML(W);
  }

  function send(a) { busy = true; sel = null; wantRiichi = false; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }
  function selected() { var hand = g.hand.slice(), d = g.drawn; if (d) hand.splice(hand.indexOf(d), 1); return sel === "d" ? d : sel ? hand[+sel.slice(1)] : null; }

  window.GAME_UI.riichi = {
    draws: false,
    fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#c0392b", "#2f6fc4", "#2e8b57", "#d4a017"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + WNAME[g.winds[i]] + "</span><span class=\"badge\">" + pts(g.scores[i]) + "</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="mz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var b = ev.target.closest("[data-claim],[data-mact],[data-kong]");
        if (b) {
          if (b.disabled) return;
          if (b.hasAttribute("data-claim")) send({ type: "claim", choice: b.getAttribute("data-claim") });
          else if (b.hasAttribute("data-kong")) send({ type: "kong", tile: b.getAttribute("data-kong") });
          else {
            var k = b.getAttribute("data-mact");
            if (k === "wantriichi") { wantRiichi = true; sel = null; draw(); }
            else if (k === "unriichi") { wantRiichi = false; draw(); }
            else if (k === "discard") send({ type: "discard", tile: g.riichi[you] !== null ? g.drawn : selected() });
            else if (k === "riichi") send({ type: "riichi", tile: selected() });
            else send({ type: k });
          }
          return;
        }
        var t = ev.target.closest(".mhand .mjt.tap");
        if (!t) return;
        var kk = t.getAttribute("data-k");
        if (sel === kk) send({ type: wantRiichi ? "riichi" : "discard", tile: selected() });
        else { sel = kk; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.turn + "|" + (view.hand || []).join();
      if (k !== key) { sel = null; wantRiichi = false; }
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "summary") return seat !== null && v.ready.indexOf(seat) < 0 ? { text: "Hand over", you: true, sub: "Press Next hand when you're ready." } : { text: "Hand over", sub: "Waiting for the others" };
      if (v.phase === "claim") return seat !== null && v.claim_opts && v.claim_opts.length ? { text: "Call it?", you: true, sub: "You can use that discard." } : { text: "Waiting for calls", sub: v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.can_tsumo ? "You can win!" : v.riichi[seat] !== null ? "In riichi: discard the tile you drew." : "Discard a tile." };
      return { text: nameOf(v.turn) + "'s turn", sub: "East " + v.deals + " of 4" };
    },
    info: function () { return '<span class="counts">Starts at 25,000 each. One East round.</span>'; }
  };
})();
