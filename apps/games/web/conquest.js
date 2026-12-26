/* World Conquest table: the map (web/conquestmap.js for the world, web/conquestmapwa.js for Washington; both generated in tools/)
   with a control column. Conquest: Washington uses this same table (web/conquestwa.js). The Pi
   rolls every battle and checks every move (rules/conquest.py). */
(function () {
  var COLORS = ["#F0A93B", "#4f9be0", "#5fbf73", "#e2645a"];
  var KIND = { inf: "Infantry", cav: "Cavalry", art: "Artillery", wild: "Wild" };
  var el, ctx, g = null, you = null, room = null, L = null, M = null;
  var sel = null, tgt = null, amount = 1, csel = [], moveN = 0, fortN = 0, key = "", busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function tn(i) { return M.terr[i].short; }
  function myTurn() { return you !== null && g.waiting.indexOf(you) >= 0 && !g.result; }
  function adj(i) { return window.RISK_ADJ[i]; }
  function connected(a, b) {
    var seen = {}, st = [a]; seen[a] = 1;
    while (st.length) { var x = st.pop(); if (x === b) return true; adj(x).forEach(function (y) { if (!seen[y] && g.owner[y] === you) { seen[y] = 1; st.push(y); } }); }
    return false;
  }
  function targets() {
    var t = {};
    if (!myTurn()) return t;
    if (g.phase === "setup" || g.phase === "reinforce") { for (var i = 0; i < M.terr.length; i++) if (g.owner[i] === you) t[i] = 1; }
    else if (g.phase === "attack") {
      if (sel === null) { for (var j = 0; j < M.terr.length; j++) if (g.owner[j] === you && g.armies[j] > 1 && adj(j).some(function (k) { return g.owner[k] !== you; })) t[j] = 1; }
      else adj(sel).forEach(function (k) { if (g.owner[k] !== you) t[k] = 1; });
    } else if (g.phase === "fortify") {
      if (sel === null) { for (var f = 0; f < M.terr.length; f++) if (g.owner[f] === you && g.armies[f] > 1) t[f] = 1; }
      else for (var d = 0; d < M.terr.length; d++) if (d !== sel && g.owner[d] === you && connected(sel, d)) t[d] = 1;
    }
    return t;
  }

  function mapHTML(w) {
    var h = Math.round(w * M.h / M.w), t = targets(), o = '<svg class="rmap" viewBox="0 0 ' + M.w + " " + M.h + '" width="' + w + '" height="' + h + '">';
    M.conts.forEach(function (c) { o += '<path d="' + c.path + '" class="rcont"/>'; });
    M.links.forEach(function (l) { o += '<path d="' + l[2] + '" class="rlink"/>'; });
    var last = g.last && g.last.to !== undefined ? g.last : null;
    M.terr.forEach(function (tr, i) {
      var cls = "rterr" + (t[i] ? " can" : "") + (sel === i ? " sel" : "") + (tgt === i ? " tgt" : "") + (last && (last.to === i || last.from === i) ? " hot" : "");
      o += '<path d="' + tr.path + '" class="' + cls + '" style="fill:' + COLORS[g.owner[i]] + '" data-t="' + i + '"/>';
    });
    (M.regions || []).forEach(function (r) { o += '<path d="' + r.path + '" class="rreg"/>'; });
    var big = w > 800;
    M.terr.forEach(function (tr) { if (tr.lead) o += '<path d="M' + tr.lead[0] + "," + tr.lead[1] + " L" + tr.x + "," + tr.y + '" class="rlead"/><circle cx="' + tr.lead[0] + '" cy="' + tr.lead[1] + '" r="3" class="rleaddot"/>'; });
    M.terr.forEach(function (tr, i) {
      if (big) o += '<text x="' + tr.x + '" y="' + (tr.y + 30) + '" class="rname">' + tr.short + "</text>";
      o += '<g class="rbadge" data-t="' + i + '"><circle cx="' + tr.x + '" cy="' + tr.y + '" r="17" style="stroke:' + COLORS[g.owner[i]] + '"/>' +
        '<text x="' + tr.x + '" y="' + (tr.y + 6) + '">' + g.armies[i] + "</text></g>";
    });
    return o + "</svg>";
  }

  function lastHTML() {
    var l = g.last;
    if (!l) return "";
    if (l.trade) return G.esc(nameOf(l.seat)) + " traded cards for " + l.trade + " armies";
    if (l.fortify) return G.esc(nameOf(l.seat)) + " moved " + l.fortify + " to " + tn(l.to);
    if (l.rolls) {
      var r = l.rolls[l.rolls.length - 1];
      return G.esc(nameOf(l.seat)) + " attacked " + tn(l.to) + " (" + G.esc(nameOf(l.defender)) + ") from " + tn(l.from) +
        (l.n_rolls > 1 ? " &middot; " + l.n_rolls + " rolls" : "") + ': <span class="rd">' + r[0].join(" ") + "</span> vs <span class=\"rd def\">" + r[1].join(" ") + "</span>" +
        (l.took ? " &middot; <b>took it!</b>" : "") + (l.eliminated !== undefined ? " &middot; " + G.esc(nameOf(l.eliminated)) + " is out" : "");
    }
    return "";
  }

  function cardsHTML() {
    var cs = g.cards || [];
    if (!cs.length) return "";
    var o = '<div class="rcards"><span class="cap">YOUR CARDS (' + cs.length + ")" + (cs.length >= 5 ? " &middot; MUST TRADE" : "") + "</span><div>";
    cs.forEach(function (c, i) {
      o += '<button class="rcard' + (csel.indexOf(i) >= 0 ? " on" : "") + '" data-card="' + i + '"><b>' + KIND[c.k] + "</b><span>" + (c.t === null ? "any" : tn(c.t)) + "</span></button>";
    });
    o += "</div>";
    if (g.phase === "reinforce" && myTurn()) o += '<button class="btn small primary" data-ract="trade"' + (csel.length === 3 ? "" : " disabled") + ">Trade 3 for " + g.next_set + " armies</button>";
    return o + "</div>";
  }

  function controlsHTML() {
    var o = '<div class="rlast">' + lastHTML() + "</div>";
    if (!myTurn()) {
      o += '<p class="sub">' + (g.phase === "setup" ? "Everyone is placing starting armies." : G.esc(nameOf(g.turn)) + " is " + ({ reinforce: "reinforcing", attack: "attacking", move: "moving in", fortify: "fortifying" }[g.phase] || "playing") + "&hellip;") + "</p>";
      return o + cardsHTML();
    }
    var left = g.phase === "setup" ? g.pool[you] : g.reinforce;
    if (g.phase === "setup" || g.phase === "reinforce") {
      var amts = [1, 3, 5, "All"];
      o += '<p class="rbig">' + left + " arm" + (left === 1 ? "y" : "ies") + " to place</p>" +
        (g.phase === "reinforce" && (g.cards || []).length >= 5 ? '<p class="sub bad">You have 5 cards: trade a set first.</p>' : '<p class="sub">Tap your territories to place.</p>') +
        '<div class="ramt">' + amts.map(function (a) { var v = a === "All" ? left : a; return '<button class="btn small' + ((a === "All" ? amount >= left : amount === a) ? " primary" : "") + '" data-amt="' + v + '">' + (a === "All" ? "All " + left : "+" + a) + "</button>"; }).join("") + "</div>";
    } else if (g.phase === "attack") {
      if (sel === null) o += '<p class="sub">Tap one of your territories (2+ armies) to attack from.</p>';
      else if (tgt === null) o += "<p class=\"sub\">From <b>" + tn(sel) + "</b> (" + g.armies[sel] + "): tap an enemy neighbor.</p>";
      else {
        var maxd = Math.min(3, g.armies[sel] - 1);
        o += "<p class=\"sub\"><b>" + tn(sel) + "</b> (" + g.armies[sel] + ") &rarr; <b>" + tn(tgt) + "</b> (" + g.armies[tgt] + ")</p><div class=\"ramt\">";
        for (var d = 1; d <= maxd; d++) o += '<button class="btn small' + (d === maxd ? " primary" : "") + '" data-roll="' + d + '">Roll ' + d + "</button>";
        o += '<button class="btn small" data-ract="blitz">Blitz</button></div>';
      }
      o += '<div class="ramt"><button class="btn small quiet" data-ract="clear"' + (sel === null ? " disabled" : "") + '>Clear</button><button class="btn small" data-ract="end_attack">End attacks</button></div>';
    } else if (g.phase === "move") {
      var m = g.move;
      if (moveN < m.min || moveN > m.max) moveN = m.max;
      o += "<p class=\"sub\">Took <b>" + tn(m.to) + "</b>! Move armies in from " + tn(m.from) + ":</p>" + stepper("mv", moveN, m.min, m.max) +
        '<button class="btn primary" data-ract="occupy">Move ' + moveN + "</button>";
    } else if (g.phase === "fortify") {
      if (sel === null) o += '<p class="sub">Fortify: tap a territory to move armies from, or end your turn.</p>';
      else if (tgt === null) o += "<p class=\"sub\">From <b>" + tn(sel) + "</b>: tap one of your connected territories.</p>";
      else {
        var mx = g.armies[sel] - 1;
        if (fortN < 1 || fortN > mx) fortN = mx;
        o += "<p class=\"sub\"><b>" + tn(sel) + "</b> &rarr; <b>" + tn(tgt) + "</b></p>" + stepper("ft", fortN, 1, mx) + '<button class="btn primary" data-ract="fortify">Move ' + fortN + " and end turn</button>";
      }
      o += '<div class="ramt"><button class="btn small quiet" data-ract="clear"' + (sel === null ? " disabled" : "") + '>Clear</button><button class="btn small" data-ract="end_turn">End turn' + (g.conquered ? " (draw a card)" : "") + "</button></div>";
    }
    return o + cardsHTML();
  }
  function stepper(k, v, lo, hi) {
    return '<div class="ramt"><button class="btn small" data-step="' + k + ':-5">&minus;5</button><button class="btn small" data-step="' + k + ':-1">&minus;</button>' +
      '<span class="rnum">' + v + '</span><button class="btn small" data-step="' + k + ':1">+</button><button class="btn small" data-step="' + k + ':5">+5</button></div>';
  }

  function draw() {
    var w = L.width, mapW = L.landscape ? Math.min(w - 250, Math.floor((L.height - 4) * M.w / M.h)) : w;
    el.className = "rz" + (L.landscape ? " land" : "");
    el.innerHTML = '<div class="rmapwrap">' + mapHTML(Math.max(300, mapW)) + '</div><div class="rctl"' + (L.landscape ? ' style="max-height:' + (L.height - 4) + 'px"' : "") + ">" + controlsHTML() + "</div>";
  }

  function send(a) { busy = true; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }

  window.GAME_UI.conquest = {
    draws: false,
    fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + COLORS[i] + '"></span>'; },
    seatExtra: function (i) { return g && i < g.n ? '<span class="xb"><span class="badge">' + g.territories[i] + " LANDS</span><span class=\"badge\">+" + g.income[i] + "/TURN</span><span class=\"badge\">" + g.card_counts[i] + " CARDS</span>" + (g.alive[i] ? "" : '<span class="badge">OUT</span>') + "</span>" : ""; },
    mount: function (container, c) {
      ctx = c; M = window.CONQUEST_MAP;
      container.innerHTML = '<div class="rz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !myTurn()) return;
        var b = ev.target.closest("[data-amt],[data-roll],[data-ract],[data-card],[data-step]");
        if (b) {
          if (b.disabled) return;
          if (b.hasAttribute("data-amt")) { amount = +b.getAttribute("data-amt"); draw(); return; }
          if (b.hasAttribute("data-card")) { var ci = +b.getAttribute("data-card"), j = csel.indexOf(ci); if (j >= 0) csel.splice(j, 1); else { csel.push(ci); if (csel.length > 3) csel.shift(); } draw(); return; }
          if (b.hasAttribute("data-step")) { var p = b.getAttribute("data-step").split(":"), dv = +p[1]; if (p[0] === "mv") moveN = Math.max(g.move.min, Math.min(g.move.max, moveN + dv)); else fortN = Math.max(1, Math.min(g.armies[sel] - 1, fortN + dv)); draw(); return; }
          if (b.hasAttribute("data-roll")) { send({ type: "attack", from: sel, to: tgt, dice: +b.getAttribute("data-roll") }); return; }
          var k = b.getAttribute("data-ract");
          if (k === "trade") { send({ type: "trade", cards: csel.slice() }); csel = []; }
          else if (k === "blitz") send({ type: "attack", from: sel, to: tgt, dice: 3, blitz: true });
          else if (k === "clear") { sel = tgt = null; draw(); }
          else if (k === "occupy") send({ type: "occupy", n: moveN });
          else if (k === "fortify") { var f = sel, t = tgt; sel = tgt = null; send({ type: "fortify", from: f, to: t, n: fortN }); }
          else { sel = tgt = null; send({ type: k }); }
          return;
        }
        var tEl = ev.target.closest("[data-t]");
        if (!tEl) return;
        var i = +tEl.getAttribute("data-t"), can = targets();
        if (g.phase === "setup" || g.phase === "reinforce") {
          if (!can[i]) return;
          var left = g.phase === "setup" ? g.pool[you] : g.reinforce;
          send({ type: "place", t: i, n: Math.max(1, Math.min(amount, left)) });
        } else if (g.phase === "attack" || g.phase === "fortify") {
          if (sel !== null && can[i]) { tgt = i; draw(); }
          else if (g.owner[i] === you && (g.armies[i] > 1)) { sel = i; tgt = null; draw(); }
        }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.turn;
      if (k !== key) { sel = tgt = null; csel = []; amount = 1; }
      key = k;
      g = view; you = seat; L = layout; room = rm;
      if (tgt !== null && g.owner[tgt] === you && g.phase === "attack") tgt = null;
      if (sel !== null && (g.owner[sel] !== you || (g.phase === "attack" && g.armies[sel] < 2))) sel = tgt = null;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "setup") return seat !== null && !v.setup_done[seat] ? { text: "Place your armies", you: true, sub: v.pool[seat] + " left. Everyone places at once." } : { text: "Setting up", sub: "Waiting for " + v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: { reinforce: "Reinforce", attack: "Attack (or end attacks)", move: "Move in", fortify: "Fortify (or end turn)" }[v.phase] };
      return { text: nameOf(v.turn) + "'s turn", sub: v.phase };
    },
    info: function () { return '<span class="counts">Bonuses: ' + (M.regions || M.conts).map(function (c) { return G.esc(c.name) + " " + c.bonus; }).join(" &middot; ") + "</span>"; }
  };
})();
