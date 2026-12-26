/* Room page: waiting room, seats, turn and result, and the game's own board (loaded from <game>.js,
   which registers itself in window.GAME_UI). Follows the room over Server-Sent Events. */
window.GAME_UI = window.GAME_UI || {};
(function () {
  var code = (location.hash || "").replace(/^#/, "").toUpperCase().replace(/[^A-Z]/g, "").slice(0, 4);
  var app = document.getElementById("app"), offline = document.getElementById("offline");
  var token = G.tokens()[code] || "";
  var view = null, ui = null, loading = null, confirmResign = false, err = "", es = null, lostTimer = null;
  var boardEl = null, sideEl = null;

  if (!code) { app.innerHTML = '<p class="note">No game chosen. <a href="/games/">Back to the games</a>.</p>'; return; }
  document.getElementById("code").textContent = code;

  function act(path, body, quiet) {
    body = body || {};
    body.token = token;
    err = "";
    return G.api("room/" + code + "/" + path, body).then(function (d) {
      if (d.token) { token = d.token; G.setToken(code, token); reconnect(); }
      if (d.view) show(d.view);
      return d;
    }).catch(function (e) { if (!quiet) { err = e.message; render(); } throw e; });
  }
  function send(action, quiet) { return act("act", { action: action }, quiet); }

  function myName(cb) {
    var n = G.name();
    if (n) return cb(n);
    err = "";
    var box = document.createElement("div");
    box.className = "panel";
    box.innerHTML = '<h2 class="label">YOUR NAME ON THIS TABLET</h2><div class="namebox"><input maxlength="20" placeholder="Type your name">' +
      '<button class="btn primary">OK</button></div>';
    app.insertBefore(box, app.firstChild);
    var inp = box.querySelector("input");
    inp.focus();
    function done() {
      var v = inp.value.trim();
      if (!v) return inp.focus();
      G.store("alx.games.name", v);
      box.remove();
      cb(v);
    }
    box.querySelector("button").onclick = done;
    inp.onkeydown = function (e) { if (e.key === "Enter") done(); };
  }

  function loadUI(game, cb, assets) {
    if (window.GAME_UI[game]) return cb(window.GAME_UI[game]);
    if (loading) return;
    loading = true;
    var files = (assets || []).concat([game + ".js"]);
    (function next(k) {
      var sc = document.createElement("script");
      sc.src = "/games/static/" + files[k];
      sc.onload = function () { if (k + 1 < files.length) next(k + 1); else cb(window.GAME_UI[game]); };
      sc.onerror = function () { app.innerHTML = '<p class="err">This tablet couldn\'t load the ' + G.esc(game) + " board.</p>"; };
      document.head.appendChild(sc);
    })(0);
  }

  function show(v) {
    if (view && v.room && view.room && v.room.version < view.room.version) return;   // stale
    view = v;
    G.clock(v.now);
    if (v.gone) {
      G.setToken(code, null);
      if (es) es.close();
      app.innerHTML = '<div class="panel"><p class="status">This game has been closed.</p><p><a class="btn primary" href="/games/">Back to the games</a></p></div>';
      return;
    }
    document.getElementById("title").textContent = v.room.title;
    var rb = document.getElementById("rulesbtn");
    rb.style.display = "";
    rb.onclick = function () { G.showRules(v.room.game); };
    document.title = v.room.title + " " + code + " · Alexandria";
    loadUI(v.room.game, function (u) { ui = u; render(); }, v.room.assets);
  }

  /* ---------------- layout */
  function boardSize() {
    var top = document.getElementById("top").offsetHeight + 24;
    var w = window.innerWidth, h = window.innerHeight;
    var landscape = w > h * 1.1;
    var s = landscape ? Math.min(h - top - 8, w - 300 - 64) : Math.min(w - 32, (h - top) * 0.64);
    var full = ui && ui.fullWidth;            // games that need the whole width (World Conquest) put the side panel below
    return { size: Math.max(240, Math.floor(s / 8) * 8), landscape: landscape,
             width: landscape && !full ? w - 300 - 64 : w - 32, height: h - top - 8 };
  }

  function seatHTML(s, i, room, g) {
    var turn = g && room.status === "playing" && (g.waiting ? g.waiting.indexOf(i) >= 0 : g.turn === i);
    var chip = ui && ui.chip ? ui.chip(i) : "";
    var who = s.empty ? '<span class="n" style="color:var(--faint)">Empty seat</span>'
      : '<span class="n">' + G.esc(s.bot ? "Computer" : s.name) + (s.you ? " (you)" : "") + "</span>";
    var meta = G.esc(s.label) + (s.bot ? " &middot; " + s.bot : s.empty ? "" : (s.online ? ' &middot; <span class="dot on"></span>here' : ' &middot; <span class="dot"></span>away'));
    var extra = "";
    if (room.status !== "waiting" && s.takeover && view.you === null)
      extra = '<button class="btn small" data-do="sit" data-seat="' + i + '">Take this seat</button>';
    var score = room.score && room.score.length && room.status !== "waiting" ? '<span class="score"><span class="meta">WINS</span>' + (room.score[i] || 0) + "</span>" : "";
    var xb = ui && ui.seatExtra ? ui.seatExtra(i) : "";
    return '<div class="seat' + (turn ? " turn" : "") + '">' + chip + '<span class="who">' + who + '<span class="meta">' + meta +
      "</span>" + xb + "</span>" + extra + score + "</div>";
  }

  function waitingHTML(room) {
    var you = view.you;
    var seats = room.seats.map(function (s, i) {
      var opts = "";
      if (s.you) opts = '<button class="btn small quiet" data-do="stand">Leave this seat</button>';
      else if (s.empty || s.bot) {
        opts = '<button class="btn small primary" data-do="sit" data-seat="' + i + '">Sit here</button>' +
          room.levels.map(function (l) {
            return '<button class="btn small' + (s.bot === l ? " primary" : "") + '" data-do="bot" data-seat="' + i + '" data-level="' + l + '">Computer: ' + G.cap(l) + "</button>";
          }).join("") + (s.bot ? '<button class="btn small quiet" data-do="bot" data-seat="' + i + '" data-level="">Remove computer</button>' : "");
      }
      return '<div class="seat">' + (ui && ui.chip ? ui.chip(i) : "") + '<span class="who"><span class="n">' +
        (s.empty ? '<span style="color:var(--faint)">Empty</span>' : G.esc(s.bot ? "Computer" : s.name) + (s.you ? " (you)" : "")) +
        '</span><span class="meta">' + G.esc(s.label) + (s.bot ? " &middot; " + s.bot : "") + '</span></span><div class="opts">' + opts + "</div></div>";
    }).join("");
    var full = room.seats.filter(function (s) { return !s.empty; }).length;
    var can = you !== null && full >= room.min;
    return '<div class="panel waiting" style="max-width:640px;margin:0 auto;display:flex;flex-direction:column;gap:10px">' +
      '<p class="status">Waiting for players</p><p class="sub">On another tablet, open Games and tap <b>' + code +
      "</b>, or fill a seat with the computer here." + (room.fill ? " Seats still empty at the start are played by the computer." : "") + "</p>" + seats +
      '<div class="actions"><button class="btn primary" data-do="start"' + (can ? "" : " disabled") + ">Start the game</button>" +
      '<a class="btn quiet" href="/games/">Back to the games</a><button class="btn quiet danger" data-do="close">Close this game</button></div>' +
      '<p class="err">' + G.esc(err) + "</p></div>";
  }

  function sideHTML(room, g) {
    var you = view.you, st = ui.status(g, you, room);
    var h = room.seats.map(function (s, i) { return s.empty ? "" : seatHTML(s, i, room, g); }).join("");
    h += '<div class="panel" style="display:flex;flex-direction:column;gap:6px"><span class="status' + (st.you ? " you" : "") + '">' +
      G.esc(st.text) + "</span>" + (st.sub ? '<span class="sub">' + G.esc(st.sub) + "</span>" : "") + (ui.info ? ui.info(g) : "") + "</div>";
    if (room.status === "over") {
      var r = g.result, ws = r.winners || (r.winner === null ? [] : [r.winner]);
      var names = ws.map(function (w) { return room.seats[w].bot ? "The computer" : room.seats[w].name; });
      var txt = r.headline ? r.headline : r.solo ? "Game over: " + (r.totals ? r.totals[0] : "") + " points" : !ws.length ? "It's a draw" : ws.length > 1 && !g.teams ? "A tie: " + names.join(" & ") : ws.indexOf(you) >= 0 ? (ws.length > 1 ? "You and your partner win!" : "You win!") :
        names.join(" & ") + (ws.length > 1 ? " win" : " wins");
      h += '<div class="banner"><span class="big">' + G.esc(txt) + '</span><span class="sub">' + G.esc(r.why) + "</span>" +
        '<div class="actions">' + (you !== null ? '<button class="btn primary" data-do="rematch">Play again</button>' : "") +
        '<a class="btn" href="/games/">Back to the games</a></div></div>';
    } else if (you !== null) {
      if (g.draw_offer !== null && g.draw_offer !== undefined && g.draw_offer !== you) {
        h += '<div class="banner"><span class="sub">Your opponent offers a draw.</span><div class="actions">' +
          '<button class="btn primary" data-act="accept_draw">Accept draw</button><button class="btn" data-act="decline_draw">Keep playing</button></div></div>';
      } else if (confirmResign) {
        h += '<div class="confirm">Resign this game? <button class="btn small danger" data-act="resign">Yes, resign</button>' +
          '<button class="btn small" data-do="noresign">Cancel</button></div>';
      } else {
        var two = room.seats.filter(function (s) { return !s.empty; }).length === 2;
        var draw = ui.draws === false ? "" : g.draw_offer === you ? '<span class="sub">Draw offered&hellip;</span>' :
          '<button class="btn small" data-act="offer_draw">Offer a draw</button>';
        var resign = two && ui.resign !== false ? '<button class="btn small quiet danger" data-do="resign">Resign</button>' : "";
        if (draw || resign) h += '<div class="actions">' + draw + resign + "</div>";
      }
    } else {
      h += '<p class="note">You\'re watching this game.</p>';
    }
    h += '<p class="err">' + G.esc(err) + "</p>";
    return h;
  }

  function render() {
    if (!view || view.gone || !ui) return;
    var room = view.room, g = view.game;
    if (room.status === "waiting" || !g) {
      boardEl = sideEl = null;
      app.innerHTML = waitingHTML(room);
      return;
    }
    var L = boardSize();
    if (!boardEl || !document.body.contains(boardEl)) {
      app.innerHTML = '<div class="room"><div class="boardwrap"></div><div class="side"></div></div>';
      boardEl = app.querySelector(".boardwrap");
      sideEl = app.querySelector(".side");
      ui.mount(boardEl, { send: send });
    }
    var beside = L.landscape && !ui.fullWidth;
    app.firstChild.className = "room" + (beside ? " landscape" : "") + (ui.fullWidth ? " full" : "");
    sideEl.style.width = beside ? "" : (ui.fullWidth ? "" : Math.min(L.size, 560) + "px");
    ui.update(g, view.you, L.size, L, room);
    sideEl.innerHTML = sideHTML(room, g);
  }

  app.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-do],[data-act]");
    if (!b || b.disabled) return;
    var d = b.getAttribute("data-do"), a = b.getAttribute("data-act");
    if (a) { confirmResign = false; send({ type: a }).catch(function () {}); return; }
    if (d === "resign") { confirmResign = true; render(); return; }
    if (d === "noresign") { confirmResign = false; render(); return; }
    var seat = b.hasAttribute("data-seat") ? parseInt(b.getAttribute("data-seat"), 10) : null;
    if (d === "sit") myName(function (n) { act("sit", { seat: seat, name: n }).catch(function () {}); });
    else if (d === "bot") act("bot", { seat: seat, level: b.getAttribute("data-level") || null }).catch(function () {});
    else if (d === "close") act("close").then(function () { location.href = "/games/"; }).catch(function () {});
    else act(d).catch(function () {});
  });

  /* ---------------- live updates */
  function reconnect() {
    if (es) es.close();
    es = new EventSource("/api/games/room/" + code + "/events?token=" + encodeURIComponent(token));
    es.onmessage = function (e) {
      clearTimeout(lostTimer); lostTimer = null;
      offline.className = "offline";
      try { show(JSON.parse(e.data)); } catch (x) {}
    };
    es.onerror = function () {
      if (!lostTimer) lostTimer = setTimeout(function () { offline.className = "offline show"; }, 4000);
    };
  }
  reconnect();
  window.addEventListener("resize", render);
  window.addEventListener("hashchange", function () { location.reload(); });
  // a tablet waking from sleep may hold a dead stream: start a fresh one
  document.addEventListener("visibilitychange", function () { if (!document.hidden) reconnect(); });
})();
