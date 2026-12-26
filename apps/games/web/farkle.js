/* Farkle table. The Pi rolls and checks every choice (rules/farkle.py); this page mirrors the scoring only
   to preview the points of the dice you've picked. */
(function () {
  var el, ctx, g = null, you = null, room = null, L = null, sel = [], key = "", lastRoll = -1, anim = false, busy = false;
  var COLORS = ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"];

  function best(c) {                        // c: counts[6]; highest score using every die, or null
    var n = c.reduce(function (a, b) { return a + b; }, 0);
    if (!n) return 0;
    var opts = [], s = c.slice().sort();
    if (n === 6) {
      if (c.every(function (x) { return x === 1; })) opts.push(1500);
      if (s.join() === "0,0,0,0,3,3") opts.push(2500);
      if (s.slice(3).join() === "2,2,2" || s.join() === "0,0,0,0,2,4") opts.push(1500);
    }
    for (var f = 0; f < 6; f++) {
      [[6, 3000], [5, 2000], [4, 1000], [3, f === 0 ? 300 : (f + 1) * 100]].forEach(function (kp) {
        if (c[f] >= kp[0]) { var r = c.slice(); r[f] -= kp[0]; var v = best(r); if (v !== null) opts.push(kp[1] + v); }
      });
      if ((f === 0 || f === 4) && c[f] >= 1) { var r = c.slice(); r[f] -= 1; var v = best(r); if (v !== null) opts.push((f === 0 ? 100 : 50) + v); }
    }
    return opts.length ? Math.max.apply(null, opts) : null;
  }
  function score(d) { var c = [0, 0, 0, 0, 0, 0]; d.forEach(function (x) { c[x - 1]++; }); return best(c); }
  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function mine() { return you !== null && g.turn === you && !g.result; }
  function fmt(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }

  function draw() {
    var w = Math.max(300, Math.min(L.width, L.landscape ? 760 : 640));
    el.style.width = w + "px";
    var d = Math.max(44, Math.min(70, Math.floor((w - 70) / 6.4), L.landscape ? Math.floor((L.height - 250) / 1.6) : 99));
    el.style.setProperty("--d", d + "px");
    var o = "";
    // scores
    o += '<div class="fscores">' + g.scores.map(function (s, i) {
      return '<div class="fsc' + (i === g.turn && !g.result ? " cur" : "") + '"><span class="dotc" style="background:' + COLORS[i] + '"></span><span class="n">' +
        G.esc(nameOf(i)) + '</span><span class="v">' + fmt(s) + '</span><span class="bar"><span style="width:' + Math.min(100, s / g.target * 100) + '%;background:' + COLORS[i] + '"></span></span></div>';
    }).join("") + "</div>";
    if (g.final_from !== null && !g.result) o += '<p class="callout">Last round: ' + G.esc(nameOf(g.final_from)) + " reached " + fmt(g.target) + ". Everyone else gets one more turn.</p>";
    // the roll
    var dice = g.dice.map(function (v, i) {
      var cls = (sel.indexOf(i) >= 0 ? " held" : "") + (mine() && g.rolled ? " tap" : "") + (anim ? " rolling" : "");
      return G.die(v, i, cls);
    }).join("");
    if (!g.rolled) for (var k = 0; k < g.left; k++) dice += G.die(0, k, "");
    var kept = g.kept.map(function (set) { return '<span class="kset">' + set.map(function (v) { return G.die(v, -1, " small"); }).join("") + "</span>"; }).join("");
    var pick = sel.map(function (i) { return g.dice[i]; }), pv = pick.length ? score(pick) : null;
    o += '<div class="ftable"><div class="froll">' + dice + "</div>" +
      '<div class="fkept"><span class="cap">SET ASIDE THIS TURN</span><div class="ksets">' + (kept || '<span class="note">nothing yet</span>') + "</div></div>" +
      '<div class="fturn"><span class="cap">THIS TURN</span><span class="tp">' + fmt(g.turn_pts + (pv || 0)) + "</span>" +
      (pv ? '<span class="sub">' + fmt(g.turn_pts) + " + " + fmt(pv) + " picked</span>" : "") + "</div></div>";
    // last event
    var l = g.last, msg = "";
    if (l && l.farkle) msg = '<b class="bad">' + G.esc(nameOf(l.seat)) + (l.seat === you ? " farkle" : " farkled") + "!</b> " +
      l.dice.map(function (v) { return G.die(v, -1, " small"); }).join("") + (l.lost ? " (lost " + fmt(l.lost) + ")" : "");
    else if (l && l.bank) msg = G.esc(nameOf(l.seat)) + " banked <b>" + fmt(l.bank) + "</b>";
    else if (l && l.hot) msg = "<b>Hot dice!</b> All six score: roll all six again.";
    o += '<div class="fmsg">' + msg + "</div>";
    // buttons
    if (mine()) {
      var b = "";
      if (!g.rolled) b = '<button class="btn primary" data-fact="roll">Roll ' + g.left + " dice</button>";
      else {
        var ok = pv !== null && pv > 0, left = g.dice.length - sel.length || 6;
        b = '<button class="btn primary" data-fact="keep"' + (ok ? "" : " disabled") + ">" + (ok ? "Keep, roll " + left + (left === 6 && sel.length ? " (hot dice)" : "") : "Tap scoring dice") + "</button>" +
          '<button class="btn" data-fact="bank"' + (ok ? "" : " disabled") + ">Bank " + (ok ? fmt(g.turn_pts + pv) : "") + "</button>";
        if (pick.length && pv === null) b += '<span class="sub bad">Every die you set aside has to score.</span>';
      }
      o += '<div class="fbtns">' + b + "</div>";
    }
    el.innerHTML = o;
  }

  window.GAME_UI.farkle = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + COLORS[i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + fmt(g.scores[i]) + "</span></span>" : ""; },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="fk"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !mine()) return;
        var b = ev.target.closest("[data-fact]");
        if (b) {
          if (b.disabled) return;
          var k = b.getAttribute("data-fact"), a = k === "roll" ? { type: "roll" } : { type: "keep", idx: sel.slice(), then: k === "bank" ? "bank" : "roll" };
          busy = true;
          ctx.send(a).then(function () { busy = false; }, function () { busy = false; });
          return;
        }
        var d = ev.target.closest(".die.tap");
        if (d) {
          var i = +d.getAttribute("data-die"), j = sel.indexOf(i);
          if (j >= 0) sel.splice(j, 1); else sel.push(i);
          draw();
        }
      });
    },
    update: function (view, seat, px, layout, rm) {
      g = view; you = seat; L = layout; room = rm;
      var k = view.turn + "|" + view.rollid + "|" + view.rolled;
      if (k !== key) sel = [];
      key = k;
      if (view.rollid !== lastRoll && lastRoll !== -1) { anim = true; setTimeout(function () { anim = false; if (g) draw(); }, 450); }
      lastRoll = view.rollid;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: v.rolled ? "Tap the dice to set aside, then roll on or bank." : "Roll the dice." };
      return { text: nameOf(v.turn) + "'s turn", sub: "First to " + fmt(v.target) };
    },
    info: function () { return ""; }
  };
})();
