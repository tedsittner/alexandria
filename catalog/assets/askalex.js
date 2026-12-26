// Alexandria "Ask Alex" answer box, shared by /ask/, Title search and Advanced search.
// AskAlex.Box(el) draws the stage line, the answer as it is written, and the numbered sources, then links to
// Advanced search with the same words. On the search pages this file also adds the Ask Alex card and buttons.
// The Pi answers one question at a time and an answer takes about a minute, so nothing here asks on its own:
// every answer starts from a tap.
(function () {
  "use strict";
  var API = "/api/ask/";
  var CSS = ".ax{margin:4px 0 14px}.axstage{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:14px;min-height:28px;margin:6px 0 8px}" +
    ".axstage button{height:32px;padding:0 14px;border-radius:8px;border:1px solid var(--line);background:var(--panel);color:var(--ink2);font:14px var(--sans);cursor:pointer}" +
    ".axans{border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:10px;background:var(--panel);padding:14px 18px;font-size:17px;line-height:1.55;color:var(--ink)}" +
    ".axans p{margin:0 0 10px}.axans ul{margin:0 0 10px;padding-left:22px}.axans li{margin:3px 0}" +
    ".axans a.cite{color:var(--accent);text-decoration:none;font:600 13px var(--mono);vertical-align:super;padding:0 1px}" +
    ".axans .cursor{display:inline-block;width:8px;height:1em;background:var(--accent);vertical-align:text-bottom;animation:axb 1s steps(2) infinite}@keyframes axb{50%{opacity:0}}" +
    ".axwarn{margin:10px 0;font-size:14px}.axlabel{margin:14px 0 8px}" +
    ".axsrcs{display:flex;flex-direction:column;gap:10px}.axsrc{border:1px solid var(--line);border-radius:10px;background:var(--panel);padding:12px 16px}" +
    ".axsrc.hl{border-color:var(--accent)}.axhead{display:flex;gap:10px;align-items:baseline}.axnum{font:600 13px var(--mono);color:var(--accent);min-width:2.2em}" +
    ".axtitle{font-weight:600;font-size:16px;color:var(--ink);text-decoration:none}.axmeta{color:var(--faint);font:12px var(--mono);margin:3px 0 6px 3.2em}" +
    ".axtext{color:var(--ink3);font-size:14px;line-height:1.45;margin-left:3.2em;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;cursor:pointer}" +
    ".axtext.open{display:block}.axtext mark{background:none;color:var(--accent);font-weight:600}" +
    ".axopen{margin:6px 0 0 3.2em;display:inline-block;color:var(--accent);font-size:14px;text-decoration:none}" +
    ".axmore{display:flex;flex-wrap:wrap;gap:8px 20px;margin:12px 0 0;font-size:15px}.axmore a{color:var(--accent);text-decoration:none}" +
    ".axcard{border:1px solid var(--accent);border-radius:12px;background:var(--panel);padding:12px 16px;margin:4px 0 16px}" +
    ".axcard .axq{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;justify-content:space-between}" +
    ".axcard .axqt{font-size:16px;color:var(--ink)}.axcard .axqt b{color:var(--accent);font-weight:600}" +
    ".axgo{display:inline-flex;align-items:center;gap:8px;height:44px;padding:0 18px;border-radius:10px;border:1px solid var(--accent);background:var(--accent);color:#111;font:600 15px var(--sans);cursor:pointer}" +
    ".axgo:disabled{opacity:.5}.axgo svg{flex:none}" +
    ".axpanel{grid-column:1/-1;border:1px solid var(--accent);border-radius:12px;background:var(--panel);padding:12px 16px;margin:6px 0 4px}" +
    ".axpanel textarea{width:100%;box-sizing:border-box;min-height:56px;padding:10px;background:var(--bg);border:1px solid var(--line);border-radius:10px;color:var(--ink);font:17px/1.4 var(--sans);resize:vertical}" +
    ".axpanel .axrow{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-top:8px}" +
    ".axpanel .axscope{color:var(--muted);font-size:14px}[hidden]{display:none!important}";
  var ICON = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-5A8 8 0 1 1 21 12z"></path><path d="M10 9.6a2.2 2.2 0 1 1 2.9 2.1c-.6.2-.9.7-.9 1.3v.5"></path><path d="M12 16.3v.1"></path></svg>';

  function e(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function rx(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  function el(html) { var d = document.createElement("div"); d.innerHTML = html; return d.firstChild; }

  (function () { var s = document.createElement("style"); s.textContent = CSS; document.head.appendChild(s); })();

  // a question rather than a title search: a question word first, a question mark, or a long phrase
  function looksLikeQuestion(q) {
    q = (q || "").trim();
    if (!q) return false;
    if (/\?\s*$/.test(q)) return true;
    if (/^(how|what|why|when|where|which|who|can|could|should|is|are|do|does|will|would)\b/i.test(q) && q.split(/\s+/).length >= 3) return true;
    return q.split(/\s+/).length >= 5;
  }

  function status(cb) {
    fetch(API + "status").then(function (r) { return r.json(); }).then(function (d) { cb(d); })
      .catch(function () { cb(null); });
  }
  function statusText(d) {
    if (!d) return "The ask service isn’t answering. Titles and Inside the books still work.";
    var m = String(d.model || "").replace(/\.gguf$/, "").replace(/-Q\d.*$/, "");
    return d.ready ? "Language model ready: " + e(m) + (d.busy ? " &middot; answering another question right now" : "") + "."
      : "The language model isn’t running or is still starting. Questions will still list the matching passages.";
  }

  // where the site's pages are, from this page's own address (works at any depth, on http and https)
  var ROOT = (function () {
    var s = document.querySelector('script[src*="askalex.js"]');
    return s ? s.src.replace(/assets\/askalex\.js.*$/, "") : "/";
  })();

  function Box(host, opt) {
    opt = opt || {};
    this.opt = opt;
    this.root = el('<div class="ax"><div class="axstage"><span class="axmsg"></span><button type="button" class="axstop" hidden>Stop</button></div>' +
      '<div class="axans" hidden></div>' +
      '<p class="callout axwarn" hidden>A small language model on this computer wrote this from the passages below. It can misread them or leave things out. ' +
      '<b>Read the source before you act on it</b>, especially for medicine and doses, food safety, and electrical or structural work.</p>' +
      '<h2 class="label axlabel" hidden>SOURCES</h2><div class="axsrcs"></div>' +
      '<p class="axmore" hidden><a class="axadv" href="#">See every match inside the books &rarr;</a>' +
      (opt.openLink === false ? "" : '<a class="axopenask" href="#">Open in Ask Alex &rarr;</a>') + '</p></div>');
    host.appendChild(this.root);
    this.ctl = null; this.answer = ""; this.sources = []; this.terms = [];
    var self = this, q = function (c) { return self.root.querySelector(c); };
    this.$ = q;
    q(".axstop").addEventListener("click", function () { if (self.ctl) self.ctl.abort(); });
    q(".axsrcs").addEventListener("click", function (ev) { var t = ev.target.closest(".axtext"); if (t) t.classList.toggle("open"); });
    q(".axans").addEventListener("click", function (ev) {
      var a = ev.target.closest("a.cite"); if (!a) return;
      ev.preventDefault();
      var box = self.root.querySelector('.axsrc[data-n="' + a.dataset.n + '"]'); if (!box) return;
      self.root.querySelectorAll(".axsrc.hl").forEach(function (x) { x.classList.remove("hl"); });
      box.classList.add("hl"); box.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  Box.prototype.marks = function (text) {
    var h = e(text);
    this.terms.forEach(function (t) {
      var p = t.length <= 4 ? t : t.slice(0, Math.max(4, t.length - 3));
      h = h.replace(new RegExp("\\b(" + rx(p) + "[a-z]*)", "gi"), "<mark>$1</mark>");
    });
    return h;
  };

  // the answer: escaped, then light markdown (bold, bullet lists, paragraphs) and [n] citations as links
  Box.prototype.fmt = function (t, live) {
    var srcs = this.sources;
    var lines = e(t.trim()).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").split(/\n/), out = [], list = false;
    lines.forEach(function (l) {
      var m = l.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (m) { if (!list) { out.push("<ul>"); list = true; } out.push("<li>" + m[1] + "</li>"); return; }
      if (list) { out.push("</ul>"); list = false; }
      if (l.trim()) out.push("<p>" + l + "</p>");
    });
    if (list) out.push("</ul>");
    var h = out.join("").replace(/\[(\d+(?:\s*[,–-]\s*\d+)*)\]/g, function (all, nums) {
      return nums.split(/\s*[,–-]\s*/).map(function (n) {
        return srcs[n - 1] ? '<a class="cite" href="#" data-n="' + n + '">[' + n + ']</a>' : "[" + n + "]";
      }).join("");
    });
    if (live) h = h.replace(/(<\/p>|<\/li><\/ul>)?$/, function (end) { return '<span class="cursor"></span>' + (end || ""); });
    return h || (live ? '<span class="cursor"></span>' : "");
  };

  Box.prototype.showSources = function () {
    var self = this;
    this.$(".axlabel").hidden = !this.sources.length;
    this.$(".axsrcs").innerHTML = this.sources.map(function (s, i) {
      var meta = (s.kind === "pdf" ? [s.where, s.collection, s.year] : ["Kiwix", s.where]).filter(Boolean).map(e).join(" &middot; ");
      return '<div class="axsrc" data-n="' + (i + 1) + '"><div class="axhead"><span class="axnum">[' + (i + 1) + ']</span>' +
        '<a class="axtitle" href="' + e(s.href) + '">' + e(s.title) + '</a></div><div class="axmeta">' + meta + '</div>' +
        '<div class="axtext" title="Tap to show the whole passage">' + self.marks(s.text) + '</div>' +
        '<a class="axopen" href="' + e(s.href) + '">' + (s.kind === "pdf" ? "Open at this page &rarr;" : "Open the article &rarr;") + '</a></div>';
    }).join("");
  };

  // the reverse trip: Advanced search with Alex's key words and the same filters
  Box.prototype.links = function (q, f, matched) {
    var p = new URLSearchParams();
    if (this.terms.length) p.set("q", this.terms.join(" "));
    if (matched && matched !== "all words" && this.terms.length > 1) p.set("how", "any");
    ["shelf", "item", "from", "to"].forEach(function (k) { if (f[k]) p.set(k, f[k]); });
    this.$(".axadv").href = ROOT + "search/?t=text&" + p.toString();
    var o = this.$(".axopenask");
    if (o) o.href = ROOT + "ask/?q=" + encodeURIComponent(q);
    this.$(".axmore").hidden = !this.terms.length;
  };

  Box.prototype.stop = function () { if (this.ctl) this.ctl.abort(); };

  // f: {kiwix: true|false, shelf, item, from, to}; onDone(state) is called when it finishes either way
  Box.prototype.ask = function (q, f, onDone) {
    var self = this, $ = this.$;
    f = f || {};
    if (this.ctl) this.ctl.abort();
    var ctl = this.ctl = new AbortController();
    this.answer = ""; this.sources = []; this.terms = [];
    $(".axans").hidden = true; $(".axwarn").hidden = true; $(".axsrcs").innerHTML = ""; $(".axlabel").hidden = true; $(".axmore").hidden = true;
    var msg = $(".axmsg"), base = "Sending the question…", t0 = Date.now(), buf = "", matched = "", finished = false;
    msg.textContent = base; $(".axstop").hidden = false;
    var timer = setInterval(function () { if (base) msg.textContent = base + " " + Math.round((Date.now() - t0) / 1000) + " s"; }, 1000);
    function stage(t) { base = t; msg.textContent = t; }
    function done(html) {
      if (finished) return; finished = true;
      clearInterval(timer); $(".axstop").hidden = true; base = "";
      if (self.ctl === ctl) self.ctl = null;
      if (self.answer) $(".axans").innerHTML = self.fmt(self.answer, false);
      if (html != null) msg.innerHTML = html;
      self.links(q, f, matched);
      if (onDone) onDone();
    }
    function handle(ev) {
      if (ev.type === "stage") stage(ev.text);
      else if (ev.type === "sources") { self.sources = ev.sources || []; self.terms = ev.terms || []; matched = ev.matched || ""; self.showSources(); self.links(q, f, matched); }
      else if (ev.type === "t") {
        if (!self.answer) { $(".axans").hidden = false; $(".axwarn").hidden = false; stage("Writing…"); }
        self.answer += ev.t; $(".axans").innerHTML = self.fmt(self.answer, true);
      } else if (ev.type === "busy" || ev.type === "error") done(e(ev.text));
      else if (ev.type === "done") {
        if (ev.text) { done(e(ev.text)); return; }
        done("Answered in " + Math.round((Date.now() - t0) / 1000) + " s" +
          (ev.write_tps ? " &middot; read " + ev.read_tps + ", wrote " + ev.write_tps + " tokens/s" : "") + ". Tap a number to see its source.");
      }
    }
    var p = { q: q, kiwix: f.kiwix === false ? "0" : "1" };
    ["shelf", "item", "from", "to"].forEach(function (k) { if (f[k]) p[k] = f[k]; });
    fetch(API + "ask?" + new URLSearchParams(p).toString(), { signal: ctl.signal }).then(function (r) {
      if (!r.ok || !r.body) throw new Error("http " + r.status);
      var rd = r.body.getReader(), dec = new TextDecoder();
      function pump() {
        return rd.read().then(function (x) {
          if (x.done) { if (buf.trim()) try { handle(JSON.parse(buf)); } catch (err) {} done(null); return; }
          buf += dec.decode(x.value, { stream: true });
          var lines = buf.split("\n"); buf = lines.pop();
          lines.forEach(function (l) { if (l.trim()) try { handle(JSON.parse(l)); } catch (err) {} });
          return pump();
        });
      }
      return pump();
    }).catch(function (err) {
      if (err && err.name === "AbortError") { done("Stopped."); return; }
      done("The ask service isn’t answering. Titles and Inside the books still work.");
    });
  };

  window.AskAlex = { Box: Box, status: status, statusText: statusText, looksLikeQuestion: looksLikeQuestion, icon: ICON, e: e };

  // ---------------------------------------------------------------- Title search page: the Ask Alex card
  function onTitleSearch() {
    var items = document.getElementById("items"), st = document.getElementById("status"), input = document.getElementById("q");
    if (!items || !st || !input || !input.form || document.getElementById("aform")) return false;
    var card = el('<div class="axcard" hidden><div class="axq"><span class="axqt"></span>' +
      '<button type="button" class="axgo">' + ICON + '<span>Ask Alex</span></button></div><div class="axout"></div></div>');
    st.parentNode.insertBefore(card, st.nextSibling);
    var box = null, asked = "";
    function current() { return (new URLSearchParams(location.search).get("q") || "").trim(); }
    function refresh() {
      var q = current();
      if (q === asked) return;                                       // keep an answer that's on screen for this question
      if (box) { box.stop(); card.querySelector(".axout").innerHTML = ""; box = null; }
      asked = "";
      card.querySelector(".axgo").disabled = false;
      card.hidden = !looksLikeQuestion(q);
      card.querySelector(".axqt").innerHTML = "Sounds like a question. <b>Ask Alex</b> to answer it from the library, with sources.";
    }
    function go(q) {
      q = (q || "").trim(); if (!q) return;
      card.hidden = false; asked = q;
      card.querySelector(".axqt").innerHTML = "Alex is answering: <b>" + e(q) + "</b>";
      if (!box) box = new Box(card.querySelector(".axout"));
      var btn = card.querySelector(".axgo"); btn.disabled = true;
      box.ask(q, { kiwix: true }, function () { btn.disabled = false; });
    }
    card.querySelector(".axgo").addEventListener("click", function () { go(current() || input.value); });
    // the Ask Alex button beside Search answers here instead of leaving the page
    var ab = input.form.querySelector("button.askalex");
    if (ab) ab.addEventListener("click", function (ev) {
      var q = input.value.trim(); if (!q) return;                     // empty: go to the Ask Alex page as normal
      ev.preventDefault();
      history.replaceState(null, "", "?q=" + encodeURIComponent(q));
      input.form.dispatchEvent(new Event("submit", { cancelable: true }));  // let title search show its matches too
      go(q);
    });
    input.form.addEventListener("submit", function () { setTimeout(refresh, 0); });
    refresh();
    if (new URLSearchParams(location.search).get("go") === "1" && current()) go(current());
    return true;
  }

  // ---------------------------------------------------------------- Advanced search: ask about these results
  function onAdvanced() {
    var form = document.getElementById("aform");
    if (!form) return false;
    var acts = form.querySelector(".actions");
    var old = acts.querySelector('a.btn[href$="/ask/"]');                   // the plain "Ask Alex instead" link
    var btn = el('<button type="button" class="axgo" id="aaskalex">' + ICON + '<span>Ask Alex about these results</span></button>');
    if (old) acts.replaceChild(btn, old); else acts.appendChild(btn);
    var panel = el('<div class="axpanel" hidden><label class="vh" for="axq">Your question</label>' +
      '<textarea id="axq" rows="2" maxlength="500" placeholder="Ask a question in plain words"></textarea>' +
      '<div class="axrow"><span class="axscope"></span><button type="button" class="axgo axask">' + ICON + '<span>Ask</span></button></div>' +
      '<div class="axout"></div></div>');
    form.parentNode.insertBefore(panel, form.nextSibling);
    var box = null, $ = function (id) { return document.getElementById(id); };
    function filters() {
      var f = { kiwix: false, shelf: $("ashelf").value, item: $("aitem").value, from: $("afrom").value.trim(), to: $("ato").value.trim() };
      var bits = [];
      if (f.item) bits.push($("aitem").options[$("aitem").selectedIndex].text.replace(/ \(scans.*$/, ""));
      else if (f.shelf) bits.push($("ashelf").options[$("ashelf").selectedIndex].text + " shelf");
      if (f.from && f.to) bits.push(f.from + "–" + f.to);
      else if (f.from) bits.push("from " + f.from + " on");
      else if (f.to) bits.push("up to " + f.to);
      f.scope = bits.length ? "Alex answers only from the PDFs in: " + bits.join(" · ") + "." : "Alex answers from all the PDFs (the same ones Advanced search covers).";
      return f;
    }
    function ask() {
      var q = $("axq").value.trim(); if (!q) { $("axq").focus(); return; }
      var f = filters(); panel.querySelector(".axscope").textContent = f.scope;
      if (!box) box = new Box(panel.querySelector(".axout"));
      var b = panel.querySelector(".axask"); b.disabled = true;
      box.ask(q, f, function () { b.disabled = false; });
    }
    btn.addEventListener("click", function () {
      var opening = panel.hidden;
      panel.hidden = false;
      if (opening && !$("axq").value.trim()) $("axq").value = $("aq").value.replace(/[*"]/g, "").trim();
      panel.querySelector(".axscope").textContent = filters().scope;
      $("axq").focus();
    });
    ["ashelf", "aitem", "afrom", "ato"].forEach(function (id) {
      $(id).addEventListener("change", function () { panel.querySelector(".axscope").textContent = filters().scope; });
    });
    panel.querySelector(".axask").addEventListener("click", ask);
    $("axq").addEventListener("keydown", function (ev) { if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); ask(); } });
    return true;
  }

  // the Search page (assets/searchall.js) has its own Ask Alex tab; the old hooks are for the older pages
  function hooks() { if (document.getElementById("stabs")) return; onAdvanced() || onTitleSearch(); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", hooks);
  else hooks();
})();
