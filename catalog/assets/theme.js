// Day or Night colors for every page of the library (13 Nov 2026). Loaded in <head>, before the stylesheets,
// so a page never flashes the wrong colors. The choice is kept in a cookie rather than in the browser's page
// storage because Mail lives on its own port: a cookie is shared by http, https and :8443, page storage is not.
// It is remembered per device and per address (alexandria.lan and 10.42.0.1 each keep their own).
//   Night (the default)  <html data-theme="dark">     Day  <html data-theme="light">
// Buttons anywhere on a page:  <button data-theme-set="light">Day</button> <button data-theme-set="dark">Night</button>
// The Night sky page doesn't load this file: a star chart stays dark.
(function () {
  "use strict";
  var root = document.documentElement, BAR = { light: "#f4efe3", dark: "#142233" };
  function saved() {
    var m = document.cookie.match(/(?:^|;\s*)alx_theme=(light|dark)/);
    return m ? m[1] : "dark";
  }
  function show(t) {
    root.setAttribute("data-theme", t);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", BAR[t]);
    var bs = document.querySelectorAll("[data-theme-set]");
    for (var i = 0; i < bs.length; i++) bs[i].setAttribute("aria-pressed", bs[i].getAttribute("data-theme-set") === t ? "true" : "false");
  }
  function set(t) {
    if (t !== "light" && t !== "dark") return;
    try { document.cookie = "alx_theme=" + t + "; Path=/; Max-Age=315360000; SameSite=Lax"; } catch (e) { /* cookies off: this page only */ }
    show(t);
  }
  show(saved());
  document.addEventListener("DOMContentLoaded", function () { show(root.getAttribute("data-theme")); });
  document.addEventListener("click", function (e) {
    var b = e.target && e.target.closest ? e.target.closest("[data-theme-set]") : null;
    if (b) set(b.getAttribute("data-theme-set"));
  });
  // coming back to a page (Back button, another tab changed it): follow the saved choice
  window.addEventListener("pageshow", function () { show(saved()); });
  document.addEventListener("visibilitychange", function () { if (!document.hidden) show(saved()); });
  window.alxTheme = { get: saved, set: set };
})();
