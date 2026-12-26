/* Dominoes table: the line of play in the middle (left end first), your tiles below. Tap a tile to play it;
   if it fits both ends you choose which. The Pi checks every play (rules/dominoes.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, sel = null, busy = false;
  var P = { 0: [], 1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8] };
  function half(n) {
    var o = "";
    for (var k = 0; k < 9; k++) o += '<i class="' + (P[n].indexOf(k) >= 0 ? "on" : "") + '"></i>';
    return '<span class="dh">' + o + "</span>";
  }
  function dom(a, b, cls, attrs) {
    return '<span class="dom' + (a === b ? " dbl" : "") + (cls ? " " + cls : "") + '"' + (attrs || "") + ">" + half(a) + half(b) + "</span>";
  }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Player " + (s + 1); }
  function key(t) { return t[0] + "-" + t[1]; }
  function optsFor(t) { return (g.opts || []).filter(function (o) { return key(o[0]) === key(t); }); }

  function draw() {
    var o = '<div class="dtop">' + g.counts.map(function (c, s) {
      if (s === you) return "";
      var backs = ""; for (var k = 0; k < c; k++) backs += '<span class="dom back xs"></span>';
      return '<div class="dopp' + (g.turn === s ? " cur" : "") + '"><b>' + G.esc(nameOf(s)) + '</b> <span class="meta">' + g.scores[s] + " pts &middot; " + c + " tiles</span><div>" + backs + "</div></div>";
    }).join("") + "</div>";
    o += '<div class="dmeta meta">Hand ' + g.round + " &middot; " + g.bone + " in the boneyard &middot; first to " + g.target + "</div>";
    var last = g.last && g.last.tile ? key(g.last.tile) : null;
    o += '<div class="dline">' + (g.line.length ? g.line.map(function (t, i) {
      var isLast = last && key([Math.min(t[0], t[1]), Math.max(t[0], t[1])]) === last && (g.last.end === "L" ? i === 0 : i === g.line.length - 1);
      return dom(t[0], t[1], isLast ? "hot" : "");
    }).join("") : '<span class="note">No tiles down yet.</span>') + "</div>";
    if (g.last && (g.last.drew || g.last.passed)) o += '<div class="meta" style="text-align:center">' + G.esc(nameOf(g.last.seat)) + (g.last.drew ? " drew from the boneyard." : " passed.") + "</div>";
    if (g.phase === "summary" && g.summary) {
      var s = g.summary;
      o += '<div class="msum"><b>' + (s.winner === null ? "Blocked, and a tie for lowest: no score this hand." : G.esc(nameOf(s.winner)) + (s.blocked ? " had the lowest hand (blocked)" : " went out") + " and scores " + s.gain[s.winner] + ".") + "</b>" +
        '<span class="sub">' + s.left.map(function (p, i) { return G.esc(nameOf(i)) + ": " + p + " pips left"; }).join(" &middot; ") + "</span>" +
        (you !== null && g.ready.indexOf(you) < 0 && !g.result ? '<button class="btn primary" data-dact="ready">Next hand</button>' : "") + "</div>";
    }
    if (you !== null && g.hand) {
      var mine = g.turn === you && g.phase === "play";
      o += '<div class="dhand">' + g.hand.map(function (t) {
        var can = optsFor(t).length > 0;
        return dom(t[0], t[1], (mine && can ? "tap" : mine ? "dim" : "") + (sel && key(sel) === key(t) ? " up" : ""), ' data-t="' + key(t) + '"');
      }).join("") + "</div>";
      var b = "";
      if (sel && mine) {
        var os = optsFor(sel);
        b += os.map(function (x) { return '<button class="btn primary small" data-end="' + x[1] + '">' + (g.line.length ? (x[1] === "L" ? "Left end" : "Right end") + " (" + (x[1] === "L" ? g.ends[0] : g.ends[1]) + ")" : "Play it") + "</button>"; }).join("");
      }
      if (g.can_draw) b += '<button class="btn primary" data-dact="draw">Draw from the boneyard</button>';
      if (g.can_pass) b += '<button class="btn primary" data-dact="pass">Pass (nothing to play)</button>';
      if (b) o += '<div class="ramt">' + b + "</div>";
    }
    el.innerHTML = o;
  }
  function send(a) { busy = true; sel = null; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }

  window.GAME_UI.dominoes = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#d9a646", "#6db3d9", "#90b56f", "#e2654f"][i] + '"></span>'; },
    seatExtra: function (i) { return g ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="dz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null || !g) return;
        var b = ev.target.closest("[data-dact],[data-end]");
        if (b) {
          if (b.hasAttribute("data-end")) send({ type: "play", tile: sel, end: b.getAttribute("data-end") });
          else send({ type: b.getAttribute("data-dact") });
          return;
        }
        var t = ev.target.closest(".dhand .dom.tap");
        if (!t) return;
        var k = t.getAttribute("data-t").split("-").map(Number), os = optsFor(k);
        if (os.length === 1) send({ type: "play", tile: k, end: os[0][1] });
        else { sel = k; draw(); }
      });
    },
    update: function (view, seat, px, L, rm) { g = view; you = seat; room = rm; el.style.setProperty("--dw", Math.max(22, Math.min(40, Math.floor(L.width / 22))) + "px"); draw(); },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "summary") return seat !== null && v.ready.indexOf(seat) < 0 ? { text: "Hand over", you: true, sub: "Press Next hand when you're ready." } : { text: "Hand over", sub: "Waiting for the others" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.can_draw ? "No tile fits: draw one." : v.can_pass ? "No tile fits and the boneyard is empty." : "Tap a tile that matches an end." };
      return { text: nameOf(v.turn) + "'s turn", sub: "Ends: " + (v.ends ? v.ends[0] + " and " + v.ends[1] : "none yet") };
    },
    info: function () { return ""; }
  };
})();
