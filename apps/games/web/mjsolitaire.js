/* Mahjong Solitaire: the turtle drawn as stacked tiles. Tap two matching free tiles to remove them. The Pi
   checks each pair and keeps the deal solvable (rules/mjsolitaire.py). */
(function () {
  var el, ctx, g = null, L = null, sel = null, hint = null, msg = "", busy = false;

  function draw() {
    var land = L.landscape, W = L.width;
    // 15 columns across, 8 rows down, plus room for the stacking offset
    var tw = Math.floor(Math.min((W - 30) / 15.4, (L.height - (land ? 60 : 120)) / (8 * 1.3 + 0.6)));
    tw = Math.max(22, Math.min(64, tw));
    var th = Math.round(tw * 1.3), off = Math.max(2, Math.round(tw * 0.12));
    var alive = {}, free = {};
    g.alive.forEach(function (i) { alive[i] = 1; });
    g.free.forEach(function (i) { free[i] = 1; });
    var order = g.alive.slice().sort(function (a, b) {
      var A = g.pos[a], B = g.pos[b];
      return A[2] - B[2] || A[0] - B[0] || A[1] - B[1];
    });
    var bw = 15 * tw + 6 * off, bh = 8 * th + 6 * off;
    var o = '<div class="mjboard" style="width:' + bw + "px;height:" + bh + "px;--tw:" + tw + "px;--th:" + th + 'px">';
    order.forEach(function (i) {
      var p = g.pos[i], x = p[0] * tw + (4 - p[2]) * off + off, y = p[1] * th + (4 - p[2]) * off;
      var cls = "lay" + p[2] + (sel === i ? " sel" : "") + (hint && hint.indexOf(i) >= 0 ? " hint" : "") + (free[i] ? " free" : "");
      o += MJ.tile(g.tiles[i], cls, ' data-i="' + i + '" style="left:' + x + "px;top:" + y + "px;z-index:" + (p[2] * 100 + Math.round(p[0] * 2) + 1) + '"');
    });
    o += "</div>";
    var bar = '<div class="mjbar"><span class="sub">' + (72 - g.removed) + " pairs left &middot; " + g.pairs_left + " move" + (g.pairs_left === 1 ? "" : "s") + " available</span>" +
      '<button class="btn small" data-m="hint"' + (g.pairs_left ? "" : " disabled") + ">Hint</button>" +
      '<button class="btn small" data-m="undo"' + (g.can_undo ? "" : " disabled") + ">Undo</button>" +
      '<button class="btn small' + (g.pairs_left ? "" : " primary") + '" data-m="shuffle"' + (g.shuffles_left ? "" : " disabled") + ">Shuffle (" + g.shuffles_left + ")</button>" +
      (!g.pairs_left && !g.shuffles_left && !g.result ? '<button class="btn small danger" data-m="give_up">End game</button>' : "") +
      '<span class="mjmsg">' + G.esc(msg) + "</span></div>";
    el.innerHTML = bar + '<div class="mjwrap">' + o + "</div>";
  }

  function send(a) {
    busy = true;
    return ctx.send(a, true).then(function () { busy = false; }, function (e) { busy = false; msg = e.message; draw(); });
  }

  window.GAME_UI.mjsolitaire = {
    draws: false,
    resign: false,
    fullWidth: true,
    chip: function () { return '<span class="gchip" style="background:#3f8a4a"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="mjs"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !g || g.result) return;
        var b = ev.target.closest("[data-m]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-m");
          sel = null; msg = "";
          if (k === "hint") { send({ type: "hint" }).then(function () { hint = g.hint; draw(); }); }
          else send({ type: k });
          return;
        }
        var t = ev.target.closest(".mjt[data-i]");
        if (!t) return;
        var i = +t.getAttribute("data-i");
        if (g.free.indexOf(i) < 0) { msg = "That tile isn't free: it's covered, or blocked on both sides."; draw(); return; }
        if (sel === null) { sel = i; msg = ""; draw(); return; }
        if (sel === i) { sel = null; draw(); return; }
        var a = g.tiles[sel], b2 = g.tiles[i];
        var same = a === b2 || (a.charAt(0) === b2.charAt(0) && "fx".indexOf(a.charAt(0)) >= 0);
        if (!same) { sel = i; msg = ""; draw(); return; }       // not a match: start again from this tile
        var first = sel; sel = null; hint = null; msg = "";
        send({ type: "pair", a: first, b: i });
      });
    },
    update: function (view, seat, px, layout) {
      g = view; L = layout;
      if (hint && (view.alive.indexOf(hint[0]) < 0 || view.alive.indexOf(hint[1]) < 0)) hint = null;
      draw();
    },
    status: function (v, seat, rm) {
      g = v;
      if (rm.status === "over") return { text: "Game over" };
      if (!v.pairs_left) return { text: "No moves left", you: true, sub: v.shuffles_left ? "Shuffle the remaining tiles." : "Undo, or end the game." };
      return { text: "Match the tiles", you: true, sub: "Tap two matching free tiles." };
    },
    info: function () { return '<span class="counts">Free = nothing on top and an open left or right side. Any flower matches any flower; any season matches any season.</span>'; }
  };
})();
