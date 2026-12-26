/* Letter Grid: tap touching letters to spell a word, tap the last letter again (or Enter) to send it. The Pi checks
   every word against the board and the word list; the others' words stay hidden until the round ends. */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, path = [], msg = "", msgBad = false, timer = null, lastGrid = "", shake = false, busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function adj(a, b) { var ra = Math.floor(a / 4), ca = a % 4, rb = Math.floor(b / 4), cb = b % 4; return a !== b && Math.abs(ra - rb) <= 1 && Math.abs(ca - cb) <= 1; }
  function word() { return path.map(function (i) { return g.grid[i]; }).join(""); }
  function pts(w) { var n = w.length; return n <= 4 ? 1 : n === 5 ? 2 : n === 6 ? 3 : n === 7 ? 5 : 11; }
  function playing() { return you !== null && g.phase === "play" && !g.done[you] && !g.result; }
  function clockText() {
    if (!g || g.phase !== "play" || !g.deadline) return "";
    var s = Math.ceil(G.left(g.deadline));
    return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2);
  }

  function gridHTML(T) {
    var o = '<div class="bgrid' + (shake ? " shake" : "") + '" style="--t:' + T + 'px">';
    for (var i = 0; i < 16; i++) {
      var k = path.indexOf(i), cls = "bt" + (k >= 0 ? " on" : "") + (k === path.length - 1 && k >= 0 ? " last" : "") +
        (path.length && k < 0 && adj(path[path.length - 1], i) ? " near" : "");
      var f = g.grid[i];
      o += '<span class="' + cls + '" data-i="' + i + '">' + (f === "QU" ? "Qu" : f) + (f === "M" || f === "W" || f === "N" || f === "Z" ? "<i></i>" : "") + "</span>";
    }
    return o + "</div>";
  }

  function playHTML(T) {
    var mine = (g.mine || []).slice().reverse();
    var total = mine.reduce(function (a, w) { return a + pts(w); }, 0);
    var others = room.seats.map(function (s, i) { return i; }).filter(function (i) { return i < g.n && i !== you; }).map(function (i) {
      return '<span class="badge">' + G.esc(nameOf(i)) + ": " + g.counts[i] + (g.done[i] ? " &#10003;" : "") + "</span>";
    }).join("");
    var entry = playing() ? '<div class="bentry"><span class="bword">' + (word() || '<span class="ph">tap letters</span>') + "</span>" +
      '<button class="btn small" data-bact="clear"' + (path.length ? "" : " disabled") + '>Clear</button>' +
      '<button class="btn small primary" data-bact="enter"' + (path.length >= 3 ? "" : " disabled") + ">Enter</button></div>" +
      '<p class="bmsg' + (msgBad ? " bad" : "") + '">' + G.esc(msg) + "</p>" : "";
    var clock = '<div class="bclock"><span class="cap">ROUND ' + g.round + " OF " + g.rounds + '</span><span class="t" id="bclock">' + clockText() + "</span></div>";
    var side = '<div class="bside">' + (L.landscape ? clock : "") +
      '<div class="bothers">' + others + "</div>" +
      '<div class="bmine"><span class="cap">YOUR WORDS &middot; ' + mine.length + " &middot; " + total + " PTS</span><div class=\"bl\">" +
      mine.map(function (w) { return "<span>" + w + "<b>" + pts(w) + "</b></span>"; }).join("") + "</div></div>" +
      (playing() ? '<button class="btn quiet" data-bact="done">I\'m done with this round</button>' : (you !== null && g.done[you] ? '<p class="note">Waiting for the clock or the others&hellip;</p>' : "")) + "</div>";
    return '<div class="bplay"><div>' + (L.landscape ? "" : clock) + gridHTML(T) + entry + "</div>" + side + "</div>";
  }

  function betweenHTML() {
    var s = g.summary, o = '<div class="bres">';
    s.rows.forEach(function (r, i) {
      o += '<div class="brow"><b>' + G.esc(nameOf(i)) + " +" + r.points + ' <span class="meta">total ' + g.scores[i] + '</span></b><div class="bl">' +
        (r.words.length ? r.words.map(function (w) { return '<span class="defw ' + (w[2] ? "x" : "") + '" data-define="' + w[0] + '">' + w[0] + "<b>" + (w[2] ? "&mdash;" : w[1]) + "</b></span>"; }).join("") : '<span class="note">no words</span>') + "</div></div>";
    });
    o += '<div class="brow"><b>Some words nobody found <span class="meta">(' + s.possible + " on this board)</span></b><div class=\"bl miss\">" +
      s.missed.map(function (w) { return '<span class="defw" data-define="' + w + '">' + w + "<b>" + pts(w) + "</b></span>"; }).join("") + "</div></div>";
    if (you !== null && g.ready.indexOf(you) < 0 && !g.result) o += '<button class="btn primary" data-bact="ready">Next round</button>';
    else if (!g.result) o += '<p class="note">Waiting for ' + g.waiting.map(nameOf).join(", ") + "</p>";
    return o + "</div>";
  }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 860 : 640));
    el.style.width = w + "px";
    var T = L.landscape ? Math.min(Math.floor((L.height - 100) / 4.25), Math.floor((w * 0.55) / 4.3)) : Math.floor((w - 20) / 4.3);
    T = Math.max(52, Math.min(L.landscape ? 110 : 96, T));
    el.className = "bz" + (L.landscape ? " land" : "");
    if (g.phase === "between" && g.summary) {
      el.innerHTML = '<div class="bplay"><div>' + gridHTML(Math.round(T * 0.6)) + "</div>" + betweenHTML() + "</div>";
    } else el.innerHTML = playHTML(T);
  }

  function say(t, bad) { msg = t; msgBad = !!bad; }
  function submit() {
    var w = word();
    if (w.length < 3) return;
    path = []; busy = true;
    ctx.send({ type: "word", word: w }, true).then(function () { busy = false; say(w + " +" + pts(w)); draw(); },
      function (e) { busy = false; say(e.message, true); draw(); });
    say("Checking " + w + "…"); draw();
  }

  window.GAME_UI.lettergrid = {
    draws: false,
    resign: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="bz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (you === null) return;
        var b = ev.target.closest("[data-bact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-bact");
          if (k === "clear") { path = []; draw(); }
          else if (k === "enter") submit();
          else if (k === "done") { ctx.send({ type: "done" }).catch(function () {}); }
          else if (k === "ready") ctx.send({ type: "ready" }).catch(function () {});
          return;
        }
        var t = ev.target.closest(".bt");
        if (!t || !playing() || busy) return;
        var i = +t.getAttribute("data-i"), k = path.indexOf(i);
        if (k === path.length - 1 && k >= 0) { if (path.length >= 3) submit(); else { path.pop(); draw(); } return; }
        if (k >= 0) { path = path.slice(0, k + 1); draw(); return; }          // back up to that letter
        if (!path.length || adj(path[path.length - 1], i)) { path.push(i); draw(); }
        else { path = [i]; draw(); }                                            // not touching: start a new word
      });
      timer = setInterval(function () {
        var c = document.getElementById("bclock");
        if (c && g) { c.textContent = clockText(); c.className = "t" + (G.left(g.deadline || 0) < 20 ? " low" : ""); }
      }, 250);
    },
    update: function (view, seat, px, layout, rm) {
      var gk = (view.grid || []).join("") + view.round;
      if (gk !== lastGrid) {
        if (lastGrid) { shake = true; setTimeout(function () { shake = false; }, 600); }
        path = []; msg = "";
      }
      lastGrid = gk;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "play") return seat !== null && !v.done[seat] ? { text: "Find words!", you: true, sub: "Tap touching letters; tap the last one again to enter." } :
        { text: "Round " + v.round + " running", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      return { text: "Round " + v.round + " results", sub: "Crossed-out words were found by more than one player." };
    },
    info: function () { return '<span class="counts">3-4 letters 1 &middot; 5: 2 &middot; 6: 3 &middot; 7: 5 &middot; 8+: 11</span>'; }
  };
})();
