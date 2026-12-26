/* Word Tiles board. Tap a rack tile, then an empty square; tap a placed tile to take it back. The Pi checks the
   words and does the scoring (rules/wordtiles.py). */
(function () {
  var PREM = { TW: "3W", DW: "2W", TL: "3L", DL: "2L" };
  var el, ctx, g = null, you = null, room = null, L = null;
  var placed = {}, sel = null, order = [], rackKey = "", swap = null, picker = null, msg = "", bad = false, busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function myTurn() { return you !== null && g.turn === you && !g.result; }
  function usedRack() { var u = {}; Object.keys(placed).forEach(function (k) { u[placed[k].ri] = 1; }); return u; }
  function val(t) { return t === "?" ? 0 : g.values[t]; }
  function tile(letter, value, cls) { return '<span class="st' + (cls || "") + '">' + letter + (value ? "<sub>" + value + "</sub>" : "") + "</span>"; }

  function boardHTML(cell) {
    var last = {}, o = '<div class="sboard" style="--c:' + cell + 'px">';
    (g.last && g.last.tiles || []).forEach(function (i) { last[i] = 1; });
    for (var i = 0; i < 225; i++) {
      var t = g.board[i], p = placed[i], cls = "sq", inner = "";
      if (t) inner = tile(t.toUpperCase(), t === t.toLowerCase() ? 0 : g.values[t], last[i] ? " last" : "");
      else if (p) inner = tile(p.letter, p.blank ? 0 : g.values[p.letter], " new");
      else {
        var pr = g.premium[i];
        if (pr) cls += " " + pr.toLowerCase();
        inner = i === 112 ? "&#9733;" : (pr ? PREM[pr] : "");
        if (myTurn() && sel !== null) cls += " drop";
      }
      o += '<div class="' + cls + '" data-i="' + i + '">' + inner + "</div>";
    }
    return o + "</div>";
  }

  function rackHTML() {
    if (you === null || !g.rack) return "";
    var used = usedRack(), o = '<div class="srack">';
    order.forEach(function (ri) {
      var t = g.rack[ri];
      if (t === undefined) return;
      var cls = used[ri] ? " gone" : "";
      if (sel === ri) cls += " sel";
      if (swap && swap.indexOf(ri) >= 0) cls += " sel";
      o += '<span class="rt" data-ri="' + ri + '">' + tile(t === "?" ? "&nbsp;" : t, val(t), cls) + "</span>";
    });
    o += "</div>";
    var n = Object.keys(placed).length, b = "";
    if (myTurn()) {
      if (swap) {
        b = '<button class="btn primary" data-sact="doswap"' + (swap.length ? "" : " disabled") + ">Swap " + swap.length + " tile" + (swap.length === 1 ? "" : "s") + "</button>" +
          '<button class="btn" data-sact="noswap">Cancel</button>';
      } else {
        b = '<button class="btn primary" data-sact="play"' + (n ? "" : " disabled") + ">Play" + (n ? " " + n + " tile" + (n > 1 ? "s" : "") : "") + "</button>" +
          '<button class="btn" data-sact="recall"' + (n ? "" : " disabled") + ">Recall</button>" +
          '<button class="btn" data-sact="shuffle">Shuffle</button>' +
          '<button class="btn" data-sact="swap"' + (g.bag >= 7 ? "" : " disabled") + ">Swap</button>" +
          '<button class="btn quiet" data-sact="pass">Pass</button>';
      }
    } else b = '<button class="btn" data-sact="shuffle">Shuffle</button>';
    return o + '<div class="sbtns">' + b + "</div>" + '<p class="smsg' + (bad ? " bad" : "") + '">' + G.esc(msg) + "</p>";
  }

  function lastHTML() {
    return '<div class="slog">' + g.log.slice().reverse().slice(0, 4).map(function (l) {
      var who = G.esc(nameOf(l.seat));
      if (l.words) return "<span>" + who + ": <b>" + l.words.map(G.defWord).join(", ") + "</b> " + l.pts + (l.bingo ? " (all 7 tiles!)" : "") + "</span>";
      if (l.swap) return "<span>" + who + " swapped " + l.swap + "</span>";
      return "<span>" + who + " passed</span>";
    }).join("") + '<span class="meta">' + g.bag + " tiles in the bag</span></div>";
  }

  function pickerHTML() {
    if (picker === null) return "";
    var o = '<div class="spicker"><span>Which letter is the blank?</span><div>';
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("").forEach(function (c) { o += '<button class="btn small" data-blank="' + c + '">' + c + "</button>"; });
    return o + '</div><button class="btn quiet" data-blank="">Cancel</button></div>';
  }

  function draw() {
    var land = L.landscape;
    var boardPx = land ? Math.min(L.height, L.width - 170) : Math.min(L.width, 640);
    var cell = Math.max(20, Math.floor((boardPx - 4) / 15));
    el.className = "sz" + (land ? " land" : "");
    el.style.setProperty("--rt", Math.max(34, Math.min(52, land ? 46 : Math.floor((Math.min(L.width, 640) - 60) / 7))) + "px");
    el.innerHTML = '<div class="sbwrap">' + boardHTML(cell) + pickerHTML() + '</div><div class="sside">' + rackHTML() + lastHTML() + "</div>";
  }

  function say(t, b) { msg = t; bad = !!b; }
  function send(a) {
    busy = true;
    ctx.send(a, true).then(function () { busy = false; placed = {}; say(""); draw(); }, function (e) { busy = false; say(e.message, true); draw(); });
  }

  window.GAME_UI.wordtiles = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span>" + (g.result && g.racks ? "" : '<span class="badge">' + g.rack_counts[i] + " TILES</span>") + "</span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="sz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null) return;
        var bl = ev.target.closest("[data-blank]");
        if (bl) {
          var letter = bl.getAttribute("data-blank");
          if (letter) placed[picker.i] = { letter: letter, blank: true, ri: picker.ri };
          picker = null; sel = null; draw(); return;
        }
        var b = ev.target.closest("[data-sact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-sact");
          if (k === "shuffle") { for (var x = order.length - 1; x > 0; x--) { var j = Math.floor(Math.random() * (x + 1)); var tmp = order[x]; order[x] = order[j]; order[j] = tmp; } draw(); }
          else if (k === "recall") { placed = {}; sel = null; draw(); }
          else if (k === "swap") { placed = {}; sel = null; swap = []; draw(); }
          else if (k === "noswap") { swap = null; draw(); }
          else if (k === "doswap") { var tiles = swap.map(function (ri) { return g.rack[ri]; }); swap = null; send({ type: "swap", tiles: tiles }); }
          else if (k === "pass") send({ type: "pass" });
          else if (k === "play") send({ type: "play", tiles: Object.keys(placed).map(function (i) { var p = placed[i]; return [+i, p.letter, p.blank]; }) });
          return;
        }
        var rt = ev.target.closest(".rt");
        if (rt) {
          var ri = +rt.getAttribute("data-ri");
          if (swap) { var s = swap.indexOf(ri); if (s >= 0) swap.splice(s, 1); else swap.push(ri); draw(); return; }
          if (usedRack()[ri]) return;
          sel = sel === ri ? null : ri; draw(); return;
        }
        var sq = ev.target.closest(".sq");
        if (sq && myTurn() && !swap) {
          var i = +sq.getAttribute("data-i");
          if (placed[i]) { delete placed[i]; draw(); return; }
          if (g.board[i] || sel === null) return;
          var t = g.rack[sel];
          if (t === "?") { picker = { i: i, ri: sel }; draw(); return; }
          placed[i] = { letter: t, blank: false, ri: sel };
          // select the next unused tile so words can be laid quickly
          var used = usedRack(); sel = null;
          for (var k2 = 0; k2 < order.length; k2++) if (!used[order[k2]] && g.rack[order[k2]] !== "?") { sel = order[k2]; break; }
          draw();
        }
      });
    },
    update: function (view, seat, px, layout, rm) {
      g = view; you = seat; L = layout; room = rm;
      var rk = (view.rack || []).join("") + "|" + view.turn;
      if (rk !== rackKey) {
        placed = {}; sel = null; swap = null; picker = null;
        order = (view.rack || []).map(function (_, i) { return i; });
      }
      rackKey = rk;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: "Tap a tile, then a square. Tap a placed tile to take it back." };
      return { text: nameOf(v.turn) + "'s turn", sub: v.bag + " tiles in the bag" };
    },
    info: function (v) {
      if (v.result && v.racks) return '<span class="counts">Leftover tiles: ' + v.racks.map(function (r, i) { return G.esc(nameOf(i)) + " " + (r.join("") || "none"); }).join(" &middot; ") + "</span>";
      return '<span class="counts">Turn the tablet upright for a bigger board. Pinch to zoom works too.</span>';
    }
  };
})();
