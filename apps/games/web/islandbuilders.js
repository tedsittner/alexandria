/* Island Builders table: the island (geometry in web/islandbuildersgeo.js) and a control column. The Pi rolls, pays out, checks
   every build and trade, and keeps score (rules/islandbuilders.py). */
(function () {
  var COLORS = ["#F0A93B", "#4f9be0", "#e8e4dc", "#e2645a"];
  var TCOL = { forest: "#3f7a3a", hills: "#b8603a", pasture: "#8fc45a", fields: "#e0bf4a", mountains: "#8a8d94", desert: "#d9c8a0" };
  var TNAME = { forest: "Forest", hills: "Hills", pasture: "Pasture", fields: "Fields", mountains: "Mountains", desert: "Desert" };
  var RES = ["wood", "brick", "sheep", "wheat", "ore"];
  var RCOL = { wood: "#3f7a3a", brick: "#b8603a", sheep: "#8fc45a", wheat: "#e0bf4a", ore: "#8a8d94" };
  var DEV = { knight: "Knight", vp: "Victory point", roads: "Road building", plenty: "Year of plenty", monopoly: "Monopoly" };
  var PIPS = { 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 8: 5, 9: 4, 10: 3, 11: 2, 12: 1 };
  var el, ctx, g = null, you = null, room = null, L = null, GEO = null;
  var tradeOpen = false, mode = null, robHex = null, give = {}, get = {}, bankGive = null, pick = [], disc = {}, key = "", busy = false;

  function nameOf(s) { if (s === you) return "You"; var x = room.seats[s]; return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1); }
  function myTurn() { return you !== null && g.turn === you && !g.result; }
  function zero() { var o = {}; RES.forEach(function (r) { o[r] = 0; }); return o; }
  function afford(c) { return Object.keys(c).every(function (r) { return g.hand[r] >= c[r]; }); }
  var COST = { road: { wood: 1, brick: 1 }, settle: { wood: 1, brick: 1, sheep: 1, wheat: 1 }, city: { wheat: 2, ore: 3 }, dev: { sheep: 1, wheat: 1, ore: 1 } };

  function boardHTML(px) {
    var o = '<svg class="cmap" viewBox="-300 -290 600 580" width="' + px + '" height="' + Math.round(px * 580 / 600) + '">';
    o += '<circle cx="0" cy="0" r="285" class="csea"/>';
    g.ports.forEach(function (p) {
      var e = GEO.edge[p.e], a = GEO.vert[e[0]], b = GEO.vert[e[1]], mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, d = Math.sqrt(mx * mx + my * my), px2 = mx / d * (d + 30), py2 = my / d * (d + 30);
      o += '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + px2 + '" y2="' + py2 + '" class="cport"/><line x1="' + b[0] + '" y1="' + b[1] + '" x2="' + px2 + '" y2="' + py2 + '" class="cport"/>' +
        '<circle cx="' + px2 + '" cy="' + py2 + '" r="17" class="cportc" style="fill:' + (p.k === "3:1" ? "#f3eee3" : RCOL[p.k]) + '"/><text x="' + px2 + '" y="' + (py2 + 4) + '" class="cportt">' + (p.k === "3:1" ? "3:1" : "2:1") + "</text>";
    });
    g.hexes.forEach(function (h, i) {
      var pts = GEO.hex_v[i].map(function (v) { return GEO.vert[v].join(","); }).join(" "), c = GEO.hex[i];
      var rob = mode === "robber" && i !== g.robber;
      o += '<polygon points="' + pts + '" class="chex' + (rob ? " can" : "") + (robHex === i ? " sel" : "") + '" style="fill:' + TCOL[h.t] + '" data-h="' + i + '"/>';
      o += '<text x="' + c[0] + '" y="' + (c[1] - 24) + '" class="cterr">' + TNAME[h.t] + "</text>";
      if (h.n) {
        var hot = h.n === 6 || h.n === 8;
        o += '<circle cx="' + c[0] + '" cy="' + c[1] + '" r="17" class="ctok"/><text x="' + c[0] + '" y="' + (c[1] + 5) + '" class="ctokn' + (hot ? " hot" : "") + '">' + h.n + "</text>";
        var dots = "";
        for (var k = 0; k < PIPS[h.n]; k++) dots += '<circle cx="' + (c[0] - (PIPS[h.n] - 1) * 2.5 + k * 5) + '" cy="' + (c[1] + 11) + '" r="1.6" class="cpip' + (hot ? " hot" : "") + '"/>';
        o += dots;
      }
      if (i === g.robber) o += '<g class="crobber"><circle cx="' + (c[0] + 22) + '" cy="' + (c[1] + 18) + '" r="9"/><rect x="' + (c[0] + 15) + '" y="' + (c[1] + 22) + '" width="14" height="14" rx="4"/></g>';
    });
    Object.keys(g.roads).forEach(function (e) {
      var ed = GEO.edge[+e], a = GEO.vert[ed[0]], b = GEO.vert[ed[1]];
      o += '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + b[0] + '" y2="' + b[1] + '" class="croad" style="stroke:' + COLORS[g.roads[e]] + '"/>';
    });
    var lg = (g.legal || {});
    if (mode === "road") (lg.road || []).forEach(function (e) {
      var ed = GEO.edge[e], a = GEO.vert[ed[0]], b = GEO.vert[ed[1]];
      o += '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + b[0] + '" y2="' + b[1] + '" class="cedge" data-e="' + e + '"/>';
    });
    Object.keys(g.build).forEach(function (v) {
      var b = g.build[v], p = GEO.vert[+v], c = COLORS[b.o];
      if (b.k === "s") o += '<path d="M' + (p[0] - 8) + "," + (p[1] + 7) + " v-9 l8,-8 l8,8 v9 z" + '" class="cbld" style="fill:' + c + '"/>';
      else o += '<path d="M' + (p[0] - 12) + "," + (p[1] + 9) + " v-11 l7,-7 l7,7 h10 v11 z" + '" class="cbld" style="fill:' + c + '"/>';
    });
    if (mode === "settle" || mode === "city") ((mode === "settle" ? lg.settle : lg.city) || []).forEach(function (v) {
      var p = GEO.vert[v];
      o += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="11" class="cvert" data-v="' + v + '"/>';
    });
    return o + "</svg>";
  }

  function resHTML(h, cls) {
    return '<div class="cres ' + (cls || "") + '">' + RES.map(function (r) {
      return '<span class="rc" style="--rc:' + RCOL[r] + '"><b>' + h[r] + "</b><i>" + r + "</i></span>";
    }).join("") + "</div>";
  }
  function stepRow(obj, tag, max) {
    return '<div class="cstep">' + RES.map(function (r) {
      return '<span class="rc small" style="--rc:' + RCOL[r] + '"><i>' + r + '</i><span><button data-st="' + tag + ":" + r + ':-1">&minus;</button><b>' + obj[r] + '</b><button data-st="' + tag + ":" + r + ':1">+</button></span></span>';
    }).join("") + "</div>";
  }

  function lastHTML() {
    var l = g.log.slice(-3).reverse().map(function (e) {
      var who = G.esc(nameOf(e.seat));
      if (e.roll) return who + " rolled <b>" + (e.roll[0] + e.roll[1]) + "</b>";
      if (e.built) return who + " built a " + e.built;
      if (e.bought) return who + " bought a development card";
      if (e.played) return who + " played " + DEV[e.played];
      if (e.robber !== undefined) return who + " moved the robber" + (e.victim !== null && e.victim !== undefined ? " and stole from " + G.esc(nameOf(e.victim)) : "");
      if (e.bank) return who + " traded " + e.bank[0] + " " + e.bank[1] + " for 1 " + e.bank[2];
      if (e.traded_with !== undefined) return who + " traded with " + G.esc(nameOf(e.traded_with));
      if (e.discarded) return who + " discarded " + e.discarded;
      if (e.monopoly) return who + " took all the " + e.monopoly + " (" + e.n + ")";
      return "";
    }).filter(Boolean);
    return '<div class="clog">' + l.map(function (x, i) { return "<span" + (i ? ' class="old"' : "") + ">" + x + "</span>"; }).join("") + "</div>";
  }

  function panelHTML() {
    var o = "";
    if (g.dice) o += '<div class="cdice">' + G.die(g.dice[0], -1, "") + G.die(g.dice[1], -1, "") + "</div>";
    o += lastHTML();
    if (you === null) return o;
    o += resHTML(g.hand);
    // incoming trade offer
    if (g.offer && g.turn !== you) {
      var resp = g.offer.resp[String(you)];
      o += '<div class="coffer"><b>' + G.esc(nameOf(g.turn)) + " offers</b>" + resHTML(g.offer.give, "small") + "<b>for</b>" + resHTML(g.offer.get, "small") +
        (resp === undefined ? '<div class="ramt"><button class="btn small primary" data-cact="accept"' + (afford(g.offer.get) ? "" : " disabled") + '>Accept</button><button class="btn small" data-cact="decline">No thanks</button></div>' :
          '<span class="sub">' + (resp ? "You accepted. Waiting for " + G.esc(nameOf(g.turn)) + "." : "You declined.") + "</span>") + "</div>";
    }
    if (g.phase === "discard" && g.discard[String(you)]) {
      var need = g.discard[String(you)], tot = RES.reduce(function (a, r) { return a + disc[r]; }, 0);
      return o + '<div class="cbox"><b>Discard ' + need + " cards (a 7 was rolled)</b>" + stepRow(disc, "d") +
        '<button class="btn primary" data-cact="discard"' + (tot === need ? "" : " disabled") + ">Discard " + tot + " / " + need + "</button></div>";
    }
    if (!myTurn()) return o + devHTML(false);
    if (g.phase === "setup") return o + '<p class="sub">Place your ' + (g.setup_step === "s" ? "settlement on a glowing corner" : "road next to it") + ".</p>";
    if (g.phase === "roll") return o + '<div class="ramt"><button class="btn primary" data-cact="roll">Roll the dice</button></div>' + devHTML(true);
    if (g.phase === "robber") {
      var vs = robHex !== null ? (g.robber_targets[robHex] || []) : [];
      return o + '<p class="sub">Move the robber: tap a hex' + (robHex !== null && vs.length > 1 ? ", then choose who to rob:" : ".") + "</p>" +
        (robHex !== null ? '<div class="ramt">' + (vs.length > 1 ? vs.map(function (s) { return '<button class="btn small" data-rob="' + s + '">Rob ' + G.esc(nameOf(s)) + "</button>"; }).join("") :
          '<button class="btn small primary" data-rob="' + (vs[0] === undefined ? -1 : vs[0]) + '">' + (vs.length ? "Rob " + G.esc(nameOf(vs[0])) : "Move here") + "</button>") + "</div>" : "");
    }
    if (g.phase === "free_roads") return o + '<p class="sub">Road building: place ' + g.free_roads + " free road" + (g.free_roads > 1 ? "s" : "") + '.</p><div class="ramt"><button class="btn small" data-cact="done_roads">Done</button></div>';
    // main phase
    var lg = g.legal, p = g.players[you];
    function bb(m, label, cost, ok) { return '<button class="btn small' + (mode === m ? " primary" : "") + '" data-mode="' + m + '"' + (ok ? "" : " disabled") + ">" + label + '<span class="cost">' + cost + "</span></button>"; }
    o += '<div class="cbuild">' + bb("road", "Road", "wood brick", afford(COST.road) && lg.road.length) + bb("settle", "Settlement", "wood brick sheep wheat", afford(COST.settle) && lg.settle.length) +
      bb("city", "City", "2 wheat 3 ore", afford(COST.city) && lg.city.length) +
      '<button class="btn small" data-cact="buy"' + (afford(COST.dev) && g.deck ? "" : " disabled") + '>Dev card<span class="cost">sheep wheat ore</span></button></div>';
    o += devHTML(true);
    // bank trade
    o += '<div class="cbox"><b>Trade with the bank</b><div class="ramt">' + RES.map(function (r) {
      return '<button class="btn small' + (bankGive === r ? " primary" : "") + '" data-bg="' + r + '"' + (g.hand[r] >= g.rates[r] ? "" : " disabled") + ">" + g.rates[r] + " " + r + "</button>";
    }).join("") + "</div>" + (bankGive ? '<div class="ramt"><span class="sub">for 1:</span>' + RES.filter(function (r) { return r !== bankGive; }).map(function (r) { return '<button class="btn small" data-bget="' + r + '">' + r + "</button>"; }).join("") + "</div>" : "") + "</div>";
    // player trade
    if (g.offer) {
      var acc = Object.keys(g.offer.resp).filter(function (s) { return g.offer.resp[s]; });
      o += '<div class="cbox"><b>Your offer</b>' + resHTML(g.offer.give, "small") + "<b>for</b>" + resHTML(g.offer.get, "small") +
        '<div class="ramt">' + acc.map(function (s) { return '<button class="btn small primary" data-with="' + s + '">Trade with ' + G.esc(nameOf(+s)) + "</button>"; }).join("") +
        '<button class="btn small" data-cact="cancel_offer">Cancel offer</button></div><span class="sub">' + (Object.keys(g.offer.resp).length < g.n - 1 ? "Waiting for answers&hellip;" : (acc.length ? "" : "Nobody accepted.")) + "</span></div>";
    } else if (g.n > 1) {
      o += '<details class="cbox"' + (tradeOpen ? " open" : "") + '><summary><b>Offer a trade to the others</b></summary><span class="sub">You give</span>' + stepRow(give, "g") + '<span class="sub">You get</span>' + stepRow(get, "t") +
        '<button class="btn small primary" data-cact="offer">Offer it</button></details>';
    }
    o += '<div class="ramt"><button class="btn primary" data-cact="end">End turn</button></div>';
    return o;
  }

  function devHTML(canPlay) {
    var ds = g.devs || [];
    if (!ds.length) return "";
    var o = '<div class="cbox"><b>Development cards</b><div class="cdevs">';
    ds.forEach(function (d) {
      var playable = canPlay && d.k !== "vp" && !d.new && !g.played_dev && (d.k === "knight" ? (g.phase === "roll" || g.phase === "main") : g.phase === "main");
      o += '<span class="cdev"><b>' + DEV[d.k] + "</b>" + (d.k === "vp" ? '<i>+1 point (secret)</i>' : d.new ? "<i>new: next turn</i>" : "") +
        (playable ? '<button class="btn small" data-play="' + d.k + '">Play</button>' : "") + "</span>";
    });
    o += "</div>";
    if (mode === "plenty" || mode === "monopoly") {
      o += '<div class="ramt"><span class="sub">' + (mode === "plenty" ? "Take two (" + pick.length + "/2):" : "Take every:") + "</span>" + RES.map(function (r) { return '<button class="btn small" data-pick="' + r + '">' + r + "</button>"; }).join("") + "</div>";
    }
    return o + "</div>";
  }

  function draw() {
    var land = L.landscape, px = land ? Math.min(L.height - 4, L.width - 300) : Math.min(L.width, 640);
    el.className = "cz" + (land ? " land" : "");
    if (g.phase === "setup" && myTurn()) mode = g.setup_step === "s" ? "settle" : "road";
    else if (g.phase === "free_roads" && myTurn()) mode = "road";
    else if (g.phase === "robber" && myTurn()) mode = "robber";
    var keep = el.querySelector(".cpanel") ? el.querySelector(".cpanel").scrollTop : 0;
    el.innerHTML = '<div class="cboardwrap">' + boardHTML(Math.max(300, px)) + '</div><div class="cpanel"' + (land ? ' style="max-height:' + (L.height - 4) + 'px"' : "") + ">" + panelHTML() + "</div>";
    if (keep) el.querySelector(".cpanel").scrollTop = keep;
  }

  function send(a) { busy = true; ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); }); }

  window.GAME_UI.islandbuilders = {
    draws: false,
    fullWidth: true,
    chip: function (i) { return '<span class="gchip" style="background:' + COLORS[i] + '"></span>'; },
    seatExtra: function (i) {
      if (!g || i >= g.n) return "";
      var p = g.players[i];
      return '<span class="xb"><span class="badge ok">' + p.vp + " VP</span><span class=\"badge\">" + p.cards + " CARDS</span>" + (p.devs ? '<span class="badge">' + p.devs + " DEV</span>" : "") +
        (p.knights ? '<span class="badge">' + p.knights + " KNIGHTS</span>" : "") + (g.longest === i ? '<span class="badge ok">LONGEST ROAD</span>' : "") + (g.army === i ? '<span class="badge ok">LARGEST ARMY</span>' : "") + "</span>";
    },
    mount: function (container, c) {
      ctx = c; GEO = window.ISLAND_GEO; give = zero(); get = zero(); disc = zero();
      container.innerHTML = '<div class="cz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (ev.target.closest("summary")) { ev.preventDefault(); tradeOpen = !tradeOpen; draw(); return; }
        if (busy || you === null) return;
        var t = ev.target.closest("[data-v],[data-e],[data-h],[data-mode],[data-cact],[data-st],[data-bg],[data-bget],[data-with],[data-play],[data-pick],[data-rob]");
        if (!t || t.disabled) return;
        if (t.hasAttribute("data-v")) { var v = +t.getAttribute("data-v"); send(mode === "city" ? { type: "city", v: v } : { type: "settle", v: v }); mode = null; return; }
        if (t.hasAttribute("data-e")) { send({ type: "road", e: +t.getAttribute("data-e") }); if (g.phase === "main") mode = null; return; }
        if (t.hasAttribute("data-h")) { if (mode === "robber" && +t.getAttribute("data-h") !== g.robber) { robHex = +t.getAttribute("data-h"); draw(); } return; }
        if (t.hasAttribute("data-rob")) { var vic = +t.getAttribute("data-rob"); var h = robHex; robHex = null; mode = null; send({ type: "robber", hex: h, victim: vic < 0 ? null : vic }); return; }
        if (t.hasAttribute("data-mode")) { var m = t.getAttribute("data-mode"); mode = mode === m ? null : m; draw(); return; }
        if (t.hasAttribute("data-st")) {
          var p = t.getAttribute("data-st").split(":"), obj = p[0] === "g" ? give : p[0] === "t" ? get : disc, r = p[1];
          obj[r] = Math.max(0, obj[r] + +p[2]);
          if (p[0] !== "t") obj[r] = Math.min(obj[r], g.hand[r]);
          draw(); return;
        }
        if (t.hasAttribute("data-bg")) { bankGive = bankGive === t.getAttribute("data-bg") ? null : t.getAttribute("data-bg"); draw(); return; }
        if (t.hasAttribute("data-bget")) { var gv = bankGive; bankGive = null; send({ type: "bank", give: gv, get: t.getAttribute("data-bget") }); return; }
        if (t.hasAttribute("data-with")) { send({ type: "accept_offer", with: +t.getAttribute("data-with") }); return; }
        if (t.hasAttribute("data-play")) {
          var k = t.getAttribute("data-play");
          if (k === "plenty" || k === "monopoly") { mode = k; pick = []; draw(); return; }
          send({ type: "play", card: k }); return;
        }
        if (t.hasAttribute("data-pick")) {
          var rr = t.getAttribute("data-pick");
          if (mode === "monopoly") { mode = null; send({ type: "play", card: "monopoly", res: rr }); return; }
          pick.push(rr);
          if (pick.length === 2) { var pk = pick; pick = []; mode = null; send({ type: "play", card: "plenty", res: pk }); } else draw();
          return;
        }
        var a = t.getAttribute("data-cact");
        if (a === "accept" || a === "decline") send({ type: "respond", accept: a === "accept" });
        else if (a === "discard") { var d = disc; disc = zero(); send({ type: "discard", cards: d }); }
        else if (a === "offer") { tradeOpen = false; send({ type: "offer", give: give, get: get }); give = zero(); get = zero(); }
        else { mode = null; send({ type: a }); }
      });
    },
    update: function (view, seat, px, layout, rm) {
      var k = view.phase + "|" + view.turn;
      if (k !== key) { mode = null; robHex = null; bankGive = null; pick = []; disc = zero(); }
      key = k;
      g = view; you = seat; L = layout; room = rm;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.phase === "setup") return v.turn === seat ? { text: "Your setup", you: true, sub: v.setup_step === "s" ? "Place a settlement." : "Place a road next to it." } : { text: nameOf(v.turn) + " is placing", sub: "Setup" };
      if (v.phase === "discard") return seat !== null && v.discard[String(seat)] ? { text: "Discard half", you: true, sub: "A 7 was rolled and you hold more than 7 cards." } : { text: "Waiting for discards", sub: v.waiting.map(nameOf).join(", ") };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: { roll: "Roll the dice (or play a knight first).", robber: "Move the robber.", main: "Build, trade, or end your turn.", free_roads: "Place your free roads." }[v.phase] || "" };
      return { text: nameOf(v.turn) + "'s turn", sub: "First to 10 points" };
    },
    info: function () { return '<span class="counts">Road: wood + brick &middot; Settlement: wood + brick + sheep + wheat &middot; City: 2 wheat + 3 ore &middot; Dev card: sheep + wheat + ore</span>'; }
  };
})();
