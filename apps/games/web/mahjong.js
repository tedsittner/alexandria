/* Mahjong table: your hand along the bottom, the other three players above with their open sets and
   discards. The Pi deals, checks every claim and scores the hands (rules/mahjong.py). */
(function () {
  var SUIT = { m: ["萬", "#c0392b", "crak"], p: ["●", "#2f6fc4", "dot"], s: ["竹", "#2e8b57", "bam"] };
  var HON = { wE: ["東", "E"], wS: ["南", "S"], wW: ["西", "W"], wN: ["北", "N"], dR: ["中", "red"], dG: ["發", "green"], dW: ["", "white"] };
  var WNAME = { wE: "East", wS: "South", wW: "West", wN: "North" };
  var el, ctx, g = null, you = null, room = null, L = null, sel = null, key = "", busy = false;

  function me() { return you === null ? 0 : you; }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Seat " + (s + 1); }
  function tname(t) {
    if (SUIT[t.charAt(0)]) return t.charAt(1) + " " + SUIT[t.charAt(0)][2];
    return { wE: "East wind", wS: "South wind", wW: "West wind", wN: "North wind", dR: "Red dragon", dG: "Green dragon", dW: "White dragon" }[t];
  }
  var MJCODE = { wE: "z1", wS: "z2", wW: "z3", wN: "z4", dW: "z5", dG: "z6", dR: "z7" };
  function tile(t, cls, attrs) { return window.MJ.tile(MJCODE[t] || t, cls, ' data-t="' + t + '"' + (attrs || "")); }
  function back(cls) { return '<span class="mt back' + (cls ? " " + cls : "") + '"></span>'; }
  function meldsHTML(ms, cls) {
    return ms.map(function (m) { return '<span class="mmeld">' + m.t.map(function (t, i) { return m.k === "ckong" && (i === 0 || i === 3) ? back(cls) : tile(t, cls); }).join("") + "</span>"; }).join("");
  }

  function oppHTML(s) {
    var backs = "";
    for (var k = 0; k < Math.min(g.counts[s], 14); k++) backs += back("xs");
    var last = g.last && g.last.discard && g.last.seat === s;
    var disc = g.discards[s].map(function (t, i) { return tile(t, "xs" + (last && i === g.discards[s].length - 1 ? " hot" : "")); }).join("");
    return '<div class="mopp' + (g.turn === s ? " cur" : "") + '"><div class="mhead"><b>' + G.esc(nameOf(s)) + '</b><span class="badge">' + WNAME[g.winds[s]] + (s === g.dealer ? " &middot; DEALER" : "") +
      '</span><span class="meta">' + g.scores[s] + ' pts</span></div><div class="mrow">' + backs + '</div><div class="mrow">' + meldsHTML(g.melds[s], "sm") + '</div><div class="mdisc">' + disc + "</div></div>";
  }

  function centerHTML() {
    var o = '<div class="mcenter"><span class="meta">Hand ' + g.hand_no + " of " + g.hands + " &middot; " + g.wall + " tiles in the wall</span>";
    var l = g.last;
    if (l && l.claimed) o += "<span>" + G.esc(nameOf(l.seat)) + " claimed a <b>" + l.claimed + "</b> with " + tile(l.tile, "xs") + "</span>";
    else if (l && l.discard) o += "<span>" + G.esc(nameOf(l.seat)) + " discarded " + tile(l.discard, "xs") + " " + tname(l.discard) + "</span>";
    return o + "</div>";
  }

  function myHTML(W) {
    if (you === null) return "";
    var o = "";
    var myDisc = g.discards[you].map(function (t) { return tile(t, "xs"); }).join("");
    if (myDisc) o += '<div class="mdisc mine"><span class="cap">YOUR DISCARDS</span>' + myDisc + "</div>";
    var hand = g.hand.slice(), drawn = g.drawn, mine = g.phase === "discard" && g.turn === you;
    if (drawn) { var k = hand.indexOf(drawn); if (k >= 0) hand.splice(k, 1); }
    o += '<div class="mhand" style="--mw:' + W + 'px">' + (g.melds[you].length ? '<span class="mmelds">' + meldsHTML(g.melds[you], "") + "</span>" : "") +
      hand.map(function (t, i) { return tile(t, (mine ? "tap" : "") + (sel === "h" + i ? " up" : ""), ' data-k="h' + i + '"'); }).join("") +
      (drawn ? '<span class="mgap"></span>' + tile(drawn, (mine ? "tap" : "") + " new" + (sel === "d" ? " up" : ""), ' data-k="d"') : "") + "</div>";
    var b = "";
    if (g.claim_opts && g.claim_opts.length) {
      var c = g.claim;
      b = '<div class="mclaim"><span>' + G.esc(nameOf(c.from)) + " discarded " + tile(c.tile, "sm") + " " + tname(c.tile) + "</span><div class=\"ramt\">" +
        g.claim_opts.map(function (op) {
          var k = op.split(":")[0];
          if (k === "chow") { var f = op.split(":")[1], seq = [0, 1, 2].map(function (i) { return f.charAt(0) + (+f.charAt(1) + i); }); return '<button class="btn small" data-claim="' + op + '">Chow ' + seq.map(function (t) { return tile(t, "xs"); }).join("") + "</button>"; }
          return '<button class="btn small' + (k === "win" ? " primary" : "") + '" data-claim="' + op + '">' + { win: "Win!", pung: "Pung", kong: "Kong" }[k] + "</button>";
        }).join("") + '<button class="btn small quiet" data-claim="pass">Pass</button></div></div>';
    } else if (mine) {
      var selTile = sel === "d" ? drawn : sel ? hand[+sel.slice(1)] : null;
      b = '<div class="ramt">' + (g.can_tsumo ? '<button class="btn primary" data-mact="tsumo">Win! (self-drawn)</button>' : "") +
        '<button class="btn' + (g.can_tsumo ? "" : " primary") + '" data-mact="discard"' + (selTile ? "" : " disabled") + ">" + (selTile ? "Discard " + tname(selTile) : "Tap a tile, then tap it again") + "</button>" +
        g.kongs.map(function (t) { return '<button class="btn small" data-kong="' + t + '">Kong ' + tile(t, "xs") + "</button>"; }).join("") + "</div>";
    }
    return o + b;
  }

  function summaryHTML() {
    var s = g.summary, o = '<div class="msum">';
    if (s.draw) o += "<b>The wall ran out: this hand is a draw.</b>";
    else {
      o += "<b>" + G.esc(nameOf(s.winner)) + (s.winner === you ? " win" : " wins") + (s.self_drawn ? " (self-drawn)" : " on " + G.esc(nameOf(s.discarder)) + "'s discard") + "</b>" +
        '<div class="mhand small">' + meldsHTML(s.melds, "sm") + s.hand.map(function (t) { return tile(t, "sm" + (t === s.tile ? " new" : "")); }).join("") + "</div>" +
        '<span class="sub">' + (s.lines.length ? s.lines.map(function (l) { return G.esc(l[0]) + " " + l[1]; }).join(" &middot; ") : "No faan (a chicken hand)") + " = " + s.faan + " faan &rarr; " + s.value + " points</span>" +
        '<span class="sub">' + [0, 1, 2, 3].map(function (i) { return G.esc(nameOf(i)) + " " + (s.pay[i] > 0 ? "+" : "") + s.pay[i]; }).join(" &middot; ") + "</span>";
    }
    if (you !== null && g.ready.indexOf(you) < 0 && !g.result) o += '<button class="btn primary" data-mact="ready">Next hand</button>';
    return o + "</div>";
  }

  function draw() {
    var w = Math.max(320, L.width);
    var W = Math.max(30, Math.min(58, Math.floor((w - 40) / 15.5), L.landscape ? Math.floor((L.height - 250) / 1.35) : 99));
    el.style.setProperty("--mw", W + "px");
    var opps = [1, 2, 3].map(function (k) { return (me() + k) % 4; });
    el.innerHTML = '<div class="mopps">' + opps.map(oppHTML).join("") + "</div>" + centerHTML() + (g.phase === "summary" && g.summary ? summaryHTML() : "") + myHTML(W);
  }

  function send(a) { busy = true; sel = null; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }
  function selected() { var hand = g.hand.slice(), d = g.drawn; if (d) hand.splice(hand.indexOf(d), 1); return sel === "d" ? d : sel ? hand[+sel.slice(1)] : null; }

  window.GAME_UI.mahjong = {
    draws: false,
    fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#c0392b", "#2f6fc4", "#2e8b57", "#d4a017"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + WNAME[g.winds[i]] + "</span><span class=\"badge\">" + g.scores[i] + " PTS</span></span>" : ""; },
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
          else { var k = b.getAttribute("data-mact"); if (k === "discard") send({ type: "discard", tile: selected() }); else send({ type: k }); }
          return;
        }
        var t = ev.target.closest(".mhand .mjt.tap");
        if (!t) return;
        var kk = t.getAttribute("data-k");
        if (sel === kk) send({ type: "discard", tile: selected() });
        else { sel = kk; draw(); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.turn + "|" + (view.hand || []).join();
      if (k !== key) sel = null;
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "summary") return seat !== null && v.ready.indexOf(seat) < 0 ? { text: "Hand " + v.hand_no + " over", you: true, sub: "Press Next hand when you're ready." } : { text: "Hand " + v.hand_no + " over", sub: "Waiting for the others" };
      if (v.phase === "claim") return seat !== null && v.claim_opts && v.claim_opts.length ? { text: "Claim it?", you: true, sub: "You can use that discard." } : { text: "Waiting for claims", sub: v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.can_tsumo ? "You have a winning hand!" : "Discard a tile." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Hand " + v.hand_no + " of " + v.hands };
    },
    info: function () { return ""; }
  };
})();
