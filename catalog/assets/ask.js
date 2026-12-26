// Alexandria "Ask Alex" page (/ask/): the question form. The answer box itself is assets/askalex.js,
// shared with Title search and Advanced search.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var A = window.AskAlex, box = new A.Box($("kbox"), { openLink: false });

  function status() { A.status(function (d) { $("kstate").innerHTML = A.statusText(d); }); }
  function ask(q) {
    $("kgo").disabled = true;
    box.ask(q, { kiwix: $("kkiwix").checked }, function () { $("kgo").disabled = false; status(); });
  }

  $("kform").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var q = $("kq").value.trim(); if (!q) { $("kq").focus(); return; }
    history.replaceState(null, "", "?q=" + encodeURIComponent(q));
    ask(q);
  });
  $("kq").addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && !ev.shiftKey) { ev.preventDefault(); $("kform").requestSubmit ? $("kform").requestSubmit() : $("kgo").click(); }
  });
  document.querySelectorAll(".qex").forEach(function (b) {
    b.addEventListener("click", function () { $("kq").value = b.textContent; $("kq").focus(); });
  });
  var p = new URLSearchParams(location.search), q0 = (p.get("q") || "").trim();
  if (q0) $("kq").value = q0;
  // asked from the Ask Alex button beside Search: answer straight away. A bare ?q= only fills the box,
  // because an answer costs about a minute of the Pi's time.
  if (q0 && p.get("go") === "1") {
    history.replaceState(null, "", "?q=" + encodeURIComponent(q0));
    ask(q0);
  }
  status();
})();
