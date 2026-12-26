/* Liar's Dice table. Only your own dice are sent to this tablet until someone calls (rules/liars.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, qty = 1, face = 2, key = "", busy = false;
  var COLORS = ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"];

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function last() { return g.bids.length ? g.bids[g.bids.length - 1].bid : null; }
  function beats(n, o) {
    if (!o) return true;
    if (n[1] === 1 && o[1] !== 1) return n[0] >= Math.ceil(o[0] / 2);
    if (o[1] === 1 && n[1] !== 1) return n[0] >= o[0] * 2 + 1;
    return n[0] > o[0] || (n[0] === o[0] && n[1] > o[1]);
  }
  function minQty(f) { for (var q = 1; q <= g.total; q++) if (beats([q, f], last())) return q; return null; }
  function bidText(b) { return b[0] + " &times; " + G.die(b[1], -1, " small"); }
  function myTurn() { return you !== null && g.phase === "bid" && g.turn === you; }

  function playersHTML() {
    return '<div class="lplayers">' + range(g.n).map(function (s) {
      var lb = null;
      for (var i = g.bids.length - 1; i >= 0; i--) if (g.bids[i].seat === s) { lb = g.bids[i].bid; break; }
      var cups = "";
      for (var k = 0; k < g.counts[s]; k++) cups += '<span class="cup"></span>';
      return '<div class="lpl' + (g.turn === s && g.phase === "bid" ? " cur" : "") + (g.counts[s] ? "" : " out") + '"><span class="n"><span class="dotc" style="background:' + COLORS[s] + '"></span>' +
        G.esc(nameOf(s)) + '</span><span class="cups">' + (cups || "out") + '</span><span class="lb">' + (lb ? "bid " + bidText(lb) : "&nbsp;") + "</span></div>";
    }).join("") + "</div>";
  }
  function range(n) { var a = []; for (var i = 0; i < n; i++) a.push(i); return a; }

  function centreHTML() {
    if (g.phase === "reveal" && g.reveal) {
      var r = g.reveal, f = r.bid[1];
      var rows = range(g.n).map(function (s) {
        var ds = r.dice[s] || [];
        if (!ds.length) return "";
        return '<div class="rrow"><span class="n">' + G.esc(nameOf(s)) + "</span>" + ds.map(function (d) { return G.die(d, -1, (d === f || (d === 1 && f !== 1)) ? " match" : " miss"); }).join("") + "</div>";
      }).join("");
      var right = r.actual >= r.bid[0];
      return '<div class="lreveal"><p class="big">' + G.esc(nameOf(r.caller)) + ' called <b>Liar!</b> on ' + G.esc(nameOf(r.bidder)) + "'s " + bidText(r.bid) + "</p>" + rows +
        '<p class="verdict">There ' + (r.actual === 1 ? "was " : "were ") + "<b>" + r.actual + "</b>. " + (right ? "The bid was good" : "The bid was a bluff") + ": <b>" +
        G.esc(nameOf(r.loser)) + "</b> " + (r.loser === you ? "lose" : "loses") + " a die" + (r.out ? " and " + (r.loser === you ? "are" : "is") + " out" : "") + ".</p>" +
        (you !== null && g.waiting.indexOf(you) >= 0 && !g.result ? '<button class="btn primary" data-lact="ready">Next round</button>' : "") + "</div>";
    }
    var lb = last(), lbid = g.bids.length ? g.bids[g.bids.length - 1] : null;
    var o = '<div class="lbid">' + (lbid ? '<span class="cap">CURRENT BID</span><span class="cb">' + bidText(lb) + '</span><span class="sub">by ' + G.esc(nameOf(lbid.seat)) +
      " &middot; " + g.total + " dice in play</span>" : '<span class="cap">NO BID YET</span><span class="sub">' + g.total + " dice in play. Ones are wild.</span>") + "</div>";
    if (you !== null && g.mine && g.mine.length) o += '<div class="lmine"><span class="cap">YOUR DICE</span><div>' + g.mine.map(function (d) { return G.die(d, -1, ""); }).join("") + "</div></div>";
    if (myTurn()) {
      var faces = "";
      for (var f = 1; f <= 6; f++) {
        var ok = beats([qty, f], lb);
        faces += '<button class="lface' + (f === face ? " on" : "") + (ok ? "" : " no") + '" data-face="' + f + '">' + G.die(f, -1, " small") + "</button>";
      }
      var good = beats([qty, face], lb);
      o += '<div class="lctl"><div class="qty"><button class="btn" data-q="-1">&minus;</button><span class="qn">' + qty + '</span><button class="btn" data-q="1">+</button></div>' +
        '<div class="faces">' + faces + "</div>" +
        '<div class="lbtns"><button class="btn primary" data-lact="bid"' + (good ? "" : " disabled") + ">Bid " + bidText([qty, face]) + "</button>" +
        (lb ? '<button class="btn danger" data-lact="call">Liar!</button>' : "") + "</div></div>";
    }
    return o;
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 760 : 640));
    el.style.width = w + "px";
    el.style.setProperty("--d", Math.max(40, Math.min(56, Math.floor((w - 60) / 6))) + "px");
    el.innerHTML = playersHTML() + centreHTML();
  }

  window.GAME_UI.liars = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + COLORS[i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.counts[i] + " DICE</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="lz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var t = ev.target.closest("[data-q],[data-face],[data-lact]");
        if (!t || t.disabled) return;
        if (t.hasAttribute("data-q")) { qty = Math.max(1, Math.min(g.total, qty + +t.getAttribute("data-q"))); draw(); return; }
        if (t.hasAttribute("data-face")) {
          face = +t.getAttribute("data-face");
          if (!beats([qty, face], last())) qty = minQty(face) || qty;
          draw(); return;
        }
        var k = t.getAttribute("data-lact"), a = k === "bid" ? { type: "bid", qty: qty, face: face } : { type: k };
        busy = true;
        ctx.send(a).then(function () { busy = false; }, function () { busy = false; });
      });
    },
    update: function (view, seat, px, layout, rm) {
      g = view; you = seat; L = layout; room = rm;
      var k = view.round + "|" + view.bids.length + "|" + view.phase;
      if (k !== key && view.phase === "bid") {
        // start the controls on the smallest raise of the face you hold most of
        var best = 2, cnt = {};
        (view.mine || []).forEach(function (d) { if (d !== 1) cnt[d] = (cnt[d] || 0) + 1; });
        Object.keys(cnt).forEach(function (f) { if (cnt[f] > (cnt[best] || 0)) best = +f; });
        face = best; qty = minQty(face) || 1;
      }
      key = k;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "reveal") return { text: "Dice revealed", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.bids.length ? "Raise the bid or call Liar!" : "Make the first bid." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Round " + v.round };
    },
    info: function () { return '<span class="counts">Ones are wild (except in bids on ones). A raise: more dice, or the same number on a higher face.</span>'; }
  };
})();
