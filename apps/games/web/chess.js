/* Chess board. Tap a piece, then tap where it goes; the Pi sends the legal moves, so the page never has to
   know the rules (rules/chess.py). Promotions ask which piece. */
(function () {
  var GLYPH = { k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟" };
  var NAMES = { q: "Queen", r: "Rook", b: "Bishop", n: "Knight" };
  var el, ctx, g = null, you = null, size = 0, sel = null, promo = null, key = "", busy = false;

  function flip() { return you === 1; }
  function cellSq(i) { return flip() ? 63 - i : i; }
  function piece(p) {
    if (p === ".") return "";
    return '<span class="cp ' + (p === p.toUpperCase() ? "w" : "b") + '">' + GLYPH[p.toLowerCase()] + "︎</span>";
  }
  function targets() {
    var t = {};
    if (sel !== null) g.moves.forEach(function (m) { if (m[0] === sel) t[m[1]] = (t[m[1]] || []).concat([m]); });
    return t;
  }

  function draw() {
    var t = targets(), movable = {}, o = "";
    g.moves.forEach(function (m) { movable[m[0]] = 1; });
    for (var i = 0; i < 64; i++) {
      var sq = cellSq(i), r = Math.floor(sq / 8), c = sq % 8, p = g.board.charAt(sq);
      var cls = "csq " + ((r + c) % 2 ? "d" : "l");
      if (g.last && (g.last[0] === sq || g.last[1] === sq)) cls += " last";
      if (g.check === sq) cls += " check";
      if (sel === sq) cls += " sel";
      if (t[sq]) cls += p === "." ? " target" : " target cap";
      if (sel === null && movable[sq]) cls += " can";
      var coord = "";
      if (i % 8 === 0) coord += '<span class="rk">' + (8 - r) + "</span>";
      if (i >= 56) coord += '<span class="fl">' + "abcdefgh".charAt(c) + "</span>";
      o += '<div class="' + cls + '" data-sq="' + sq + '">' + piece(p) + coord + "</div>";
    }
    if (promo) {
      o += '<div class="promo"><span>Promote to</span>' + promo.map(function (m) {
        var p = you === 0 ? m[2].toUpperCase() : m[2];
        return '<button class="btn" data-promo="' + m[2] + '">' + piece(p) + " " + NAMES[m[2]] + "</button>";
      }).join("") + '<button class="btn quiet" data-promo="">Cancel</button></div>';
    }
    el.innerHTML = o;
    el.style.width = el.style.height = size + "px";
    el.style.setProperty("--cs", (size / 8) + "px");
  }

  function send(m) {
    busy = true; sel = null; promo = null;
    ctx.send({ type: "move", move: m }).then(function () { busy = false; }, function () { busy = false; draw(); });
    draw();
  }

  window.GAME_UI.chess = {
    chip: function (i) { return '<span class="gchip chesschip ' + (i === 0 ? "w" : "b") + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="cboard8"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !g || !g.moves.length) return;
        var pb = ev.target.closest("[data-promo]");
        if (pb) {
          var k = pb.getAttribute("data-promo");
          if (!k) { promo = null; draw(); return; }
          return send(promo.filter(function (m) { return m[2] === k; })[0]);
        }
        var s = ev.target.closest(".csq");
        if (!s) return;
        var sq = +s.getAttribute("data-sq"), t = targets();
        if (t[sq]) {
          if (t[sq].length > 1) { promo = t[sq]; draw(); return; }
          return send(t[sq][0]);
        }
        sel = g.moves.some(function (m) { return m[0] === sq; }) && sel !== sq ? sq : null;
        draw();
      });
    },
    update: function (view, seat, px) {
      var k = view.board + "|" + seat + "|" + view.turn;
      if (k !== key) { sel = null; promo = null; }
      key = k;
      g = view; you = seat; size = px;
      draw();
    },
    status: function (v, seat, room) {
      if (room.status === "over") return { text: "Game over" };
      var name = room.seats[v.turn].bot ? "The computer" : room.seats[v.turn].name;
      var chk = v.check !== null ? "Check! " : "";
      if (seat === v.turn) return { text: chk + "Your move", you: true, sub: "Tap a piece, then tap where it goes." };
      return { text: chk + name + "'s move", sub: (v.turn === 0 ? "White" : "Black") + (room.seats[v.turn].bot ? " is thinking…" : " to play") };
    },
    info: function (v) {
      function caps(list) { return list.map(function (p) { return GLYPH[p.toLowerCase()]; }).join("") || "&mdash;"; }
      var hist = v.history.slice(-12), rows = "";
      var start = Math.max(0, v.history.length - hist.length);
      hist.forEach(function (m, i) { var n = start + i; rows += (n % 2 === 0 ? "<b>" + (n / 2 + 1) + ".</b> " : "") + m + " "; });
      return '<span class="counts">White took ' + caps(v.captured[0]) + " &middot; Black took " + caps(v.captured[1]) + "</span>" +
        '<span class="counts">' + (rows || "No moves yet") + "</span>";
    }
  };
})();
