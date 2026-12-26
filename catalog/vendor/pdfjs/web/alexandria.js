// Alexandria library settings for the PDF.js viewer: read-only, no PDF scripts, contents sidebar
// when the book has one, and a way back to the library. Loaded before viewer.mjs runs.
document.addEventListener("webviewerloaded", function (e) {
  var o = (e.detail && e.detail.source || window).PDFViewerApplicationOptions;
  if (!o) return;
  o.set("disablePreferences", true);   // the same settings on every device
  o.set("annotationEditorMode", -1);   // no drawing or highlighting tools
  o.set("enableScripting", false);     // never run JavaScript embedded in a PDF
  o.set("sidebarViewOnLoad", 0);       // start with the sidebar closed
});
document.addEventListener("DOMContentLoaded", function () {
  var left = document.getElementById("toolbarViewerLeft");
  if (!left) return;
  var a = document.createElement("a");
  a.id = "alxBack";
  a.href = "/";
  a.textContent = "← Library";
  a.title = "Back to the library";
  a.addEventListener("click", function (ev) {
    var same = false;
    try { same = document.referrer && new URL(document.referrer).origin === location.origin; } catch (x) {}
    if (same && history.length > 1) { ev.preventDefault(); history.back(); }
  });
  left.insertBefore(a, left.firstChild);
});
