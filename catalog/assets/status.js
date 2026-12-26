// Live readings, if the Pi publishes them to /status/live.json ({"temp_c":52,"uptime":"3 days"}).
(function () {
  fetch("live.json", { cache: "no-store" }).then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (d) {
    if (d.temp_c != null) document.getElementById("temp").textContent = Math.round(d.temp_c) + " °C";
    if (d.uptime) document.getElementById("uptime").textContent = "up " + d.uptime;
  }).catch(function () {});
})();
