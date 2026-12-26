// Collection pages (November 2026 design): the files fold into their sections (folder, decade, series ...);
// typing in the search box shows the matches as one list instead. Sort by title, year or size.
// Links: #f=<section> opens that section, #q=<words> searches. Reads files.json beside the page; nothing else.
(function () {
  "use strict";
  var FIRST = 150, PAGE = 60;
  var $ = function (id) { return document.getElementById(id); };
  var box = $("list"), count = $("count"), range = $("range"), more = $("more"), qw = $("qw");
  var rows = [], st = { q: "", f: "", sort: "title" }, shown = PAGE, hasYears = false;

  function readState() {
    var u = new URLSearchParams(location.hash.slice(1));
    st.q = u.get("q") || ""; st.f = u.get("f") || ""; st.sort = u.get("s") || st.sort;
    qw.value = st.q;
  }
  function saveState() {
    var u = new URLSearchParams();
    if (st.q) u.set("q", st.q); if (st.f) u.set("f", st.f); if (st.sort !== (hasYears ? "year" : "title")) u.set("s", st.sort);
    var h = u.toString();
    history.replaceState(null, "", h ? "#" + h : location.pathname + location.search);
  }
  function size(n) { return n >= 1e9 ? (n / 1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n / 1e6) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function href(rel) {   // PDFs open in the PDF viewer and e-books in the reader (as build.py's open_url)
    var f = "/files/" + rel.split("/").map(encodeURIComponent).join("/");
    var ext = rel.split(".").pop().toLowerCase();
    if (ext === "pdf") return "/pdfjs/web/viewer.html?file=" + encodeURIComponent(f).replace(/%2F/g, "/");
    if (/^(epub|mobi|azw3|fb2|cbz)$/.test(ext)) return "/read/?f=" + encodeURIComponent(f).replace(/%2F/g, "/");
    return f;
  }
  function plural(n, w) { return n.toLocaleString() + " " + w + (n === 1 ? "" : "s"); }
  function sorter(a, b) {
    var k = st.sort;
    if (k === "size") return b[2] - a[2];
    if (k === "year") return (a[1] || "9999").localeCompare(b[1] || "9999") || a[0].localeCompare(b[0], undefined, { numeric: true });
    return a[0].localeCompare(b[0], undefined, { sensitivity: "base", numeric: true });
  }
  function fileRow(r) {
    return '<a class="file" href="' + href(r[3]) + '"><span>' + (r[1] && r[0].indexOf(r[1]) < 0 ? '<span class="y">' + esc(r[1]) + "</span>" : "") + esc(r[0]) +
      '</span><span class="m">' + esc(r[3].split(".").pop().toUpperCase()) + ", " + size(r[2]) + "</span></a>";
  }
  function matches() {
    var words = st.q.toLowerCase().split(/\s+/).filter(Boolean);
    return rows.filter(function (r) {
      var t = (r[0] + " " + r[4]).toLowerCase();
      for (var i = 0; i < words.length; i++) if (t.indexOf(words[i]) < 0) return false;
      return true;
    }).sort(sorter);
  }

  // one section: rows rendered when it is opened, the first FIRST of them, then "show all"
  function fillSection(d) {
    var list = d._rows.slice().sort(sorter), n = d._n || FIRST;
    d.querySelector(".files").innerHTML = list.slice(0, n).map(fileRow).join("") +
      (list.length > n ? '<button type="button" class="more">Show all ' + list.length.toLocaleString() + "</button>" : "");
  }
  function renderGroups() {
    var groups = {}, names;
    rows.forEach(function (r) { var g = r[4] || "Other"; (groups[g] = groups[g] || []).push(r); });
    names = Object.keys(groups).sort(function (a, b) { return a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" }); });
    count.textContent = plural(rows.length, "file") + " in " + plural(names.length, box.dataset.facet ? box.dataset.facet.toLowerCase() : "section") + ". Tap one to open it.";
    box.innerHTML = names.map(function (g, i) {
      return '<details class="sec" data-g="' + esc(g) + '"><summary><span class="t">' + esc(g) + '</span><span class="c">' +
        plural(groups[g].length, "file") + '</span></summary><div class="files"></div></details>';
    }).join("");
    var open = null;
    box.querySelectorAll("details").forEach(function (d) {
      d._rows = groups[d.dataset.g];
      d.addEventListener("toggle", function () {
        if (d.open) { fillSection(d); st.f = d.dataset.g; } else if (st.f === d.dataset.g) st.f = "";
        saveState();
      });
      if (st.f && d.dataset.g === st.f) open = d;
    });
    if (!open && names.length === 1) open = box.querySelector("details");
    if (open) { open.open = true; fillSection(open); if (st.f) setTimeout(function () { open.scrollIntoView({ block: "start" }); }, 0); }
    range.textContent = ""; more.hidden = true;
  }
  function renderMatches() {
    var out = matches(), n = out.length;
    count.textContent = n ? plural(n, "match") .replace("matchs", "matches") + " for “" + st.q + "”" : "";
    box.innerHTML = n ? '<div class="files">' + out.slice(0, shown).map(fileRow).join("") + "</div>"
      : '<p class="note">Nothing matches. Try fewer words.</p>';
    range.textContent = n > shown ? "Showing " + shown.toLocaleString() + " of " + n.toLocaleString() : "";
    more.hidden = n <= shown;
  }
  function render() {
    document.querySelectorAll("#sort button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.k === st.sort)); });
    var grouped = !st.q && rows.some(function (r) { return r[4]; });
    if (st.q) renderMatches();
    else if (grouped) renderGroups();
    else { st.q = ""; renderMatches(); count.textContent = plural(rows.length, "file"); }
    saveState();
  }

  var t;
  qw.addEventListener("input", function (e) { clearTimeout(t); t = setTimeout(function () { st.q = e.target.value.trim(); shown = PAGE; render(); }, 150); });
  $("sort").addEventListener("click", function (e) {
    var b = e.target.closest("button"); if (!b) return; st.sort = b.dataset.k;
    if (st.q || !rows.some(function (r) { return r[4]; })) render();
    else {                      // keep the sections as they are; re-sort the open ones
      document.querySelectorAll("#sort button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      box.querySelectorAll("details[open]").forEach(fillSection); saveState();
    }
  });
  box.addEventListener("click", function (e) {
    var b = e.target.closest("button.more"); if (!b) return;
    var d = b.closest("details"); d._n = d._rows.length; fillSection(d);
  });
  more.addEventListener("click", function () { shown += PAGE * 2; renderMatches(); });

  readState();
  fetch("files.json").then(function (r) { return r.json(); }).then(function (d) {
    rows = d.rows;
    hasYears = rows.some(function (r) { return r[1]; });
    if (hasYears && !/(^|&)s=/.test(location.hash.slice(1))) st.sort = "year";
    render();
  }).catch(function () { box.innerHTML = '<p class="note">The file list could not be loaded. <a href="./">Reload</a>, or browse the folders instead.</p>'; });
})();
