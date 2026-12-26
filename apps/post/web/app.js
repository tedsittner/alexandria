/* Alexandria mail and calendar (APP-18). One page: sign-in / lock, Mail, Calendar, Admin.
   Talks only to /api/post/ on the Pi. The idle lock and borrowing rules are enforced by the Pi; this page just notices
   when they apply so the PIN pad appears without waiting for a failed request. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var S = { st: null, tab: "mail", lastAct: Date.now(), lastTouch: 0, threads: [], usage: null, unread: 0,
            mailView: "list", threadId: null, thread: null, draft: null, gateMode: null, gateUser: null,
            cal: null, upcoming: null, shownDue: {}, es: null, busy: false };
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                "November", "December"];
  var DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  var HOUSE_COLOR = "#d9a646";

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function h(html) { var t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; }
  function initial(name) { return esc((name || "?").trim().charAt(0).toUpperCase()); }
  function dot(p, big) {
    return '<span class="dot" style="background:' + esc(p.color) + '">' + initial(p.name) + "</span>";
  }
  function toast(msg) {
    var t = $("#toast"); t.textContent = msg; t.hidden = false;
    clearTimeout(toast.tm); toast.tm = setTimeout(function () { t.hidden = true; }, 3500);
  }
  function me() { return S.st && S.st.user; }
  function person(id) {
    var p = (S.st.people || []).filter(function (x) { return x.id === id; })[0];
    return p || { id: id, name: "Someone", color: "#7d8b9c" };
  }

  // ---------------------------------------------------------------- talking to the Pi
  function api(path, opt) {
    opt = opt || {};
    var init = { method: opt.method || (opt.body !== undefined || opt.raw ? "POST" : "GET"), credentials: "same-origin",
                 headers: { "X-Alx": "1" } };
    if (opt.raw) { init.body = opt.raw; init.headers["Content-Type"] = opt.type || "application/octet-stream"; }
    else if (opt.body !== undefined) { init.body = JSON.stringify(opt.body); init.headers["Content-Type"] = "application/json"; }
    return fetch("/api/post/" + path, init).then(function (r) {
      return r.json().catch(function () { return { error: "The Pi sent an unreadable answer (" + r.status + ")." }; })
        .then(function (j) {
          if (r.status === 401 && path !== "state") { loadState(); }
          if (!r.ok) { var e = new Error(j.error || ("Error " + r.status)); e.status = r.status; e.data = j; throw e; }
          return j;
        });
    }, function () { throw new Error("Can't reach the library. Are you on its WiFi?"); });
  }

  function loadState() {
    return api("state").then(function (st) {
      var was = S.st;
      S.st = st;
      if (st.idle != null) S.lastAct = Date.now() - st.idle * 1000;
      var open = st.user && !st.locked;
      var changed = !was || !was.user || !st.user || was.user.id !== st.user.id || was.locked !== st.locked;
      if (changed) { S.thread = null; S.threadId = null; S.mailView = "list"; S.draft = null; S.shownDue = {}; }
      render(changed);
      if (open) { openStream(); if (changed) { refreshAll(); } }
      else closeStream();
    }).catch(function (e) {
      $("#gate").hidden = false; $("#app").hidden = true;
      $("#gate").innerHTML = '<div class="card"><h2>Can\'t reach Mail</h2><p class="muted">' + esc(e.message) +
        '</p><button class="btn" type="button" id="retry">Try again</button></div>';
      $("#retry").onclick = loadState;
    });
  }

  function refreshAll() {
    refreshMail();
    refreshReminders();
    if (S.tab === "calendar") loadCal();
    if (S.tab === "admin") loadAdmin();
  }

  // live updates
  function openStream() {
    if (S.es || !window.EventSource) return;
    var es = new EventSource("/api/post/stream");
    S.es = es;
    es.onmessage = function (ev) {
      if (ev.data === "mail") { refreshMail(); if (S.threadId && S.mailView === "thread") openThread(S.threadId, true); }
      if (ev.data === "cal") { if (S.tab === "calendar") loadCal(); refreshReminders(); }
    };
    es.onerror = function () {
      if (es.readyState === 2) { S.es = null; setTimeout(function () { if (me() && !S.st.locked) openStream(); }, 10000); }
    };
  }
  function closeStream() { if (S.es) { S.es.close(); S.es = null; } }

  // ---------------------------------------------------------------- activity and the idle lock
  function activity() {
    S.lastAct = Date.now();
    if (me() && !S.st.locked && Date.now() - S.lastTouch > 60000) {
      S.lastTouch = Date.now();
      api("touch", { body: {} }).catch(function () {});
    }
  }
  ["pointerdown", "keydown", "wheel", "touchstart"].forEach(function (ev) {
    window.addEventListener(ev, activity, { passive: true, capture: true });
  });
  setInterval(function () {
    var st = S.st;
    if (!st || !st.user || st.locked) return;
    var idle = (Date.now() - S.lastAct) / 1000;
    if (idle > st.lock_idle || (st.borrowed && idle > st.borrow_idle)) loadState();
  }, 10000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) loadState(); });
  setInterval(function () { if (me() && !S.st.locked) { refreshReminders(); refreshMail(); } }, 60000);

  // ---------------------------------------------------------------- top bar and gate
  function render(changed) {
    var st = S.st, u = st.user, who = $("#who");
    if (u) {
      var tag = st.locked ? "locked" : st.borrowed ? "borrowing" : "";
      who.innerHTML = dot(u) + '<span class="nm">' + esc(u.name) + "</span>" + (tag ? '<span class="tag">' + tag + "</span>" : "");
      who.hidden = false;
    } else who.hidden = true;
    var gateNeeded = !st.https || st.setup || !u || st.locked || S.gateMode === "switch";
    $("#gate").hidden = !gateNeeded;
    $("#app").hidden = gateNeeded;
    $("#reminders").hidden = gateNeeded || !$("#reminders").children.length;
    if (gateNeeded) return renderGate();
    $("#admintab").hidden = !u.admin;
    if (!u.admin && S.tab === "admin") S.tab = "mail";
    showTab(S.tab, !changed);
  }

  function renderGate() {
    var st = S.st, g = $("#gate");
    if (!st.https) {
      var url = "https://alexandria.lan/mail/" + location.hash;
      g.innerHTML = '<div class="card"><h2>Open the secure address</h2><p class="muted">Mail and Calendar ask for your PIN, ' +
        "so they only work on the https address, where nobody else on the library WiFi can read it.</p>" +
        '<p><a class="btn primary" href="' + esc(url) + '">Open https://alexandria.lan/mail/</a></p>' +
        '<p class="muted small">If this device warns about the address, it needs the library\'s certificate first: ' +
        '<a href="/ca/">install it here</a>.</p></div>';
      return;
    }
    if (st.setup) {
      g.innerHTML = '<div class="card"><h2>No accounts yet</h2><p class="muted">Make the first (admin) account on the Pi:</p>' +
        '<p class="panel" style="text-align:left;font-family:monospace;font-size:14px">bash ~/post/post-setup.sh --add-admin alex "Alex"</p>' +
        '<button class="btn" type="button" id="retry">Done, check again</button></div>';
      $("#retry").onclick = loadState;
      return;
    }
    if (st.user && st.locked && S.gateMode !== "people" && S.gateMode !== "switch") return pinScreen(st.user, "locked");
    if (S.gateUser) return pinScreen(S.gateUser, "signin");
    var title = S.gateMode === "switch" ? "Switch person" : "Who's using this?";
    g.innerHTML = '<div class="card"><h2>' + title + '</h2><p class="muted">Tap your name, then enter your PIN.</p>' +
      '<div class="people"></div>' +
      (S.gateMode === "switch" || (st.user && st.locked) ? '<button class="link" type="button" id="back">Cancel</button>' : "") + "</div>";
    var box = $(".people", g);
    st.people.forEach(function (p) {
      var b = h('<button type="button" class="person">' + dot(p) + "<span>" + esc(p.name) + "</span></button>");
      b.onclick = function () { S.gateUser = p; renderGate(); };
      box.appendChild(b);
    });
    var back = $("#back");
    if (back) back.onclick = function () { S.gateMode = null; S.gateUser = null; render(); };
  }

  function pinScreen(user, mode) {
    var g = $("#gate"), pin = "";
    var dev = S.st.device, borrowedNote = "";
    if (mode === "signin" && dev && dev.owner && dev.owner.id !== user.id)
      borrowedNote = '<p class="muted small">This is ' + esc(dev.owner.name) + "'s tablet. It goes back to them after " +
        Math.round(S.st.borrow_idle / 60) + " minutes without use, or when you tap Done.</p>";
    g.innerHTML = '<div class="card">' + '<div style="display:flex;justify-content:center">' +
      dot(user).replace('class="dot"', 'class="dot" style="width:56px;height:56px;font-size:24px;background:' + esc(user.color) + '"') +
      "</div><h2>" + (mode === "locked" ? "Locked · " : "") + esc(user.name) + "</h2>" +
      '<p class="muted">Enter your PIN.</p><div class="pin" aria-live="polite"></div><p class="err" id="pinerr"></p>' +
      '<div class="pad"></div>' + borrowedNote +
      '<button class="link" type="button" id="other">' + (mode === "locked" ? "Someone else" : "Back") + "</button></div>";
    var dots = $(".pin", g), err = $("#pinerr"), pad = $(".pad", g);
    function draw() { dots.innerHTML = pin.split("").map(function () { return '<i class="on"></i>'; }).join("") || "<i></i><i></i><i></i><i></i>"; }
    function press(k) {
      if (S.busy) return;
      err.textContent = "";
      if (k === "C") pin = pin.slice(0, -1);
      else if (k === "OK") return submit();
      else if (pin.length < 12) pin += k;
      draw();
    }
    function submit() {
      if (pin.length < 4) { err.textContent = "A PIN is at least 4 digits."; return; }
      S.busy = true;
      api("signin", { body: { user: user.id, pin: pin } }).then(function () {
        S.busy = false; S.gateMode = null; S.gateUser = null; S.lastTouch = Date.now(); S.lastAct = Date.now();
        document.removeEventListener("keydown", keys);
        loadState();
      }, function (e) { S.busy = false; pin = ""; draw(); err.textContent = e.message; });
    }
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "OK"].forEach(function (k) {
      var b = h('<button type="button">' + (k === "C" ? "Clear" : k === "OK" ? "OK" : k) + "</button>");
      if (k === "C" || k === "OK") b.className = "txt";
      if (k === "OK") { b.style.color = "var(--ink)"; b.style.fontWeight = "700"; }
      b.onclick = function () { press(k); };
      pad.appendChild(b);
    });
    function keys(e) {
      if ($("#gate").hidden) { document.removeEventListener("keydown", keys); return; }
      if (/^[0-9]$/.test(e.key)) press(e.key);
      else if (e.key === "Backspace") press("C");
      else if (e.key === "Enter") press("OK");
    }
    document.removeEventListener("keydown", pinScreen.keys || function () {});
    pinScreen.keys = keys;
    document.addEventListener("keydown", keys);
    $("#other").onclick = function () {
      document.removeEventListener("keydown", keys);
      S.gateUser = null; S.gateMode = mode === "locked" ? "people" : S.gateMode; renderGate();
    };
    draw();
  }

  // the person menu
  $("#who").onclick = function () {
    var st = S.st, u = st.user, dev = st.device;
    var items = [];
    if (!st.locked) items.push(["switch", "Switch person"], ["lock", "Lock now"]);
    if (st.borrowed && dev && dev.owner) items.push(["done", "Done: back to " + dev.owner.name]);
    else if (!(dev && dev.owner)) items.push(["done", "Sign out"]);
    sheet('<h2>' + esc(u.name) + '</h2><p class="muted small">' + (dev && dev.owner ? "This is " + esc(dev.owner.name) +
      "'s device." : "This device has no owner. An admin can give it one on the Admin tab.") +
      " Mail and Calendar lock after " + Math.round(st.lock_idle / 60) + " minutes without use.</p>" +
      '<div class="menu">' + items.map(function (i) { return '<button type="button" data-a="' + i[0] + '">' + esc(i[1]) + "</button>"; }).join("") +
      '<button type="button" data-a="close">Cancel</button></div>', function (box, close) {
      box.addEventListener("click", function (e) {
        var a = e.target.closest("button[data-a]"); if (!a) return;
        close();
        if (a.dataset.a === "switch") { S.gateMode = "switch"; S.gateUser = null; render(); }
        if (a.dataset.a === "lock") api("lock", { body: {} }).then(loadState);
        if (a.dataset.a === "done") api("done", { body: {} }).then(loadState);
      });
    });
  };

  // ---------------------------------------------------------------- sheets
  function sheet(html, setup) {
    var m = $("#menu");
    m.innerHTML = '<div class="box" role="dialog" aria-modal="true">' + html + "</div>";
    m.hidden = false;
    var box = $(".box", m);
    function close() { m.hidden = true; m.innerHTML = ""; }
    m.onclick = function (e) { if (e.target === m) close(); };
    if (setup) setup(box, close);
    return close;
  }
  function confirmSheet(title, text, yes, danger) {
    return new Promise(function (res) {
      sheet("<h2>" + esc(title) + '</h2><p class="muted">' + esc(text) + '</p><div class="row" style="justify-content:flex-end">' +
        '<button class="btn" type="button" data-n>Cancel</button><button class="btn ' + (danger ? "danger" : "primary") +
        '" type="button" data-y>' + esc(yes) + "</button></div>", function (box, close) {
        $("[data-n]", box).onclick = function () { close(); res(false); };
        $("[data-y]", box).onclick = function () { close(); res(true); };
      });
    });
  }
  function askSheet(title, label, opts) {
    opts = opts || {};
    return new Promise(function (res) {
      sheet("<h2>" + esc(title) + '</h2><label class="f">' + esc(label) + '<input id="askv" ' +
        (opts.pin ? 'inputmode="numeric" pattern="[0-9]*" autocomplete="off"' : "") + ' value="' + esc(opts.value || "") +
        '"></label><p class="err" id="askerr"></p><div class="row" style="justify-content:flex-end"><button class="btn" type="button" data-n>Cancel</button>' +
        '<button class="btn primary" type="button" data-y>Save</button></div>', function (box, close) {
        var inp = $("#askv", box); inp.focus();
        $("[data-n]", box).onclick = function () { close(); res(null); };
        function ok() {
          var v = inp.value.trim();
          if (opts.pin && !/^[0-9]{6,12}$/.test(v)) { $("#askerr", box).textContent = "A PIN is 6 to 12 digits."; return; }
          if (!v) return;
          close(); res(v);
        }
        $("[data-y]", box).onclick = ok;
        inp.onkeydown = function (e) { if (e.key === "Enter") ok(); };
      });
    });
  }

  // ---------------------------------------------------------------- tabs
  $("#tabs").onclick = function (e) {
    var b = e.target.closest("button[data-tab]"); if (!b) return;
    showTab(b.dataset.tab);
  };
  function showTab(tab, quiet) {
    S.tab = tab;
    $("#tabs").querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.tab === tab)); });
    ["mail", "calendar", "admin"].forEach(function (t) { $("#" + t).hidden = t !== tab; });
    if (location.hash !== "#" + tab) history.replaceState(null, "", "#" + tab);
    if (tab === "mail") renderMail();
    if (tab === "calendar") { if (!S.cal) initCal(); renderCal(); if (!quiet || !S.cal.loaded) loadCal(); }
    if (tab === "admin") loadAdmin();
  }
  if (/^#(mail|calendar|admin)$/.test(location.hash)) S.tab = location.hash.slice(1);

  // ---------------------------------------------------------------- mail
  function when(t) {
    var d = new Date(t * 1000), n = new Date();
    if (d.toDateString() === n.toDateString()) return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    if (d.getFullYear() === n.getFullYear()) return d.toLocaleDateString([], { month: "short", day: "numeric" });
    return d.toLocaleDateString();
  }
  function mb(b) {
    if (b >= 1073741824) return (b / 1073741824).toFixed(1) + " GB";
    if (b && b < 10485760) return (b / 1048576).toFixed(1) + " MB";
    return Math.round(b / 1048576) + " MB";
  }

  function refreshMail() {
    if (!me() || S.st.locked) return;
    api("mail/threads").then(function (j) {
      S.threads = j.threads; S.usage = j.usage;
      S.unread = j.threads.reduce(function (a, t) { return a + t.unread; }, 0);
      var u = $("#unread"); u.textContent = S.unread; u.hidden = !S.unread;
      document.title = (S.unread ? "(" + S.unread + ") " : "") + "Mail and Calendar · Alexandria";
      if (S.tab === "mail") renderList();
    }).catch(function () {});
  }

  function renderMail() {
    var v = $("#mail");
    if (!$(".mailgrid", v)) {
      v.innerHTML = '<div class="mailgrid"><div class="side"><div class="row spread" style="margin-bottom:10px">' +
        '<h2 style="margin:0">Conversations</h2><button class="btn primary" type="button" id="newmsg">New message</button></div>' +
        '<ul class="threads"></ul><div class="usage"></div></div><div class="main"></div></div>';
      $("#newmsg").onclick = function () { S.mailView = "compose"; S.threadId = null; S.draft = newDraft(); renderMail(); };
    }
    var wide = window.matchMedia("(min-width: 900px)").matches;
    $(".side", v).hidden = !wide && S.mailView !== "list";
    $(".main", v).hidden = !wide && S.mailView === "list";
    renderList();
    renderMain();
  }
  window.matchMedia("(min-width: 900px)").addEventListener("change", function () { if (S.tab === "mail" && me()) renderMail(); });

  function renderList() {
    var ul = $("#mail .threads"); if (!ul) return;
    if (!S.threads.length) ul.innerHTML = '<li class="empty">No conversations yet. Tap New message to write to someone in the household.</li>';
    else ul.innerHTML = S.threads.map(function (t) {
      return '<li><button type="button" class="thread' + (t.unread ? " unread" : "") + (t.id === S.threadId ? " sel" : "") +
        '" data-id="' + t.id + '"><span class="u' + (t.unread ? "" : " off") + '"></span><span class="w"><span class="subj">' +
        esc(t.subject) + "</span>" + esc(t["with"].join(", ") || "Just you") + '</span><span class="t">' + when(t.updated) +
        '</span><span class="s">' + esc(t.snippet) + "</span></button></li>";
    }).join("");
    ul.onclick = function (e) { var b = e.target.closest("[data-id]"); if (b) openThread(+b.dataset.id); };
    var u = S.usage, us = $("#mail .usage");
    if (u && us) us.innerHTML = "Your photos: " + mb(u.mine) + " of " + mb(u.user_quota) +
      '<div class="meter"><span style="width:' + Math.min(100, 100 * u.mine / u.user_quota).toFixed(1) + '%"></span></div>';
  }

  function renderMain() {
    var m = $("#mail .main"); if (!m) return;
    if (S.mailView === "compose") return renderCompose(m);
    if (S.mailView === "thread" && S.thread) return renderThread(m);
    m.innerHTML = '<div class="panel empty">Pick a conversation, or start a new message.</div>';
  }

  function openThread(id, quiet) {
    if (!quiet || S.threadId !== id) { S.threadId = id; S.mailView = "thread"; S.draft = S.draft && S.draft.thread === id ? S.draft : newDraft(id); }
    return api("mail/thread?id=" + id).then(function (j) {
      if (S.threadId !== id) return;
      if (!quiet || !S.thread || S.thread.id !== id) S.firstUnread = j.read_upto;
      S.thread = j;
      if (!quiet) renderMail(); else renderMain();
      refreshMail();
    }).catch(function (e) { toast(e.message); S.mailView = "list"; S.threadId = null; renderMail(); });
  }

  function newDraft(thread) { return { thread: thread || null, to: {}, subject: "", body: "", files: [] }; }

  function backBtn() { return '<button class="btn small" type="button" data-back>← Conversations</button>'; }
  function wireBack(box) {
    var b = $("[data-back]", box);
    if (b) { b.hidden = window.matchMedia("(min-width: 900px)").matches;
      b.onclick = function () { S.mailView = "list"; S.threadId = null; S.thread = null; renderMail(); }; }
  }

  function renderThread(m) {
    var t = S.thread, uid = me().id, keepScroll = m.querySelector(".msgs") && m.dataset.tid === String(t.id);
    var others = t.members.filter(function (p) { return p.id !== uid; }).map(function (p) { return esc(p.name); }).join(", ");
    var html = '<div class="panel convo"><div class="head"><div>' + backBtn() + "<h2>" + esc(t.subject) + '</h2><div class="muted small">With ' +
      (others || "just you") + '</div></div><button class="btn small danger" type="button" id="delthread">Delete</button></div><div class="msgs">';
    var marked = false;
    t.messages.forEach(function (msg) {
      var p = person(msg.sender), mine = msg.sender === uid;
      if (!marked && !mine && msg.id > S.firstUnread && S.firstUnread != null) { html += '<div class="newline">New</div>'; marked = true; }
      html += '<div class="msg' + (mine ? " me" : "") + '"><div class="by" style="color:' + esc(p.color) + '">' + esc(mine ? "You" : p.name) +
        '<span class="when">' + when(msg.created) + "</span></div>" + (msg.body ? '<div class="b">' + esc(msg.body) + "</div>" : "") +
        (msg.files.length ? '<div class="pics">' + msg.files.map(function (f) {
          return '<img loading="lazy" src="/api/post/mail/file?id=' + f + '" alt="Photo" data-full="' + f + '">'; }).join("") + "</div>" : "") +
        "</div>";
    });
    html += '</div><div class="composer"></div></div>';
    var draftText = S.draft && S.draft.thread === t.id ? S.draft.body : "";
    m.innerHTML = html;
    m.dataset.tid = t.id;
    wireBack(m);
    $(".msgs", m).onclick = function (e) { var i = e.target.closest("img[data-full]"); if (i) view(i.src); };
    $("#delthread").onclick = function () {
      confirmSheet("Delete this conversation?", "It goes from your list only. Once everyone in it has deleted it, its photos are removed from the Pi and stop counting against anyone's space.", "Delete", true)
        .then(function (y) { if (!y) return; api("mail/hide", { body: { thread: t.id } }).then(function () {
          S.mailView = "list"; S.threadId = null; S.thread = null; renderMail(); refreshMail(); toast("Deleted"); }, function (e) { toast(e.message); }); });
    };
    if (!S.draft || S.draft.thread !== t.id) S.draft = newDraft(t.id);
    S.draft.body = draftText || S.draft.body;
    composer($(".composer", m), S.draft, "Reply");
    var msgs = $(".msgs", m);
    if (!keepScroll) setTimeout(function () { var last = msgs.lastElementChild; if (last) last.scrollIntoView({ block: "nearest" }); }, 30);
  }

  function renderCompose(m) {
    var d = S.draft || (S.draft = newDraft()), uid = me().id;
    var others = S.st.people.filter(function (p) { return p.id !== uid; });
    m.innerHTML = '<div class="panel">' + backBtn() + '<h2>New message</h2><div class="muted small">To</div><div class="to">' +
      (others.length > 1 ? '<label><input type="checkbox" data-all> Everyone</label>' : "") +
      others.map(function (p) { return '<label>' + '<input type="checkbox" data-to="' + p.id + '"' + (d.to[p.id] ? " checked" : "") + "> " +
        dot(p) + esc(p.name) + "</label>"; }).join("") +
      (others.length ? "" : '<span class="muted">Nobody else has an account yet.</span>') +
      '</div><label class="f">Subject <span class="muted">(optional)</span><input id="subj" maxlength="200" value="' + esc(d.subject) + '"></label>' +
      '<div class="composer" style="border:0;padding:0"></div></div>';
    wireBack(m);
    var all = $("[data-all]", m), boxes = m.querySelectorAll("[data-to]");
    function sync() { if (all) all.checked = Array.prototype.every.call(boxes, function (b) { return b.checked; }); }
    boxes.forEach(function (b) { b.onchange = function () { d.to[b.dataset.to] = b.checked; sync(); }; });
    if (all) all.onchange = function () { boxes.forEach(function (b) { b.checked = all.checked; d.to[b.dataset.to] = all.checked; }); };
    sync();
    $("#subj", m).oninput = function (e) { d.subject = e.target.value; };
    composer($(".composer", m), d, "Send");
  }

  function composer(box, d, label) {
    box.innerHTML = '<label class="f">' + (d.thread ? "Reply" : "Message") + '<textarea rows="3" maxlength="20000"></textarea></label>' +
      '<div class="attach"></div><p class="err"></p><div class="row spread"><span><input type="file" accept="image/*" multiple hidden>' +
      '<button class="btn" type="button" data-pic>Add photos</button></span><button class="btn primary" type="button" data-send>' + label + "</button></div>";
    var ta = $("textarea", box), att = $(".attach", box), err = $(".err", box), send = $("[data-send]", box), fin = $("input[type=file]", box);
    ta.value = d.body;
    ta.oninput = function () { d.body = ta.value; };
    function drawFiles() {
      att.innerHTML = "";
      d.files.forEach(function (f, i) {
        var el = h('<div class="pv"><img alt=""><button type="button" aria-label="Remove photo">×</button>' +
          (f.state !== "done" ? '<span class="st">' + (f.state === "error" ? "Failed" : "Sending…") + "</span>" : "") + "</div>");
        $("img", el).src = f.url;
        $("button", el).onclick = function () { d.files.splice(i, 1); drawFiles(); };
        att.appendChild(el);
      });
      var waiting = d.files.some(function (f) { return f.state === "up"; });
      send.disabled = waiting;
      send.textContent = waiting ? "Sending photos…" : label;
    }
    drawFiles();
    $("[data-pic]", box).onclick = function () { fin.click(); };
    fin.onchange = function () {
      Array.prototype.forEach.call(fin.files, function (file) {
        var f = { state: "up", url: "", id: null };
        d.files.push(f);
        shrink(file).then(function (blob) {
          f.url = URL.createObjectURL(blob); drawFiles();
          return api("mail/upload", { raw: blob, type: "image/jpeg" });
        }).then(function (j) { f.id = j.id; f.state = "done"; drawFiles(); refreshMail(); },
          function (e) { f.state = "error"; err.textContent = e.message; drawFiles(); });
      });
      fin.value = "";
      drawFiles();
    };
    send.onclick = function () {
      err.textContent = "";
      var files = d.files.filter(function (f) { return f.state === "done"; }).map(function (f) { return f.id; });
      var body = { body: d.body, files: files };
      if (d.thread) body.thread = d.thread;
      else {
        body.to = Object.keys(d.to).filter(function (k) { return d.to[k]; }).map(Number);
        body.subject = d.subject;
        if (!body.to.length) { err.textContent = "Pick who it's for."; return; }
      }
      if (!d.body.trim() && !files.length) { err.textContent = "Write something or add a photo."; return; }
      send.disabled = true;
      api("mail/send", { body: body }).then(function (j) {
        S.draft = newDraft(j.thread);
        openThread(j.thread);
      }, function (e) { send.disabled = false; err.textContent = e.message; });
    };
  }

  // photos are made at most 1600 px on the long side and saved as JPEG before they leave the device;
  // that also drops the camera's location data
  function shrink(file) {
    return new Promise(function (res, rej) {
      if (!/^image\//.test(file.type) && !/\.(jpe?g|png|heic|webp|gif)$/i.test(file.name)) return rej(new Error("Only photos can be attached."));
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        var w = img.naturalWidth, hh = img.naturalHeight, k = Math.min(1, 1600 / Math.max(w, hh));
        var c = document.createElement("canvas");
        c.width = Math.round(w * k); c.height = Math.round(hh * k);
        var x = c.getContext("2d");
        x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height);
        x.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) {
          if (!b) return rej(new Error("This device couldn't read that photo."));
          if (b.size > 8 * 1048576) return rej(new Error("That photo is too big even after shrinking."));
          res(b);
        }, "image/jpeg", 0.82);
      };
      img.onerror = function () { URL.revokeObjectURL(url); rej(new Error("This device couldn't read that photo (" + file.name + ").")); };
      img.src = url;
    });
  }

  function view(src) {
    var v = $("#viewer"); $("img", v).src = src; v.hidden = false;
    v.onclick = function () { v.hidden = true; $("img", v).src = ""; };
  }

  // ---------------------------------------------------------------- calendar
  function pad2(n) { return (n < 10 ? "0" : "") + n; }
  function ymd(d) { return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()); }
  function parseYmd(s) { var p = s.split("-"); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function addDays(d, n) { var x = new Date(d); x.setDate(x.getDate() + n); return x; }
  function timeOf(s) {
    var hh = +s.slice(11, 13), mm = s.slice(14, 16);
    return (hh % 12 || 12) + ":" + mm + " " + (hh < 12 ? "AM" : "PM");
  }
  function niceDate(s) {
    return parseYmd(s.slice(0, 10)).toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
  }
  function evColor(e) { return e.cal === 0 ? HOUSE_COLOR : (me() ? me().color : "#6db3d9"); }

  function initCal() {
    var t = new Date();
    S.cal = { y: t.getFullYear(), m: t.getMonth(), sel: ymd(t), events: [], today: ymd(t), loaded: false };
  }
  function gridStart() { var f = new Date(S.cal.y, S.cal.m, 1); return addDays(f, -f.getDay()); }

  function loadCal() {
    if (!S.cal) initCal();
    var a = gridStart(), b = addDays(a, 42), key = S.cal.y + "-" + S.cal.m;
    return api("cal/events?from=" + ymd(a) + "&to=" + ymd(b)).then(function (j) {
      if (key !== S.cal.y + "-" + S.cal.m) return;
      S.cal.events = j.events; S.cal.today = j.today; S.cal.loaded = true;
      if (S.tab === "calendar") renderCal();
    }).catch(function (e) { toast(e.message); });
    refreshReminders();
  }

  function eventsOn(day) {
    return S.cal.events.filter(function (e) { return e.occ.slice(0, 10) <= day && e.end.slice(0, 10) >= day; });
  }

  function renderCal() {
    var v = $("#calendar"), c = S.cal;
    var html = '<div class="calhead"><button class="btn small" type="button" data-mv="-1" aria-label="Previous month">‹</button>' +
      "<h2>" + MONTHS[c.m] + " " + c.y + '</h2><button class="btn small" type="button" data-mv="1" aria-label="Next month">›</button>' +
      '<button class="btn small" type="button" data-today>Today</button><button class="btn primary small" type="button" data-new>New event</button></div>' +
      '<div class="legend"><span><i style="background:' + HOUSE_COLOR + '"></i>Household (everyone sees it)</span><span><i style="background:' +
      esc(me().color) + '"></i>Just you</span></div><div class="calgrid"><div><div class="month">' +
      DOW.map(function (d) { return '<div class="dow">' + d + "</div>"; }).join("");
    var d = gridStart();
    for (var i = 0; i < 42; i++, d = addDays(d, 1)) {
      var key = ymd(d), evs = eventsOn(key);
      html += '<button type="button" class="day' + (d.getMonth() !== c.m ? " out" : "") + (key === c.today ? " today" : "") +
        (key === c.sel ? " sel" : "") + '" data-day="' + key + '" aria-label="' + esc(niceDate(key) + (evs.length ? ", " + evs.length + " events" : "")) +
        '"><span class="n">' + d.getDate() + "</span>" +
        evs.slice(0, 3).map(function (e) { return '<span class="ev" style="--c:' + evColor(e) + '">' + esc(e.title) + "</span>"; }).join("") +
        (evs.length > 3 ? '<span class="more">+' + (evs.length - 3) + "</span>" : "") + "</button>";
    }
    html += '</div></div><div><h2 style="margin-top:0">' + esc(niceDate(c.sel)) + '</h2><ul class="agenda" id="dayevs"></ul>' +
      '<h2>Coming up</h2><ul class="agenda" id="nextevs"></ul></div></div>';
    v.innerHTML = html;
    agenda($("#dayevs", v), eventsOn(c.sel), "Nothing on this day.", c.sel);
    agenda($("#nextevs", v), S.upcoming ? S.upcoming.next : [], "Nothing in the next week.");
    v.onclick = function (e) {
      var b = e.target.closest("button"); if (!b) return;
      if (b.dataset.mv) { c.m += +b.dataset.mv; if (c.m < 0) { c.m = 11; c.y--; } if (c.m > 11) { c.m = 0; c.y++; }
        c.events = []; renderCal(); loadCal(); }
      else if (b.hasAttribute("data-today")) { var t = parseYmd(c.today); c.y = t.getFullYear(); c.m = t.getMonth(); c.sel = c.today; renderCal(); loadCal(); }
      else if (b.hasAttribute("data-new")) editEvent(null);
      else if (b.dataset.day) {
        var dd = parseYmd(b.dataset.day);
        c.sel = b.dataset.day;
        if (dd.getMonth() !== c.m) { c.y = dd.getFullYear(); c.m = dd.getMonth(); renderCal(); loadCal(); } else renderCal();
      }
      else if (b.dataset.ev) {
        var list = b.dataset.list === "next" ? S.upcoming.next : S.cal.events;
        var ev = list.filter(function (x) { return x.id === +b.dataset.ev && x.occ === b.dataset.occ; })[0];
        if (ev && ev.start) editEvent(ev);
        else if (ev) { c.sel = ev.occ.slice(0, 10); var t2 = parseYmd(c.sel); c.y = t2.getFullYear(); c.m = t2.getMonth(); renderCal(); loadCal(); }
      }
    };
  }

  function agenda(ul, evs, emptyText, day) {
    var isNext = !day;
    if (!evs.length) { ul.innerHTML = '<li class="empty" style="padding:8px 4px">' + emptyText + "</li>"; return; }
    ul.innerHTML = evs.map(function (e) {
      var tm = e.allday ? "All day" : (day && e.occ.slice(0, 10) < day ? "Continues" : timeOf(e.occ));
      if (isNext) tm = parseYmd(e.occ.slice(0, 10)).toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }) +
        (e.allday ? "" : "<br>" + timeOf(e.occ));
      return '<li><button type="button" style="--c:' + evColor(e) + '" data-ev="' + e.id + '" data-occ="' + e.occ + '"' +
        (isNext ? ' data-list="next"' : "") + '><span class="tm">' + tm + '</span><span class="ti">' + esc(e.title) +
        (e.place ? '<span class="pl">' + esc(e.place) + "</span>" : "") + (e.repeat ? '<span class="pl">Repeats ' + esc(e.repeat) + "</span>" : "") +
        "</span></button></li>";
    }).join("");
  }

  var REMIND = [[-1, "No reminder"], [0, "At the start"], [5, "5 minutes before"], [10, "10 minutes before"], [15, "15 minutes before"],
    [30, "30 minutes before"], [60, "1 hour before"], [120, "2 hours before"], [1440, "1 day before"], [2880, "2 days before"], [10080, "1 week before"]];

  function editEvent(ev) {
    var c = S.cal, start, end;
    if (ev) { start = ev.start; end = ev.series_end; }
    else {
      var n = new Date(), hr = c.sel === ymd(n) ? Math.min(22, n.getHours() + 1) : 9;
      start = c.sel + "T" + pad2(hr) + ":00"; end = c.sel + "T" + pad2(hr + 1) + ":00";
    }
    var e = ev || { title: "", cal: 0, allday: false, repeat: "", until: "", remind: 15, place: "", notes: "" };
    sheet("<h2>" + (ev ? "Event" : "New event") + "</h2>" +
      (ev && ev.repeat ? '<p class="muted small">This event repeats. Changes apply to every repeat.</p>' : "") +
      (ev ? '<p class="muted small">Added by ' + esc(ev.by || "someone") + ".</p>" : "") +
      '<label class="f">Title<input id="ev_t" maxlength="200" value="' + esc(e.title) + '"></label>' +
      '<label class="f">Calendar<select id="ev_c"><option value="0">Household (everyone sees it)</option><option value="me">Just me</option></select></label>' +
      '<label class="check"><input type="checkbox" id="ev_a"' + (e.allday ? " checked" : "") + "> All day</label>" +
      '<div class="two"><label class="f">Starts<input type="date" id="ev_sd" value="' + start.slice(0, 10) + '"></label>' +
      '<label class="f ev_tm">Time<input type="time" id="ev_st" value="' + start.slice(11, 16) + '"></label>' +
      '<label class="f">Ends<input type="date" id="ev_ed" value="' + end.slice(0, 10) + '"></label>' +
      '<label class="f ev_tm">Time<input type="time" id="ev_et" value="' + end.slice(11, 16) + '"></label></div>' +
      '<div class="two"><label class="f">Repeats<select id="ev_r"><option value="">Never</option><option value="daily">Every day</option>' +
      '<option value="weekly">Every week</option><option value="monthly">Every month</option><option value="yearly">Every year</option></select></label>' +
      '<label class="f" id="ev_ul">Until <span class="muted">(blank: forever)</span><input type="date" id="ev_u" value="' + esc(e.until) + '"></label></div>' +
      '<label class="f">Reminder<select id="ev_rm">' + REMIND.map(function (r) { return '<option value="' + r[0] + '">' + r[1] + "</option>"; }).join("") +
      "</select></label>" +
      '<p class="muted small" style="margin:6px 0 0">Reminders show on Mail and Calendar while it is open on a device. Nothing can wake a locked tablet or phone without the internet, so use the device\'s own alarm for anything that matters.</p>' +
      '<label class="f">Place<input id="ev_p" maxlength="200" value="' + esc(e.place) + '"></label>' +
      '<label class="f">Notes<textarea id="ev_n" rows="3" maxlength="4000">' + esc(e.notes) + "</textarea></label>" +
      '<p class="err" id="ev_err"></p><div class="row spread">' +
      (ev ? '<button class="btn danger" type="button" id="ev_del">' + (ev.repeat ? "Delete every repeat" : "Delete") + "</button>" : "<span></span>") +
      '<span class="row"><button class="btn" type="button" id="ev_x">Cancel</button><button class="btn primary" type="button" id="ev_s">Save</button></span></div>',
      function (box, close) {
        var q = function (id) { return $("#" + id, box); };
        q("ev_c").value = e.cal === 0 ? "0" : "me";
        q("ev_r").value = e.repeat || "";
        q("ev_rm").value = String(e.remind);
        function sync() {
          box.querySelectorAll(".ev_tm").forEach(function (l) { l.hidden = q("ev_a").checked; });
          q("ev_ul").hidden = !q("ev_r").value;
        }
        q("ev_a").onchange = sync; q("ev_r").onchange = sync; sync();
        q("ev_sd").onchange = function () { if (q("ev_ed").value < q("ev_sd").value) q("ev_ed").value = q("ev_sd").value; };
        if (!ev) q("ev_t").focus();
        q("ev_x").onclick = close;
        q("ev_s").onclick = function () {
          var allday = q("ev_a").checked;
          var body = { id: ev ? ev.id : null, title: q("ev_t").value, cal: q("ev_c").value === "0" ? 0 : "me", allday: allday,
            start: q("ev_sd").value + "T" + (allday ? "00:00" : q("ev_st").value || "09:00"),
            end: q("ev_ed").value + "T" + (allday ? "23:59" : q("ev_et").value || "10:00"),
            repeat: q("ev_r").value, until: q("ev_r").value ? q("ev_u").value : "", remind: +q("ev_rm").value,
            place: q("ev_p").value, notes: q("ev_n").value };
          if (!q("ev_sd").value || !q("ev_ed").value) { q("ev_err").textContent = "Pick the dates."; return; }
          api("cal/save", { body: body }).then(function () {
            close(); c.sel = body.start.slice(0, 10); var t = parseYmd(c.sel); c.y = t.getFullYear(); c.m = t.getMonth();
            loadCal(); toast("Saved");
          }, function (er) { q("ev_err").textContent = er.message; });
        };
        if (ev) q("ev_del").onclick = function () {
          close();
          confirmSheet("Delete " + ev.title + "?", ev.repeat ? "Every repeat of it goes." : "It goes from the calendar.", "Delete", true)
            .then(function (y) { if (y) api("cal/delete", { body: { id: ev.id } }).then(function () { loadCal(); toast("Deleted"); }, function (er) { toast(er.message); }); });
        };
      });
  }

  // reminders, shown at the top of the page while it is open
  function refreshReminders() {
    if (!me() || S.st.locked) return;
    api("cal/upcoming").then(function (j) {
      S.upcoming = j;
      var box = $("#reminders"), fresh = false;
      box.innerHTML = "";
      j.due.forEach(function (e) {
        var k = e.id + "@" + e.occ;
        if (!S.shownDue[k]) { S.shownDue[k] = 1; fresh = true; }
        var el = h('<div class="rem"><span class="grow"><span class="k">Reminder</span><b>' + esc(e.title) + "</b>" +
          esc((e.allday ? "All day, " : timeOf(e.occ) + ", ") + niceDate(e.occ) + (e.place ? " · " + e.place : "")) +
          '</span><button class="btn small" type="button">Dismiss</button></div>');
        $("button", el).onclick = function () { api("cal/dismiss", { body: { id: e.id, occ: e.occ } }).then(refreshReminders); };
        box.appendChild(el);
      });
      box.hidden = !j.due.length || $("#app").hidden;
      if (fresh) chime();
      if (S.tab === "calendar" && S.cal) agenda($("#nextevs"), j.next, "Nothing in the next week.");
    }).catch(function () {});
  }
  function chime() {
    try { if (navigator.vibrate) navigator.vibrate(200); } catch (e) {}
    try {
      var A = window.AudioContext || window.webkitAudioContext; if (!A) return;
      var ctx = chime.ctx || (chime.ctx = new A()), o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = 880; g.gain.setValueAtTime(0.0001, ctx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.2, ctx.currentTime + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.6);
      o.connect(g); g.connect(ctx.destination); o.start(); o.stop(ctx.currentTime + 0.65);
    } catch (e) {}
  }

  // ---------------------------------------------------------------- admin
  function loadAdmin() {
    if (!me() || !me().admin) return;
    api("admin/info").then(renderAdmin).catch(function (e) { $("#admin").innerHTML = '<p class="err">' + esc(e.message) + "</p>"; });
  }
  function renderAdmin(j) {
    var v = $("#admin"), u = j.usage;
    var opts = '<option value="">Nobody (sign in each time)</option>' + j.users.filter(function (x) { return !x.disabled; })
      .map(function (x) { return '<option value="' + x.id + '">' + esc(x.name) + "</option>"; }).join("");
    v.innerHTML = '<h2 style="margin-top:0">People <span class="muted small">' + j.users.length + " of " + j.max_users + "</span></h2>" +
      '<div class="panel" style="overflow-x:auto"><table class="table"><tr><th>Name</th><th>Photos</th><th></th></tr>' +
      j.users.map(function (p) {
        return '<tr data-u="' + p.id + '"><td><span class="row" style="flex-wrap:nowrap">' + dot(p) + "<span><b>" + esc(p.name) + "</b>" +
          (p.admin ? ' <span class="muted small">admin</span>' : "") + (p.disabled ? ' <span class="small" style="color:var(--bad)">turned off</span>' : "") +
          "</span></span></td><td>" + mb(p.bytes) + '</td><td><div class="acts"><button class="btn small" data-a="pin">New PIN</button>' +
          '<button class="btn small" data-a="rename">Rename</button>' +
          (p.id !== me().id ? '<button class="btn small" data-a="' + (p.admin ? "unadmin" : "admin") + '">' + (p.admin ? "Not admin" : "Make admin") + "</button>" +
            '<button class="btn small' + (p.disabled ? "" : " danger") + '" data-a="' + (p.disabled ? "enable" : "disable") + '">' + (p.disabled ? "Turn on" : "Turn off") + "</button>" : "") +
          "</div></td></tr>";
      }).join("") + "</table>" +
      (j.users.length < j.max_users ? '<h2>Add a person</h2><div class="two"><label class="f">Name<input id="nu_n" maxlength="40"></label>' +
        '<label class="f">PIN (6 to 12 digits)<input id="nu_p" inputmode="numeric" autocomplete="off" maxlength="12"></label></div>' +
        '<label class="check"><input type="checkbox" id="nu_a"> Admin (can add people and set up devices)</label><p class="err" id="nu_err"></p>' +
        '<button class="btn primary" type="button" id="nu_go">Add</button>' : '<p class="muted">That\'s the most Mail allows.</p>') + "</div>" +
      '<h2>Devices</h2><p class="muted small">A device appears here after someone signs in on it. Give it an owner and it opens as that person (after their PIN).</p>' +
      '<div class="panel" style="overflow-x:auto"><table class="table"><tr><th>Device</th><th>Owner</th><th></th></tr>' +
      j.devices.map(function (d) {
        return '<tr data-d="' + d.id + '"><td><input class="inp" data-f="name" maxlength="40" placeholder="Name it (e.g. Kitchen tablet)" value="' + esc(d.name) + '">' +
          '<div class="muted small">' + (d["this"] ? "<b>This device</b> · " : "") + "last used " + when(d.seen) + " · " + esc(agentName(d.agent)) + "</div></td>" +
          '<td><select class="inp" data-f="owner">' + opts + '</select></td><td><div class="acts"><button class="btn small" data-a="save">Save</button>' +
          (d["this"] ? "" : '<button class="btn small danger" data-a="forget">Forget</button>') + "</div></td></tr>";
      }).join("") + "</table></div>" +
      '<h2>Storage</h2><div class="panel small">Photos in Mail: ' + mb(u.total) + " of " + mb(u.total_quota) +
      '<div class="meter"><span style="width:' + Math.min(100, 100 * u.total / u.total_quota).toFixed(1) + '%"></span></div>' +
      '<p class="muted" style="margin-bottom:0">Each person can keep up to ' + mb(u.user_quota) + " of photos; a photo can be up to " + mb(u.file_max) +
      ". The library drive has " + mb(u.free) + " free; Mail stops taking photos below " + mb(u.min_free) + ".</p></div>";
    j.devices.forEach(function (d) { var s = v.querySelector('tr[data-d="' + d.id + '"] select'); if (s) s.value = d.owner || ""; });
    var go = $("#nu_go", v);
    if (go) go.onclick = function () {
      api("admin/user", { body: { action: "add", name: $("#nu_n").value, pin: $("#nu_p").value.trim(), admin: $("#nu_a").checked } })
        .then(function () { toast("Added"); loadState(); loadAdmin(); }, function (e) { $("#nu_err").textContent = e.message; });
    };
    v.onclick = function (e) {
      var b = e.target.closest("button[data-a]"); if (!b) return;
      var tr = b.closest("tr"), a = b.dataset.a;
      if (tr.dataset.u) {
        var id = +tr.dataset.u, p = j.users.filter(function (x) { return x.id === id; })[0];
        var done = function () { toast("Saved"); loadState(); loadAdmin(); }, fail = function (er) { toast(er.message); };
        if (a === "pin") askSheet("New PIN for " + p.name, "PIN (6 to 12 digits)", { pin: true }).then(function (pin) {
          if (pin) api("admin/user", { body: { action: "pin", id: id, pin: pin } }).then(done, fail); });
        else if (a === "rename") askSheet("Rename " + p.name, "Name", { value: p.name }).then(function (nm) {
          if (nm) api("admin/user", { body: { action: "rename", id: id, name: nm } }).then(done, fail); });
        else if (a === "disable") confirmSheet("Turn off " + p.name + "?", "They can't sign in until turned back on. Their messages stay.", "Turn off", true)
          .then(function (y) { if (y) api("admin/user", { body: { action: a, id: id } }).then(done, fail); });
        else api("admin/user", { body: { action: a, id: id } }).then(done, fail);
      } else if (tr.dataset.d) {
        var did = +tr.dataset.d;
        if (a === "save") api("admin/device", { body: { id: did, name: $('[data-f="name"]', tr).value, owner: +$('[data-f="owner"]', tr).value || 0 } })
          .then(function () { toast("Saved"); loadState(); loadAdmin(); }, function (er) { toast(er.message); });
        if (a === "forget") confirmSheet("Forget this device?", "Whoever is signed in on it is signed out, and it loses its owner.", "Forget", true)
          .then(function (y) { if (y) api("admin/device", { body: { id: did, forget: true } }).then(loadAdmin, function (er) { toast(er.message); }); });
      }
    };
  }
  function agentName(a) {
    if (/iPhone/.test(a)) return "iPhone";
    if (/iPad/.test(a)) return "iPad";
    if (/SM-X/.test(a) || /Android/.test(a) && !/Mobile/.test(a)) return "Android tablet";
    if (/Android/.test(a)) return "Android phone";
    if (/Windows/.test(a)) return "Windows";
    if (/Mac OS/.test(a)) return "Mac";
    return "Browser";
  }

  loadState();
})();
