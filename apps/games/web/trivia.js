/* Library Trivia: everyone answers the same question at once. Tap an answer to lock it in; when everyone has
   answered (or the clock runs out) the right answer shows, with a link to read about it in the library.
   The Pi keeps the questions, the clock and the score (rules/trivia.py). */
(function () {
  var el, ctx, g = null, you = null, room = null, busy = false, timer = null, LET = ["A", "B", "C", "D"];
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function secsLeft() { return g && g.deadline ? G.left(g.deadline) : 0; }
  function clockHTML() {
    if (g.phase === "q") {
      var s = secsLeft(), f = Math.max(0, Math.min(1, s / g.seconds));
      return '<div class="tvclock' + (s < 6 ? " low" : "") + '"><span class="tvbar" style="width:' + (f * 100).toFixed(1) + '%"></span><b>' + Math.ceil(s) + "</b></div>";
    }
    return "";
  }
  function draw() {
    if (g.phase === "pick") {
      el.innerHTML = you === 0 ? '<div class="sdpick"><span class="h1">Pick a topic</span>' + g.topics.map(function (t) {
        return '<button class="btn sdlevel" data-topic="' + t[0] + '"><b>' + (t[0] === "mixed" ? "Mixed" : G.esc(t[0])) + "</b><span>" + G.esc(t[1]) + "</span></button>";
      }).join("") + "</div>" : '<p class="note">Player 1 is picking the topic&hellip;</p>';
      return;
    }
    var q = g.q, rev = g.phase === "reveal", o = [];
    o.push('<div class="tvhead"><span class="meta">Question ' + (g.k + 1) + " of " + g.total + " &middot; " + G.esc(q.cat) + "</span>" +
      '<span class="tvwho">' + room.seats.map(function (s, i) { return i; }).filter(function (i) { return i < g.n && i !== you; }).map(function (i) {
        return '<span class="badge' + (g.answered[i] ? " on" : "") + '">' + G.esc(nameOf(i)) + (rev ? "" : g.answered[i] ? " &#10003;" : " &hellip;") + "</span>";
      }).join("") + "</span></div>");
    o.push('<div id="tvclock">' + clockHTML() + "</div>");
    o.push('<p class="tvq">' + G.esc(q.q) + "</p>");
    o.push('<div class="tvopts">' + q.opts.map(function (t, i) {
      var cls = "tvopt";
      if (rev) cls += i === q.ans ? " right" : i === g.mine ? " wrong" : " dim";
      else if (g.mine !== null && g.mine !== undefined) cls += i === g.mine ? " mine" : " dim";
      var who = rev && g.last ? g.last.map(function (r, s) { return r.pick === i ? s : -1; }).filter(function (s) { return s >= 0 && s !== you; }) : [];
      return '<button class="' + cls + '" data-pick="' + i + '"' + (you === null || rev || (g.mine !== null && g.mine !== undefined) ? " disabled" : "") + ">" +
        '<span class="tvl">' + LET[i] + "</span><span class=\"tvt\">" + G.esc(t) + "</span>" +
        (who.length ? '<span class="tvp">' + who.map(function (s) { return G.esc(nameOf(s)); }).join(", ") + "</span>" : "") + "</button>";
    }).join("") + "</div>");
    if (!rev && you !== null && g.mine !== null && g.mine !== undefined) o.push('<p class="note" style="text-align:center">Locked in. Waiting for ' + (g.waiting.length ? g.waiting.map(nameOf).join(", ") : "the clock") + "&hellip;</p>");
    if (rev && g.last) {
      var me = you !== null ? g.last[you] : null;
      o.push('<div class="tvrev">');
      if (me) o.push('<p class="tvverdict ' + (me.ok ? "ok" : "no") + '">' + (me.ok ? "Right! +" + me.pts + " (" + me.secs + " s)" : me.pick === null ? "Out of time." : "Not this time.") + "</p>");
      o.push('<a class="btn small" href="/search/?t=text&q=' + encodeURIComponent(q.look) + '" target="_blank" rel="noopener">Read about it in the library</a>');
      if (g.n > 1) o.push('<div class="tvscores">' + g.scores.map(function (sc, s) {
        var r = g.last[s];
        return '<span class="badge">' + G.esc(nameOf(s)) + ": " + sc + (r.ok ? ' <b class="up">+' + r.pts + "</b>" : "") + "</span>";
      }).join("") + "</div>");
      if (!g.result) o.push(g.n === 1 && you !== null ? '<button class="btn primary" data-tv="next">Next question</button>' : '<p class="note">Next question in <span id="tvnext">' + Math.ceil(secsLeft()) + "</span> s</p>");
      o.push("</div>");
    }
    el.innerHTML = o.join("");
  }
  window.GAME_UI.trivia = {
    draws: false, resign: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) { return g && g.scores && i < g.n ? '<span class="xb"><span class="badge">' + g.scores[i] + " PTS</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="tvz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || you === null || !g) return;
        var b = ev.target.closest("[data-topic],[data-pick],[data-tv]");
        if (!b || b.disabled) return;
        var a = b.hasAttribute("data-topic") ? { type: "start", topic: b.getAttribute("data-topic") } :
          b.hasAttribute("data-pick") ? { type: "answer", pick: +b.getAttribute("data-pick") } : { type: "next" };
        if (a.type === "answer") { g.mine = a.pick; draw(); }        // show it locked in right away
        busy = true;
        ctx.send(a).then(function () { busy = false; }, function () { busy = false; });
      });
      timer = setInterval(function () {
        if (!g) return;
        var c = document.getElementById("tvclock");
        if (c && g.phase === "q") c.innerHTML = clockHTML();
        var n = document.getElementById("tvnext");
        if (n) n.textContent = Math.ceil(secsLeft());
      }, 200);
    },
    update: function (view, seat, px, L, rm) {
      g = view; you = seat; room = rm;
      el.style.setProperty("--tvw", Math.min(720, L.width) + "px");
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "pick") return { text: seat === 0 ? "Pick a topic" : "Waiting", you: seat === 0, sub: "Ten questions, " + v.seconds + " seconds each." };
      if (v.phase === "q") return seat !== null && !v.answered[seat] ? { text: "Your answer?", you: true, sub: "A right answer is 100 points, plus up to 50 for speed." } :
        { text: "Question " + (v.k + 1) + " of " + v.total, sub: v.waiting.length ? "Waiting for " + v.waiting.map(nameOf).join(", ") : "" };
      return { text: "The answer", sub: "Question " + (v.k + 1) + " of " + v.total };
    },
    info: function (v) { return v && v.phase !== "pick" && you !== null && !v.result ? '<span class="sub">' + v.right[you] + " right so far &middot; " + v.scores[you] + " points</span>" : ""; }
  };
})();
