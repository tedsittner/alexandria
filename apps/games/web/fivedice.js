/* Five Dice table for the room page. The Pi rolls the dice and works out what each box would score
   (rules/fivedice.py, joker rules included); this page shows dice and score card and sends taps. */
(function () {
  var PIPS = { 1: [5], 2: [1, 9], 3: [1, 5, 9], 4: [1, 3, 7, 9], 5: [1, 3, 5, 7, 9], 6: [1, 3, 4, 6, 7, 9] };
  var UPPER = ["ones", "twos", "threes", "fours", "fives", "sixes"];
  var el, ctx, g = null, you = null, room = null, L = null;
  var held = [false, false, false, false, false], pick = null, lastRoll = -1, lastKey = "", busy = false, anim = false;

  function nameOf(s) {
    if (s === you) return "You";
    var x = room.seats[s];
    return x ? (x.bot ? "Computer" + (g.n > 2 ? " " + (s + 1) : "") : x.name) : "Player " + (s + 1);
  }
  function die(v, i, cls) {
    var face = "";
    for (var k = 1; k <= 9; k++) face += '<span class="pip' + (v && PIPS[v].indexOf(k) >= 0 ? " on" : "") + '"></span>';
    return '<span class="die' + (v ? "" : " blank") + (cls || "") + '" data-die="' + i + '">' + face + "</span>";
  }
  function myTurn() { return you !== null && g.turn === you && !g.result; }

  function diceHTML() {
    var mine = myTurn(), o = '<div class="dice">';
    for (var i = 0; i < 5; i++) {
      var h = mine ? held[i] : g.held[i] && g.rolls > 0 && g.rolls < 3;
      var cls = (h ? " held" : "") + (mine && g.rolls > 0 && g.rolls < 3 ? " tap" : "") + (anim && !g.held[i] ? " rolling" : "");
      o += '<span class="dwrap">' + die(g.dice[i], i, cls) + '<span class="hl">' + (h ? "HELD" : "") + "</span></span>";
    }
    o += "</div>";
    var btn = "";
    if (mine) {
      if (g.rolls === 0) btn = '<button class="btn primary" data-yact="roll">Roll the dice</button>';
      else if (g.rolls < 3) btn = '<button class="btn primary" data-yact="roll"' + (held.every(Boolean) ? " disabled" : "") + ">Roll again &middot; " + g.rolls_left + " left</button>";
      else btn = '<button class="btn" disabled>Pick a box on the card</button>';
      if (pick) btn += '<button class="btn primary" data-yact="score">Score ' + g.options[pick] + " in " + G.esc(g.labels[pick]) + "</button>";
    }
    var tip = mine ? (g.rolls === 0 ? "Your turn: roll" : g.rolls < 3 ? "Tap dice to hold them, then roll again or pick a box" : "Last roll: pick a box") :
      (g.result ? "" : G.esc(nameOf(g.turn)) + (g.rolls ? " rolled " + g.rolls + " of 3" : " is up"));
    return '<div class="ydice">' + o + '<div class="ybtns">' + btn + '</div><span class="ytip">' + tip + "</span>" + lastHTML() + "</div>";
  }
  function lastHTML() {
    var l = g.last;
    if (!l) return "";
    return '<span class="ylast">' + G.esc(nameOf(l.seat)) + " scored <b>" + l.pts + "</b> in " + G.esc(g.labels[l.cat]) +
      (l.ybonus ? " + Five-of-a-kind bonus 100!" : "") + "</span>";
  }

  function sheetHTML() {
    var n = g.n, cur = g.result ? -1 : g.turn;
    var head = '<tr><th></th>' + range(n).map(function (s) {
      return '<th class="' + (s === cur ? "cur" : "") + (s === you ? " me" : "") + '">' + G.esc(nameOf(s)) + "</th>";
    }).join("") + "</tr>";
    function row(cat) {
      var cells = range(n).map(function (s) {
        var v = g.sheets[s][cat];
        if (v !== null) return '<td class="done' + (g.last && g.last.seat === s && g.last.cat === cat ? " fresh" : "") + '">' + v + "</td>";
        if (s === cur && g.options[cat] !== undefined) {
          var p = g.options[cat];
          return '<td class="opt' + (s === you ? " tap" : "") + (pick === cat && s === you ? " pick" : "") + (p ? "" : " zero") + '" data-cat="' + cat + '">' + p + "</td>";
        }
        return "<td></td>";
      }).join("");
      return '<tr><th class="lbl">' + G.esc(g.labels[cat]) + "</th>" + cells + "</tr>";
    }
    function sum(label, key, cls, fmt) {
      return '<tr class="sum ' + (cls || "") + '"><th class="lbl">' + label + "</th>" + range(n).map(function (s) {
        var t = g.totals[s];
        return "<td>" + (fmt ? fmt(t, s) : t[key]) + "</td>";
      }).join("") + "</tr>";
    }
    var upperRows = UPPER.map(row).join("");
    var lowerRows = g.cats.slice(6).map(row).join("");
    return '<table class="ysheet">' + head + upperRows +
      sum("Upper (35 at 63)", "upper", "", function (t) { return t.upper + (t.bonus ? ' <span class="bon">+35</span>' : '<span class="need">/63</span>'); }) +
      lowerRows +
      sum("Five-of-a-kind bonus", "ybonus", "", function (t) { return t.ybonus || ""; }) +
      sum("Total", "total", "grand") + "</table>";
  }
  function range(n) { var a = []; for (var i = 0; i < n; i++) a.push(i); return a; }

  function draw() {
    var land = L.landscape;
    var w = Math.max(300, Math.min(L.width, land ? 900 : 640));
    el.style.width = w + "px";
    el.className = "yz" + (land ? " land" : "") + (land && L.height < 640 ? " compact" : "");
    var dsize = land ? Math.max(44, Math.min(64, Math.floor((L.height - 150) / 3.6))) : Math.max(44, Math.min(72, Math.floor((w - 40) / 5.6)));
    el.style.setProperty("--d", dsize + "px");
    el.innerHTML = diceHTML() + '<div class="ysheetwrap">' + sheetHTML() + "</div>";
  }

  function send(a) {
    busy = true;
    return ctx.send(a).then(function () { busy = false; }, function () { busy = false; draw(); });
  }

  window.GAME_UI.fivedice = {
    draws: false,
    chip: function (i) { return '<span class="gchip" style="background:' + ["#F0A93B", "#6FB3E8", "#8FCFA4", "#E2645A"][i] + '"></span>'; },
    seatExtra: function (i) {
      if (!g || i >= g.n) return "";
      return '<span class="xb"><span class="badge">' + g.totals[i].total + " PTS</span></span>";
    },
    mount: function (container, c) {
      ctx = c;
      container.innerHTML = '<div class="yz"></div>';
      el = container.firstChild;
      el.addEventListener("click", function (ev) {
        if (busy || !myTurn()) return;
        var b = ev.target.closest("[data-yact]");
        if (b) {
          if (b.disabled) return;
          if (b.getAttribute("data-yact") === "roll") { pick = null; send({ type: "roll", held: held.slice() }); }
          else if (pick) send({ type: "score", cat: pick });
          return;
        }
        var d = ev.target.closest(".die.tap");
        if (d) { var i = +d.getAttribute("data-die"); held[i] = !held[i]; draw(); return; }
        var cell = ev.target.closest("td.tap");
        if (cell) {
          var cat = cell.getAttribute("data-cat");
          if (pick === cat) { send({ type: "score", cat: cat }); return; }   // second tap scores it
          pick = cat; draw();
        }
      });
    },
    update: function (view, seat, px, layout, rm) {
      g = view; you = seat; L = layout; room = rm;
      var key = view.turn + "|" + view.rollid + "|" + seat;
      if (key !== lastKey) {
        held = view.rolls > 0 && view.rolls < 3 ? view.held.slice() : [false, false, false, false, false];
        pick = null;
      }
      lastKey = key;
      if (view.rollid !== lastRoll && lastRoll !== -1 && view.rolls > 0) {
        anim = true;
        setTimeout(function () { anim = false; if (g) draw(); }, 450);
      }
      lastRoll = view.rollid;
      draw();
    },
    status: function (v, seat, rm) {
      g = v; you = seat; room = rm;
      if (rm.status === "over") return { text: "Game over" };
      if (v.turn === seat) return { text: "Your turn", you: true, sub: "Round " + v.round + " of 13" };
      return { text: nameOf(v.turn) + "'s turn", sub: "Round " + v.round + " of 13" };
    },
    info: function () { return ""; }
  };
})();
