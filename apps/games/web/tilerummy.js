/* Tile Rummy table: sets on the table above, your rack below. Tap tiles (from your rack or the table) to pick
   them up, then tap a set to add them there, or New set. Done checks the table; Reset puts everything back.
   The Pi checks every set and the 30-point first play (rules/tilerummy.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, sel = [], busy = false, msg = "";
  var CN = { r: "#c0392b", o: "#d77a12", b: "#2f6fc4", k: "#1d1d1b" };
  function tile(t, extra) {
    var j = t.charAt(0) === "J", c = j ? "#7a3fa0" : CN[t.charAt(0)], n = j ? "&#9786;" : t.slice(1, -1);
    return '<span class="rt' + (sel.indexOf(t) >= 0 ? " up" : "") + (extra || "") + '" data-t="' + t + '" style="color:' + c + '"><b>' + n + "</b></span>";
  }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer " + (s + 1) : x.name) : "Player " + (s + 1); }
  function myTurn() { return g && you !== null && g.turn === you && !g.result; }
  function draw() {
    var o = '<div class="rtop">' + g.counts.map(function (c, s) {
      if (s === you) return "";
      return '<div class="dopp' + (g.turn === s ? " cur" : "") + '"><b>' + G.esc(nameOf(s)) + '</b> <span class="meta">' + c + " tiles" + (g.opened[s] ? "" : " &middot; not out yet") + "</span></div>";
    }).join("") + '<div class="meta" style="align-self:center">Pool: ' + g.pool + "</div></div>";
    var mine = {}; (g.mine || []).forEach(function (t) { mine[t] = 1; });
    o += '<div class="rtable">' + (g.table.length ? g.table.map(function (s, k) {
      return '<div class="rset' + (g.valid[k] ? "" : " bad") + (sel.length && myTurn() ? " drop" : "") + '" data-set="' + k + '">' + s.map(function (t) { return tile(t, mine[t] ? " new" : ""); }).join("") + "</div>";
    }).join("") : '<span class="note">No sets on the table yet.</span>') + "</div>";
    if (g.last) o += '<div class="meta" style="text-align:center">' + G.esc(nameOf(g.last.seat)) + " " + G.esc(g.last.did) + ".</div>";
    if (g.result && g.hands) o += '<div class="msum"><b>Racks at the end</b>' + g.hands.map(function (h, s) { return '<div class="rrack sm"><span class="meta">' + G.esc(nameOf(s)) + ": </span>" + h.map(function (t) { return tile(t); }).join("") + "</div>"; }).join("") + "</div>";
    if (you !== null && g.hand) {
      o += '<div class="rrack">' + (g.hand.length ? g.hand.map(function (t) { return tile(t); }).join("") : '<span class="note">Your rack is empty.</span>') + "</div>";
      if (myTurn()) {
        o += '<div class="ramt" style="justify-content:center">' +
          (sel.length ? '<button class="btn small primary" data-r="new">New set (' + sel.length + ")</button>" : "") +
          (sel.length && sel.every(function (t) { return mine[t] || g.hand.indexOf(t) >= 0; }) && sel.some(function (t) { return mine[t]; }) ? '<button class="btn small" data-r="hand">Back to rack</button>' : "") +
          (sel.length ? '<button class="btn small quiet" data-r="unsel">Put down</button>' : "") +
          (g.dirty ? '<button class="btn small primary" data-r="done">Done</button><button class="btn small" data-r="reset">Reset turn</button>' : "") +
          '<button class="btn small' + (g.dirty ? " quiet" : " primary") + '" data-r="draw">' + (g.pool ? "Draw a tile" : "Pass") + (g.dirty ? " instead" : "") + "</button></div>";
        if (!g.opened[you]) o += '<p class="note" style="text-align:center">First play: at least 30 points, from your own rack only.</p>';
      }
    }
    if (msg) o += '<p class="err" style="text-align:center">' + G.esc(msg) + "</p>";
    el.innerHTML = o;
  }
  function send(a) {
    busy = true; msg = "";
    ctx.send(a, true).then(function () { busy = false; draw(); }, function (e) { busy = false; msg = e.message; draw(); });
  }
  window.GAME_UI.tilerummy = {
    draws: false, fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#c0392b", "#2f6fc4", "#d77a12", "#5b5b57"][i] + '"></span>'; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="rz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !myTurn()) return;
        var b = ev.target.closest("[data-r]");
        if (b) {
          var k = b.getAttribute("data-r");
          if (k === "unsel") { sel = []; draw(); return; }
          if (k === "new" || k === "hand") { var ts = sel; sel = []; send({ type: "move", tiles: ts, to: k }); return; }
          sel = []; send({ type: k }); return;
        }
        var t = ev.target.closest(".rt[data-t]");
        if (t) {
          var id = t.getAttribute("data-t"), i = sel.indexOf(id);
          if (i >= 0) sel.splice(i, 1); else sel.push(id);
          msg = ""; draw(); return;
        }
        var s = ev.target.closest(".rset[data-set]");
        if (s && sel.length) { var ts2 = sel; sel = []; send({ type: "move", tiles: ts2, to: +s.getAttribute("data-set") }); }
      });
    },
    update: function (view, seat, px, L, rm) {
      g = view; you = seat; room = rm;
      var have = {}; (g.hand || []).forEach(function (t) { have[t] = 1; }); g.table.forEach(function (s) { s.forEach(function (t) { have[t] = 1; }); });
      sel = sel.filter(function (t) { return have[t]; });
      if (!myTurn()) sel = [];
      el.style.setProperty("--rw", Math.max(30, Math.min(46, Math.floor(L.width / 16))) + "px");
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: "Pick up tiles, then tap a set or New set. Done when the table is right." };
      return { text: nameOf(v.turn) + "'s turn", sub: v.pool + " tiles in the pool" };
    },
    info: function () { return '<span class="counts">A run: three or more in a row, one color. A group: three or four of one number, all different colors. Tiles you put down this turn are outlined; a set outlined in red isn\'t valid yet.</span>'; }
  };
})();
