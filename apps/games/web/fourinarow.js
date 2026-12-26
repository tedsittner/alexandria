/* Four in a Row board: tap anywhere in a column to drop a disc there. */
(function () {
  var el, ctx, g = null, you = null, size = 0, busy = false;
  window.GAME_UI.fourinarow = {
    chip: function (i) { return '<span class="gchip c4' + (i === 0 ? "y" : "r") + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="c4board"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var t = ev.target.closest("[data-col]");
        if (!t || busy || !g || g.moves.indexOf(+t.getAttribute("data-col")) < 0) return;
        busy = true;
        ctx.send({ type: "move", col: +t.getAttribute("data-col") }).then(function () { busy = false; }, function () { busy = false; });
      });
    },
    update: function (view, seat, px, L) {
      g = view; you = seat;
      size = Math.floor(Math.min(px * 7 / 6, L.width) / 7) * 7;
      var cell = size / 7, o = "", line = {};
      (g.line || []).forEach(function (i) { line[i] = 1; });
      for (var c = 0; c < 7; c++) {
        var colCls = g.moves.indexOf(c) >= 0 ? " can" : "";
        o += '<div class="c4col' + colCls + '" data-col="' + c + '">';
        for (var r = 0; r < 6; r++) {
          var i = r * 7 + c, p = g.board.charAt(i);
          o += '<span class="c4cell"><span class="c4disc' + (p === "." ? "" : " c4" + p) + (i === g.last ? " drop" : "") +
            (line[i] ? " win" : "") + '"></span></span>';
        }
        o += "</div>";
      }
      el.innerHTML = o;
      el.style.width = size + "px";
      el.style.height = (cell * 6) + "px";
    },
    status: function (v, seat, room) {
      if (room.status === "over") return { text: "Game over" };
      if (seat === v.turn) return { text: "Your move", you: true, sub: "Tap a column to drop your disc." };
      var s = room.seats[v.turn];
      return { text: (s.bot ? "The computer" : s.name) + "'s move", sub: (v.turn === 0 ? "Yellow" : "Red") + (s.bot ? " is thinking…" : " to play") };
    },
    info: function () { return ""; }
  };
})();
