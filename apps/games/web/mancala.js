/* Mancala board: your six pits along the bottom, your store on the right; tap a pit to sow it. */
(function () {
  var el, ctx, g = null, you = null, busy = false;
  function seeds(n) {
    var o = "";
    for (var k = 0; k < Math.min(n, 18); k++) o += '<i style="--a:' + ((k * 137) % 360) + 'deg;--r:' + (k < 1 ? 0 : 0.2 + 0.07 * (k % 6)) + '"></i>';
    return '<span class="mseeds">' + o + '</span><span class="mn">' + n + "</span>";
  }
  window.GAME_UI.mancala = {
    chip: function (i) { return '<span class="gchip" style="background:' + (i === 0 ? "#d9a646" : "#6db3d9") + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="mancala"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var t = ev.target.closest("[data-pit]");
        if (!t || busy || !g || g.moves.indexOf(+t.getAttribute("data-pit")) < 0) return;
        busy = true;
        ctx.send({ type: "move", pit: +t.getAttribute("data-pit") }).then(function () { busy = false; }, function () { busy = false; });
      });
    },
    update: function (view, seat, px, L) {
      g = view; you = seat;
      var me = seat === 1 ? 1 : 0, b = g.board;
      var mine = me === 0 ? [0, 1, 2, 3, 4, 5] : [7, 8, 9, 10, 11, 12];
      var theirs = me === 0 ? [12, 11, 10, 9, 8, 7] : [5, 4, 3, 2, 1, 0];
      var myStore = me === 0 ? 6 : 13, thStore = me === 0 ? 13 : 6;
      var sown = {};
      (g.sown || []).forEach(function (i) { sown[i] = 1; });
      function pit(i) {
        return '<button class="mpit' + (g.moves.indexOf(i) >= 0 ? " can" : "") + (sown[i] ? " sown" : "") + (g.last === i ? " last" : "") +
          '" data-pit="' + i + '" aria-label="Pit with ' + b[i] + ' seeds">' + seeds(b[i]) + "</button>";
      }
      var W = Math.min(L.width, 760);
      el.style.setProperty("--pw", Math.floor(W / 9.6) + "px");
      el.innerHTML = '<div class="mstore their">' + seeds(b[thStore]) + '</div><div class="mrows"><div class="mrow top">' + theirs.map(pit).join("") +
        '</div><div class="mrow bot">' + mine.map(pit).join("") + '</div></div><div class="mstore mine">' + seeds(b[myStore]) + "</div>";
    },
    status: function (v, seat, room) {
      if (room.status === "over") return { text: "Game over" };
      var note = v.note && v.note.indexOf("capture") === 0 ? "Captured " + v.note.split(" ")[1] + " seeds. " : v.note === "again" ? "Last seed in the store: another turn. " : "";
      if (seat === v.turn) return { text: "Your move", you: true, sub: note + "Tap one of your pits." };
      var s = room.seats[v.turn];
      return { text: (s.bot ? "The computer" : s.name) + "'s move", sub: note + (s.bot ? "Thinking…" : "") };
    },
    info: function (v) { return '<span class="sub">Stores: South ' + v.board[6] + ", North " + v.board[13] + "</span>"; }
  };
})();
