/* Lobby: every game as a small tile, grouped by kind. Tap a tile to choose how to play (alone, with people on
   other tablets, or against the computer at a level) and start. Games already on the Pi are listed beside. */
(function () {
  var nameEl = document.getElementById("name"), errEl = document.getElementById("err");
  var CATS = [["board", "Board"], ["tiles", "Tiles"], ["cards", "Cards"], ["dice", "Dice"], ["words", "Words"], ["puzzles", "Puzzles"]];
  var GAMES = [], cat = G.store("alx.games.cat") || "";
  nameEl.value = G.name();
  nameEl.addEventListener("input", function () { G.store("alx.games.name", nameEl.value.trim()); });

  function go(code, token) {
    if (token) G.setToken(code, token);
    location.href = "/games/room/#" + code;
  }
  function players(g) {
    if (g.seats[1] === 1) return "Solo";
    if (g.fill) return "1–" + g.seats[1] + " people";
    var lo = Math.max(g.seats[0] === 1 ? 1 : 2, g.seats[0]);
    return g.seats[0] === g.seats[1] ? g.seats[0] + " players" : lo + "–" + g.seats[1] + " players";
  }
  function tile(g) {
    return '<button type="button" class="gtile g-' + g.category + '" data-open="' + g.id + '"><span class="gt">' + G.esc(g.title) +
      '</span><span class="gm">' + players(g) + (g.levels.length ? " &middot; vs computer" : "") + "</span></button>";
  }
  function draw() {
    document.getElementById("cats").innerHTML = '<button type="button" data-cat="" aria-pressed="' + (!cat) + '">All ' + GAMES.length + "</button>" +
      CATS.map(function (c) {
        var n = GAMES.filter(function (g) { return g.category === c[0]; }).length;
        return n ? '<button type="button" data-cat="' + c[0] + '" aria-pressed="' + (cat === c[0]) + '">' + c[1] + " " + n + "</button>" : "";
      }).join("");
    document.getElementById("games").innerHTML = CATS.filter(function (c) { return !cat || c[0] === cat; }).map(function (c) {
      var list = GAMES.filter(function (g) { return g.category === c[0]; });
      return list.length ? '<h2 class="label">' + c[1].toUpperCase() + '</h2><div class="gtiles">' + list.map(tile).join("") + "</div>" : "";
    }).join("");
  }

  // ---- the sheet: how to play this game
  function sheet(g) {
    var old = document.getElementById("gsheet");
    if (old) old.remove();
    var box = document.createElement("div");
    box.id = "gsheet"; box.className = "rulesheet";
    var solo = g.seats[0] === 1 && !g.fill && g.seats[1] > 1;
    var o = '<div class="rs-panel gs-panel" role="dialog" aria-modal="true" aria-labelledby="gs-t"><div class="rs-head"><span class="h1" id="gs-t">' + G.esc(g.title) + '</span>' +
      '<button class="btn" data-close="1">Close</button></div><div class="rs-body gs-body"><p class="gs-blurb">' + G.esc(g.blurb) + "</p>" +
      '<label class="gs-name"><span>Your name</span><input id="gs-name" maxlength="20" autocomplete="off" placeholder="Type your name" value="' + G.esc(nameEl.value.trim()) + '"></label>';
    if (g.seats[1] === 1) {
      o += '<div class="gs-row"><button class="btn primary gs-big" data-m="solo"><b>Play</b><span>Just you, on this tablet</span></button></div>';
    } else {
      o += '<div class="gs-row"><button class="btn primary gs-big" data-m="people"><b>Play with people</b><span>' +
        (g.fill ? "Up to " + g.seats[1] + " people, one tablet each. The computer plays any empty seat."
          : players(g) + ", one tablet each. The others join from this page.") + "</span></button>" +
        (solo ? '<button class="btn gs-big" data-m="solo"><b>Play alone</b><span>Just you, on this tablet</span></button>' : "") + "</div>";
      if (g.levels.length) o += '<h3>Against the computer</h3><div class="gs-row gs-levels">' + g.levels.map(function (l) {
        return '<button class="btn gs-lvl" data-m="computer" data-l="' + l + '">' + G.cap(l) + "</button>";
      }).join("") + "</div>";
    }
    o += '<p class="err" id="gs-err"></p><div class="gs-foot"><button class="btn quiet" data-rules="' + g.id + '">How to play</button></div></div></div>';
    box.innerHTML = o;
    document.body.appendChild(box);
    var nm = box.querySelector("#gs-name"), err = box.querySelector("#gs-err"), busy = false;
    function close() { box.remove(); document.removeEventListener("keydown", onKey); }
    function onKey(e) { if (e.key === "Escape") close(); }
    document.addEventListener("keydown", onKey);
    nm.addEventListener("input", function () { nameEl.value = nm.value; G.store("alx.games.name", nm.value.trim()); });
    box.addEventListener("click", function (e) {
      if (e.target === box || e.target.closest("[data-close]")) { close(); return; }
      var r = e.target.closest("[data-rules]");
      if (r) { G.showRules(g.id); return; }
      var b = e.target.closest("button[data-m]");
      if (!b || busy) return;
      var n = nm.value.trim();
      if (!n) { err.textContent = "Type your name first, so the others know who's playing."; nm.focus(); return; }
      G.store("alx.games.name", n); nameEl.value = n;
      busy = true; err.textContent = "Starting…";
      G.api("rooms", { game: g.id, name: n, mode: b.getAttribute("data-m"), level: b.getAttribute("data-l") })
        .then(function (d) { go(d.code, d.token); })
        .catch(function (x) { busy = false; err.textContent = x.message; });
    });
    var first = box.querySelector(nm.value ? "button[data-m]" : "#gs-name");
    if (first) first.focus();
  }

  G.api("info").then(function (d) {
    GAMES = d.games;
    if (cat && !GAMES.some(function (g) { return g.category === cat; })) cat = "";
    draw();
  }).catch(function (e) { document.getElementById("games").innerHTML = ""; errEl.textContent = e.message; });

  document.getElementById("cats").addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-cat]");
    if (!b) return;
    cat = b.getAttribute("data-cat"); G.store("alx.games.cat", cat); draw();
  });
  document.getElementById("games").addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-open]");
    if (!b) return;
    var g = GAMES.filter(function (x) { return x.id === b.getAttribute("data-open"); })[0];
    if (g) sheet(g);
  });

  // ---- games already on the Pi
  var roomsEl = document.getElementById("rooms"), sec = document.getElementById("roomsec");
  function ago(t) {
    var s = Math.max(0, Date.now() / 1000 - t);
    return s < 60 ? "just now" : s < 3600 ? Math.round(s / 60) + " min ago" : Math.round(s / 3600) + " h ago";
  }
  function refresh() {
    G.api("rooms").then(function (d) {
      var mine = G.tokens();
      sec.classList.toggle("has", d.rooms.length > 0);
      if (!d.rooms.length) { roomsEl.innerHTML = '<p class="note">No games yet. Tap a game to start one.</p>'; return; }
      roomsEl.innerHTML = d.rooms.map(function (r) {
        var people = r.seats.filter(function (s) { return !s.empty && !s.bot; }), bots = r.seats.filter(function (s) { return s.bot; });
        var who = people.map(function (s) { return '<span class="dot' + (s.online ? " on" : "") + '"></span>' + G.esc(s.name); })
          .concat(bots.length ? [(bots.length > 1 ? bots.length + " computers" : "Computer") + " (" + bots[0].bot + ")"] : []).join(" &nbsp;vs&nbsp; ");
        var free = r.seats.filter(function (s) { return s.empty; }).length;
        var state = r.status === "waiting" ? (free ? free + " seat" + (free > 1 ? "s" : "") + " free" : "ready to start")
          : r.status === "playing" ? "playing" : "finished";
        return '<div class="roomrow' + (mine[r.code] ? " mine" : "") + '" data-code="' + r.code + '"><span class="code">' + r.code +
          '</span><span class="who">' + (who || "Empty") + '<span class="meta">' + G.esc(r.title) + " &middot; " + state +
          (mine[r.code] ? " &middot; yours" : "") + " &middot; " + ago(r.updated) + "</span></span><span>&rarr;</span></div>";
      }).join("");
    }).catch(function (e) { roomsEl.innerHTML = '<p class="err">' + G.esc(e.message) + "</p>"; });
  }
  roomsEl.addEventListener("click", function (ev) {
    var r = ev.target.closest(".roomrow");
    if (r) go(r.getAttribute("data-code"));
  });
  refresh();
  setInterval(function () { if (!document.hidden) refresh(); }, 3000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) refresh(); });
})();
