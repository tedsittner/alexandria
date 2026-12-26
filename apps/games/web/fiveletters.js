/* Five Letters: type with the on-screen keyboard; the Pi checks each guess and colours it (rules/fiveletters.py). */
(function () {
  var ROWS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];
  var el, ctx, g = null, you = null, room = null, L = null, cur = "", msg = "", bad = false, busy = false, rkey = "";

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function done() { var m = g.mine || []; return m.length >= 6 || (m.length && m[m.length - 1][1] === "ggggg"); }
  function canType() { return you !== null && g.phase === "play" && !done() && !g.result; }

  function grid(rows, typing, small) {
    var o = '<div class="wgrid' + (small ? " small" : "") + '">';
    for (var r = 0; r < 6; r++) {
      var row = rows[r];
      for (var c = 0; c < 5; c++) {
        var ch = "", cls = "wc";
        if (row) { ch = row[0] ? row[0].charAt(c) : ""; cls += " " + row[1].charAt(c); }
        else if (typing && r === rows.length) { ch = cur.charAt(c); if (ch) cls += " typed"; }
        o += '<span class="' + cls + '">' + ch + "</span>";
      }
    }
    return o + "</div>";
  }
  function keyState() {
    var k = {};
    (g.mine || []).forEach(function (row) {
      for (var i = 0; i < 5; i++) {
        var ch = row[0].charAt(i), c = row[1].charAt(i);
        if (c === "g" || (c === "y" && k[ch] !== "g") || (c === "b" && !k[ch])) k[ch] = c;
      }
    });
    return k;
  }
  function keyboard() {
    var ks = keyState();
    return '<div class="wkb">' + ROWS.map(function (row, i) {
      return '<div class="wkr">' + (i === 2 ? '<button class="wk wide" data-k="ENTER">Enter</button>' : "") +
        row.split("").map(function (ch) { return '<button class="wk ' + (ks[ch] || "") + '" data-k="' + ch + '">' + ch + "</button>"; }).join("") +
        (i === 2 ? '<button class="wk wide" data-k="DEL">&#9003;</button>' : "") + "</div>";
    }).join("") + "</div>";
  }
  function others() {
    var o = "";
    for (var s = 0; s < g.n; s++) {
      if (s === you) continue;
      var rows = (g.phase === "play" ? g.others[s].map(function (c) { return ["", c]; }) : g.all[s]);
      o += '<div class="wother"><span class="n">' + G.esc(nameOf(s)) + " &middot; " + g.scores[s] + "</span>" + grid(rows, false, true) + "</div>";
    }
    return o ? '<div class="wothers">' + o + "</div>" : "";
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 820 : 600));
    var cell = L.landscape ? Math.max(30, Math.min(54, Math.floor((L.height - 30) / 6.7))) : Math.max(40, Math.min(62, Math.floor((w - 40) / 5.6)));
    el.style.width = w + "px";
    el.style.setProperty("--wc", cell + "px");
    el.className = "wz" + (L.landscape ? " land" : "");
    var main = grid(g.mine || [], canType(), false);
    var info = "";
    if (g.phase === "between") {
      var h = g.history[g.history.length - 1];
      info = '<div class="wres"><span class="cap">THE WORD WAS</span><span class="ww">' + g.secret + "</span>" +
        '<button class="btn quiet" data-define="' + G.esc(g.secret) + '">What does it mean?</button>' +
        '<span class="sub">' + range(g.n).map(function (s) { return G.esc(nameOf(s)) + " +" + h.points[s]; }).join(" &middot; ") + "</span>" +
        (you !== null && g.ready.indexOf(you) < 0 && !g.result ? '<button class="btn primary" data-wact="ready">Next word</button>' : (g.result ? "" : '<span class="note">Waiting for ' + g.waiting.map(nameOf).join(", ") + "</span>")) + "</div>";
    } else if (you !== null && done()) {
      info = '<div class="wres"><span class="sub">' + ((g.mine[g.mine.length - 1] || [])[1] === "ggggg" ? "Solved! Waiting for the others&hellip;" : "Out of guesses. Waiting for the others&hellip;") + "</span></div>";
    }
    el.innerHTML = '<div class="wmain">' + main + '<p class="wmsg' + (bad ? " bad" : "") + '">' + G.esc(msg) + "</p></div>" +
      '<div class="wside">' + (canType() ? keyboard() : "") + info + others() + "</div>";
  }
  function range(n) { var a = []; for (var i = 0; i < n; i++) a.push(i); return a; }

  function press(k) {
    if (!canType() || busy) return;
    if (k === "DEL") cur = cur.slice(0, -1);
    else if (k === "ENTER") {
      if (cur.length !== 5) { msg = "Five letters, please."; bad = true; draw(); return; }
      var w = cur; busy = true;
      ctx.send({ type: "guess", word: w }, true).then(function () { busy = false; cur = ""; msg = ""; draw(); },
        function (e) { busy = false; msg = e.message; bad = true; draw(); });
      return;
    } else if (cur.length < 5) cur += k;
    msg = ""; draw();
  }

  window.GAME_UI.fiveletters = {
    draws: false,
    resign: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span><span class=\"badge\">" + g.others[i].length + "/6</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="wz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        var k = ev.target.closest("[data-k]");
        if (k) { press(k.getAttribute("data-k")); return; }
        var b = ev.target.closest("[data-wact]");
        if (b) ctx.send({ type: "ready" }).catch(function () {});
      });
      document.addEventListener("keydown", function (ev) {
        if (!g || !document.body.contains(el)) return;
        var k = ev.key.toUpperCase();
        if (k === "BACKSPACE") press("DEL"); else if (k === "ENTER") press("ENTER"); else if (/^[A-Z]$/.test(k)) press(k);
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.round + "|" + view.phase;
      if (k !== rkey) { cur = ""; msg = ""; }
      rkey = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "between") return { text: "Word " + v.round + " of " + v.rounds + " done" };
      return seat !== null && !done() ? { text: "Word " + v.round + " of " + v.rounds, you: true, sub: "Green: right spot. Yellow: in the word. Gray: not in it." } :
        { text: "Word " + v.round + " of " + v.rounds, sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
    },
    info: function () { return '<span class="counts">Solved in N guesses scores 7 &minus; N.</span>'; }
  };
})();
