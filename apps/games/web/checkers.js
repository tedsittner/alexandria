/* Checkers board for the room page. The Pi sends the legal moves (full paths) on your turn; this page only
   matches taps against them, so the rules live in one place (rules/checkers.py). */
(function () {
  var CROWN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18h18l-1.6-9.2-4.6 3.9L12 5l-2.8 7.7-4.6-3.9z"/></svg>';
  var el, ctx, sel = [], lastKey = "", you = null, g = null, size = 0;

  function flip() { return you === 1; }              // Red sees its own men at the bottom
  function cellSq(i) { return flip() ? 63 - i : i; }  // screen cell -> board square

  function prefixMatches(prefix) {
    return g.moves.filter(function (m) {
      if (m.length < prefix.length) return false;
      for (var k = 0; k < prefix.length; k++) if (m[k] !== prefix[k]) return false;
      return true;
    });
  }

  function draw() {
    var board = g.board, cells = [], targets = {}, movable = {}, pathSet = {};
    var last = {}, cap = {};
    (g.last || []).forEach(function (s) { last[s] = 1; });
    (g.captured || []).forEach(function (s) { cap[s] = 1; });
    if (g.moves.length) {
      g.moves.forEach(function (m) { movable[m[0]] = 1; });
      if (sel.length) {
        prefixMatches(sel).forEach(function (m) { if (m.length > sel.length) targets[m[sel.length]] = 1; });
        sel.forEach(function (s) { pathSet[s] = 1; });
      }
    }
    for (var i = 0; i < 64; i++) {
      var sq = cellSq(i), r = Math.floor(sq / 8), c = sq % 8, dark = (r + c) % 2 === 1, p = board.charAt(sq);
      var cls = "sq " + (dark ? "d" : "l");
      if (dark && last[sq]) cls += " last";
      if (pathSet[sq] && sel.length > 1) cls += " path";
      if (cap[sq] && p === ".") cls += " cap";
      if (targets[sq]) cls += " target";
      if (!sel.length && movable[sq]) cls += " can";
      if (sel.length && sq === sel[sel.length - 1] && p !== "." ) cls += " sel";
      if (sel.length === 1 && sq === sel[0]) cls += " sel";
      var piece = "";
      var shown = p;
      // while a multi-jump is being entered, draw the piece where it has got to
      if (sel.length > 1) {
        if (sq === sel[0]) shown = ".";
        if (sq === sel[sel.length - 1]) shown = board.charAt(sel[0]);
      }
      if (shown !== ".") {
        var color = shown.toLowerCase();
        piece = '<span class="pc ' + color + '">' + (shown === shown.toUpperCase() ? CROWN : "") + "</span>";
        if (sel.length > 1 && sq === sel[sel.length - 1]) cls += " sel";
      }
      cells.push('<div class="' + cls + '" data-sq="' + sq + '">' + piece + "</div>");
    }
    el.innerHTML = cells.join("");
    el.style.width = el.style.height = size + "px";
  }

  function tap(sq) {
    if (!g || !g.moves.length) return;
    if (sel.length) {
      var next = prefixMatches(sel.concat([sq]));
      if (next.length) {
        sel = sel.concat([sq]);
        var done = next.filter(function (m) { return m.length === sel.length; });
        if (done.length && next.length === 1) {
          var path = sel.slice();
          ctx.send({ type: "move", path: path }).catch(function () { sel = []; draw(); });
        }
        draw();
        return;
      }
      if (sel.length > 1) return;          // mid-jump: finish the jump first
    }
    var starts = g.moves.some(function (m) { return m[0] === sq; });
    sel = starts && !(sel.length === 1 && sel[0] === sq) ? [sq] : [];
    // a piece with only one possible move: still wait for the target tap, so nothing moves by accident
    draw();
  }

  window.GAME_UI.checkers = {
    chip: function (i) { return '<span class="gchip ' + (i === 0 ? "b" : "r") + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="board"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var t = ev.target.closest(".sq");
        if (t) tap(parseInt(t.getAttribute("data-sq"), 10));
      });
    },
    update: function (view, seat, px) {
      var key = view.board + "|" + view.turn + "|" + seat + "|" + JSON.stringify(view.moves);
      if (key !== lastKey) sel = [];
      lastKey = key;
      g = view; you = seat; size = px;
      draw();
    },
    status: function (v, seat, room) {
      if (room.status === "over") return { text: "Game over" };
      var name = room.seats[v.turn].bot ? "The computer" : room.seats[v.turn].name;
      var color = v.turn === 0 ? "Black" : "Red";
      if (seat === v.turn) {
        if (!v.moves.length) return { text: "Your move", you: true };
        return { text: "Your move", you: true,
          sub: v.must_jump ? "You must jump. Pieces that can jump are outlined." : "Tap a piece, then tap where it goes." };
      }
      return { text: name + "'s move", sub: color + (room.seats[v.turn].bot ? " is thinking…" : " to play") };
    },
    info: function (v) {
      var c = v.counts, left = Math.ceil((v.quiet_limit - v.quiet) / 2);
      return '<span class="counts">Black ' + (c.b + c.B) + (c.B ? " (" + c.B + " kings)" : "") + " &middot; Red " + (c.r + c.R) +
        (c.R ? " (" + c.R + " kings)" : "") + " &middot; move " + (Math.floor(v.plies / 2) + 1) + "</span>" +
        (v.quiet >= 40 ? '<span class="counts">Draw in ' + left + " moves unless someone captures or moves a man</span>" : "");
    }
  };
})();
