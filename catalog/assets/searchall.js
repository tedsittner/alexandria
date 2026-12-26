// Alexandria Search (/search/): one box, three ways to look.
//   Titles            every item and file title, from search.json (instant, in the tablet)
//   Inside the books  the words inside the PDFs (/api/pdfsearch/) and the Kiwix books (Kiwix's own search)
//   Ask Alex          an answer written from library passages (assets/askalex.js); only on a tap, an answer takes a minute
// The address keeps the words and the tab (?q=...&t=titles|text|ask), plus the Inside-the-books options.
// /search/advanced/ forwards here with t=text. window.ALX_KIWIX lists the English Kiwix books, all and by shelf.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  function e(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function num(n) { return Number(n || 0).toLocaleString("en-US"); }
  function pl(n, w, plus) { return num(n) + (plus ? "+" : "") + " " + w + (n == 1 && !plus ? "" : "s"); }
  function rx(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  var A = window.AskAlex;
  var P = new URLSearchParams(location.search);
  var q = (P.get("q") || "").trim(), tab = P.get("t") || "", input = $("q");
  var go = input.form.querySelector("button[type=submit]"), textFor = null;
  input.value = q;

  // ---------------------------------------------------------------- tabs
  var TABS = ["titles", "text", "ask"];
  function show(t, keepUrl) {
    tab = TABS.indexOf(t) >= 0 ? t : "titles";
    TABS.forEach(function (k) {
      var b = $("tab-" + k), p = $("p-" + k);
      b.setAttribute("aria-selected", String(k === tab)); b.tabIndex = k === tab ? 0 : -1; p.hidden = k !== tab;
    });
    input.placeholder = { titles: "Search the titles", text: "Words inside the books", ask: "Ask a question in plain words" }[tab];
    go.textContent = tab === "ask" ? "Ask" : "Search";
    input.enterKeyHint = tab === "ask" ? "done" : "search";        // the keyboard's key says Done on the Ask tab
    if (tab === "text" && q && textFor !== q) text(0);         // asked Alex last time: catch the book search up now
    if (!keepUrl) save();
    if (tab === "ask") askReady();
  }
  function save() {
    var p = new URLSearchParams();
    if (q) p.set("q", q);
    if (tab && tab !== "titles") p.set("t", tab);
    var o = textOpts();
    ["how", "not", "near", "shelf", "item", "from", "to"].forEach(function (k) { if (o[k]) p.set(k, o[k]); });
    var s = p.toString();
    history.replaceState(null, "", s ? "?" + s : "./");
  }
  $("stabs").addEventListener("click", function (ev) { var b = ev.target.closest("[data-t]"); if (b) show(b.dataset.t); });
  $("stabs").addEventListener("keydown", function (ev) {
    var i = TABS.indexOf(tab);
    if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
      ev.preventDefault(); show(TABS[(i + (ev.key === "ArrowRight" ? 1 : 2)) % 3]); $("tab-" + tab).focus();
    }
  });
  function count(k, txt) { $("n-" + k).textContent = txt; }

  // The one box: Search on the Titles and Inside the books tabs, Ask on the Ask Alex tab.
  // Alex answers only from a tap on the Ask button: the keyboard's Enter / Go key (and anything an on-screen keyboard
  // sends as one, such as picking a suggestion) does nothing on the Ask tab, because an answer takes a minute of the Pi.
  var tapped = false;
  go.addEventListener("click", function (ev) { tapped = ev.detail > 0 || document.activeElement === go; });
  input.form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var byTap = tapped; tapped = false;
    if (tab === "ask" && !byTap) { if (input.value.trim()) $("askq").innerHTML = "Tap <b>Ask</b> when your question is ready."; return; }
    q = input.value.trim();
    save();
    tShelf = ""; tShown = 50;
    titles();
    if (tab === "ask") { if (textFor !== q) { pdfN = kiwN = null; textCount(); } askReady(); ask(); }
    else { text(0); askReady(); }
  });

  // ---------------------------------------------------------------- titles (search.json)
  var data = null, tShelf = "", tShown = 50;
  function opens(u) {   // PDFs open in the PDF viewer and e-books in the reader (as build.py's open_url)
    var ext = u.split(".").pop().toLowerCase();
    if (u.indexOf("/files/") !== 0) return u;
    if (ext === "pdf") return "/pdfjs/web/viewer.html?file=" + encodeURIComponent(u).replace(/%2F/g, "/");
    if (/^(epub|mobi|azw3|fb2|cbz)$/.test(ext)) return "/read/?f=" + encodeURIComponent(u).replace(/%2F/g, "/");
    return u;
  }
  function words() { return q.toLowerCase().replace(/[*"?]/g, " ").split(/\s+/).filter(function (w) { return w.length > 0; }); }
  function hit(t, ws) { t = t.toLowerCase(); for (var i = 0; i < ws.length; i++) if (t.indexOf(ws[i]) < 0) return false; return true; }
  function mark(t, ws) {
    var out = e(t);
    ws.forEach(function (w) { if (w.length > 1) out = out.replace(new RegExp("(" + rx(w) + ")", "ig"), "<mark>$1</mark>"); });
    return out;
  }
  function titles() {
    if (!data) return;
    var ws = words();
    if (!ws.length) {
      $("tstatus").textContent = "Type a word or two. The titles of every book, guide and file are searched.";
      $("titems").innerHTML = $("tfiles").innerHTML = $("tshelves").innerHTML = ""; $("tmore").hidden = true; $("trange").textContent = "";
      $("titems-h").hidden = $("tfiles-h").hidden = true; count("titles", ""); return;
    }
    // a question: match on its longer words only, so "how do I can beans" still finds canning titles
    var key = ws.length > 3 ? ws.filter(function (w) { return w.length > 3 && !/^(what|when|where|which|with|that|this|from|have|does|should|would|could|about|there|their)$/.test(w); }) : ws;
    if (!key.length) key = ws;
    var items = data.items.filter(function (r) { return hit(r[0] + " " + r[1], key); });
    var files = data.files.filter(function (r) { return hit(r[0], key); });
    count("titles", num(items.length + files.length));
    var counts = {};
    items.forEach(function (r) { counts[r[3]] = (counts[r[3]] || 0) + 1; });
    files.forEach(function (r) { var s = data.shelf[r[3]]; counts[s] = (counts[s] || 0) + 1; });
    $("tshelves").innerHTML = Object.keys(counts).length < 2 ? "" : '<button type="button" data-s="" aria-pressed="' + (!tShelf) + '">All</button>' +
      Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; }).map(function (s) {
        return '<button type="button" data-s="' + e(s) + '" aria-pressed="' + (tShelf === s) + '">' + e(s) + " " + counts[s] + "</button>";
      }).join("");
    if (tShelf) {
      items = items.filter(function (r) { return r[3] === tShelf; });
      files = files.filter(function (r) { return data.shelf[r[3]] === tShelf; });
    }
    $("tstatus").textContent = items.length + files.length ? pl(items.length + files.length, "title") + " match" + (items.length + files.length === 1 ? "es" : "") + " “" + key.join(" ") + "”."
      : "No titles match “" + key.join(" ") + "”. Try Inside the books, or Ask Alex.";
    $("titems-h").hidden = !items.length; $("tfiles-h").hidden = !files.length;
    $("titems").innerHTML = items.slice(0, 30).map(function (r) {
      return '<a class="row" href="' + e(r[2]) + '"><span class="body"><span class="tag">' + e(r[3]) + '</span><span class="name">' +
        mark(r[0], key) + '</span><span class="desc">' + mark(r[1], key) + '</span></span><span class="meta">' + e(r[4]) + "</span></a>";
    }).join("");
    $("tfiles").innerHTML = files.slice(0, tShown).map(function (r) {
      return '<a class="row" href="' + e(opens(r[2])) + '">' + (r[1] ? '<span class="year">' + e(r[1]) + "</span>" : "") +
        '<span class="body"><span class="tag">' + e(data.names[r[3]] || r[3]) + '</span><span class="name">' + mark(r[0], key) + "</span></span></a>";
    }).join("");
    $("trange").textContent = files.length > tShown ? "Showing " + num(tShown) + " of " + num(files.length) + " files" : "";
    $("tmore").hidden = files.length <= tShown;
  }
  $("tshelves").addEventListener("click", function (ev) { var b = ev.target.closest("button"); if (!b) return; tShelf = b.dataset.s; tShown = 50; titles(); });
  $("tmore").addEventListener("click", function () { tShown += 100; titles(); });
  $("tstatus").textContent = "Loading the title index…";
  fetch("search.json").then(function (r) { return r.json(); }).then(function (d) { data = d; titles(); })
    .catch(function () { $("tstatus").textContent = "The title index could not be loaded. Reload the page to try again."; });

  // ---------------------------------------------------------------- inside the books (PDFs + Kiwix)
  var API = "/api/pdfsearch/", INFO = null, aStart = 0, KN = 0, TN = 0, pdfN = null, kiwN = null;
  function textOpts() {
    var o = { how: (document.querySelector("#ahow input:checked") || {}).value || "all", not: $("anot").value.trim(), near: $("anear").value,
      shelf: $("ashelf").value, item: $("aitem").value, from: $("afrom").value, to: $("ato").value };
    if (!INFO) ["shelf", "item"].forEach(function (k) { if (P.get(k)) o[k] = P.get(k); });     // not loaded yet: keep what the address asked for
    Object.keys(o).forEach(function (k) { if (!o[k] || (k === "how" && o[k] === "all")) delete o[k]; });
    return o;
  }
  function fillOpts() {
    $("anot").value = P.get("not") || ""; $("anear").value = P.get("near") || ""; $("afrom").value = P.get("from") || ""; $("ato").value = P.get("to") || "";
    document.querySelectorAll("#ahow input").forEach(function (r) { r.checked = r.value === (P.get("how") || "all"); });
    if (["not", "near", "shelf", "item", "from", "to"].some(function (k) { return P.get(k); })) $("aopts").open = true;
  }
  function itemsFor() {
    if (!INFO) return;
    var s = $("ashelf").value, cur = $("aitem").value;
    $("aitem").innerHTML = '<option value="">Any item</option>' + INFO.items.filter(function (i) { return !s || i.shelf === s; })
      .map(function (i) { return '<option value="' + e(i.id) + '">' + e(i.title) + (i.searchable ? "" : " (scans, not searchable yet)") + "</option>"; }).join("");
    $("aitem").value = cur;
  }
  function textCount() {
    if (pdfN === null && kiwN === null) { count("text", ""); return; }
    count("text", num((pdfN || 0) + (kiwN || 0)) + ((pdfN || 0) + (kiwN || 0) ? "" : ""));
  }
  function twords(o) { return (q || "").replace(/[*"?]/g, "").split(/\s+/).filter(Boolean); }
  function text(from, append) {
    var o = textOpts(), ws = twords(o);
    if (!q) { $("astatus").textContent = "Type at least one word."; $("aresults").innerHTML = ""; $("kresults").innerHTML = ""; $("kstatus").textContent = "";
      $("amore").hidden = $("kmore").hidden = true; pdfN = kiwN = null; textCount(); return; }
    if (!append) { pdfN = kiwN = null; textCount(); kiwix(o, ws); textFor = q; }
    var mine = ++TN;
    $("astatus").textContent = "Searching the PDFs…"; if (!append) $("aresults").innerHTML = "";
    var p = new URLSearchParams(o); p.set("q", q.replace(/\?/g, " ").trim()); p.set("start", from);
    fetch(API + "search?" + p.toString()).then(function (r) { return r.json(); }).then(function (d) {
      if (mine !== TN) return;
      if (d.error) { $("astatus").textContent = d.error; $("amore").hidden = true; pdfN = 0; textCount(); return; }
      aStart = d.start;
      var hl = encodeURIComponent(ws.join(" "));
      var html = d.results.map(function (r) {
        var base = "/pdfjs/web/viewer.html?file=" + encodeURIComponent("/files/" + r.path.split("/").map(encodeURIComponent).join("/")).replace(/%2F/g, "/");
        var meta = [r.item_title, r.year, num(r.pages) + " pages"].filter(Boolean).map(e).join(" &middot; ");
        var tail = "&search=" + hl + (o.how === "phrase" ? "&phrase=true" : "");
        return '<div class="adoc"><a class="atitle" href="' + base + "#page=" + (r.hits[0] ? r.hits[0].page : 1) + tail + '">' + e(r.title) + '</a><div class="ameta">' + meta +
          (r.source === "ocr" ? " &middot; text recognized from scans" : "") + "</div>" +
          r.hits.map(function (h) { return '<a class="ahit" href="' + base + "#page=" + h.page + tail + '"><span class="apg">p.&nbsp;' + h.page + "</span><span>" +
            e(h.snippet).replace(/\u0002/g, "<mark>").replace(/\u0003/g, "</mark>").replace(/\n/g, " ") + "</span></a>"; }).join("") + "</div>";
      }).join("");
      $("aresults").insertAdjacentHTML("beforeend", html);
      var shown = Math.min(d.start + d.results.length, d.docs);
      pdfN = d.docs; textCount();
      $("astatus").innerHTML = d.docs ? pl(d.docs, "PDF", d.capped) + " with " + pl(d.pages, "matching page", d.capped) + " &middot; showing " + num(shown) + " &middot; " + d.took + " s" +
        (d.capped ? " &middot; only the best-matching 4,000 pages are ranked; add a word to narrow it" : "")
        : "No PDF pages match. Try fewer words, “any of the words”, or a word ending in * (canning* finds canning, cannings…).";
      $("amore").hidden = shown >= d.docs;
    }).catch(function () { if (mine === TN) { $("astatus").textContent = "The PDF search service isn’t answering. Titles and the Kiwix books still work."; pdfN = 0; textCount(); } });
  }
  function kiwix(o, ws) {
    var K = window.ALX_KIWIX, box = $("kresults"), st = $("kstatus"), mine = ++KN;
    box.innerHTML = ""; $("kmore").hidden = true;
    if (!K || !ws.length) { st.textContent = ""; kiwN = 0; return; }
    if (o.item || o.from || o.to) { st.textContent = "Not searched: an item or years are chosen, and those only apply to the PDFs."; kiwN = 0; return; }
    var names = o.shelf ? (K.byShelf[o.shelf] || []) : K.all;
    if (!names.length) { st.textContent = "This shelf has no Kiwix books."; kiwN = 0; return; }
    var pat = o.how === "phrase" ? '"' + ws.join(" ") + '"' : o.how === "any" ? ws.join(" OR ") : ws.join(" ");
    var qq = names.map(function (n) { return "books.name=" + encodeURIComponent(n); }).join("&") + "&pattern=" + encodeURIComponent(pat);
    $("kmore").href = "/kiwix/search?" + qq;
    st.textContent = "Searching " + pl(names.length, "Kiwix book") + "…";
    fetch("/kiwix/search?" + qq + "&format=xml&pageLength=15").then(function (r) { return r.text(); }).then(function (t) {
      if (mine !== KN) return;
      var x = new DOMParser().parseFromString(t, "application/xml");
      if (x.querySelector("parsererror") || !x.querySelector("channel")) throw 0;
      var tot = +((x.getElementsByTagNameNS("*", "totalResults")[0] || {}).textContent || 0);
      var re = new RegExp("(" + ws.map(rx).join("|") + ")", "ig");
      box.innerHTML = Array.prototype.map.call(x.querySelectorAll("item"), function (it) {
        var g = function (sel) { var n = it.querySelector(sel); return n ? n.textContent.trim() : ""; };
        var link = g("link").replace(/^\/kiwix\/content\//, "/kiwix/viewer#");
        var book = g("book > title"), d = g("description").replace(/<\/?b>/g, ""), wc = g("wordCount");
        return '<div class="adoc"><a class="atitle" href="' + e(link) + '">' + e(g("title")) + '</a><div class="ameta">' +
          [book, wc ? num(wc) + " words" : ""].filter(Boolean).map(e).join(" &middot; ") + "</div>" +
          (d ? '<div class="ahit"><span>' + e(d).replace(re, "<mark>$1</mark>") + "</span></div>" : "") + "</div>";
      }).join("");
      kiwN = tot; textCount();
      st.textContent = tot ? pl(tot, "article") + " match in the Kiwix books" + (tot > 15 ? ", showing the best 15" : "") + "." : "No articles in the Kiwix books match.";
      $("kmore").hidden = tot <= 15;
    }).catch(function () {
      if (mine !== KN) return;
      kiwN = 0; textCount();
      st.innerHTML = 'The Kiwix search didn’t answer here. <a href="/kiwix/search?' + e(qq) + '">Open it in Kiwix</a>.';
    });
  }
  fillOpts();
  fetch(API + "info").then(function (r) { return r.json(); }).then(function (d) {
    if (d.error) { $("acover").textContent = d.error; return; }
    INFO = d;
    $("ashelf").innerHTML = '<option value="">Any shelf</option>' + d.shelves.map(function (s) { return '<option value="' + e(s.id) + '">' + e(s.name) + "</option>"; }).join("");
    $("ashelf").value = P.get("shelf") || ""; itemsFor(); $("aitem").value = P.get("item") || "";
    var scans = (d.kinds && d.kinds.scan) || 0;
    $("acover").innerHTML = "The words inside <b>" + num(d.text_pages) + "</b> pages of " + num(d.docs) + " PDFs" +
      (scans ? " (not yet: " + pl(scans, "scanned PDF") + " waiting for their text to be recognized)" : "") + " and every English Kiwix book. Index built " + e(d.built) + ".";
  }).catch(function () { $("acover").textContent = "The PDF search service isn’t answering. Titles and the Kiwix books still work."; });
  $("ashelf").addEventListener("change", function () { itemsFor(); if (q) { save(); text(0); } });
  ["aitem", "anear", "afrom", "ato"].forEach(function (id) { $(id).addEventListener("change", function () { if (q) { save(); text(0); } }); });
  $("anot").addEventListener("change", function () { if (q) { save(); text(0); } });
  document.querySelectorAll("#ahow input").forEach(function (r) { r.addEventListener("change", function () { if (q) { save(); text(0); } }); });
  $("amore").addEventListener("click", function () { text(aStart + 20, true); });

  // ---------------------------------------------------------------- Ask Alex
  var box = null, asked = "";
  function askReady() {
    var has = !!q;
    $("askq").innerHTML = box && box.ctl ? "Alex is answering: <b>" + e(asked) + "</b>"
      : has && q !== asked ? "Press <b>Ask</b> to ask Alex: <b>" + e(q) + "</b>" : has ? "" : "Type a question in the box above, then press <b>Ask</b>.";
    if (A && !askReady.st) { askReady.st = true; A.status(function (d) { $("askstate").innerHTML = A.statusText(d); }); }
  }
  function ask() {
    if (!q || !A) return;
    if (!box) box = new A.Box($("askout"), { openLink: false });
    asked = q;
    box.ask(q, { kiwix: $("askkiwix").checked }, function () { askReady.st = false; askReady(); });
    askReady();
  }

  // ---------------------------------------------------------------- start
  show(tab || (A && A.looksLikeQuestion(q) ? "ask" : "titles"), true);
  if (q && tab !== "ask" && textFor !== q) text(0);       // on the Ask tab the book search waits, so the Pi is free for Alex
  askReady();
  if (q && tab === "ask" && P.get("go") === "1") { P.delete("go"); save(); ask(); }
})();
