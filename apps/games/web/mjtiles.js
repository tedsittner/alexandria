/* Mahjong tile faces (own drawings), shared by Mahjong Solitaire and the 4-player game.
   Codes: m1-m9 characters, p1-p9 dots, s1-s9 bamboo, z1-z4 winds E S W N, z5 white / z6 green / z7 red dragon,
   f1-f4 flowers, x1-x4 seasons. Tiles are sized by the --tw variable on a container. */
window.MJ = (function () {
  var NUM = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九"];
  var WIND = { z1: ["東", "E"], z2: ["南", "S"], z3: ["西", "W"], z4: ["北", "N"] };
  var FLOWER = ["", "梅", "蘭", "菊", "竹"], SEASON = ["", "春", "夏", "秋", "冬"];
  var SPOTS = {           // positions in a 30 x 40 face
    1: [[15, 20]], 2: [[15, 11], [15, 29]], 3: [[7, 9], [15, 20], [23, 31]], 4: [[9, 11], [21, 11], [9, 29], [21, 29]],
    5: [[8, 9], [22, 9], [15, 20], [8, 31], [22, 31]], 6: [[9, 8], [21, 8], [9, 20], [21, 20], [9, 32], [21, 32]],
    7: [[7, 6], [15, 10], [23, 14], [9, 24], [21, 24], [9, 34], [21, 34]],
    8: [[9, 6], [21, 6], [9, 15], [21, 15], [9, 25], [21, 25], [9, 34], [21, 34]],
    9: [[7, 8], [15, 8], [23, 8], [7, 20], [15, 20], [23, 20], [7, 32], [15, 32], [23, 32]] };
  var DOTC = ["#2f6fc4", "#c8463c", "#3f8a4a"];

  function dots(n) {
    var r = n === 1 ? 9 : n <= 4 ? 5.2 : n <= 6 ? 4.6 : 4;
    return '<svg viewBox="0 0 30 40" class="mjsvg">' + SPOTS[n].map(function (p, i) {
      var c = n === 1 ? "#c8463c" : DOTC[(i + n) % 3];
      return '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + r + '" fill="none" stroke="' + c + '" stroke-width="2.2"/><circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + (r * 0.4) + '" fill="' + c + '"/>';
    }).join("") + "</svg>";
  }
  function bamboo(n) {
    if (n === 1) return '<svg viewBox="0 0 30 40" class="mjsvg"><path d="M15 6 C 7 12, 7 22, 15 34 C 23 22, 23 12, 15 6 Z" fill="#3f8a4a"/><circle cx="15" cy="15" r="3" fill="#c8463c"/><path d="M15 20 L15 34" stroke="#2a5f33" stroke-width="2"/></svg>';
    return '<svg viewBox="0 0 30 40" class="mjsvg">' + SPOTS[n].map(function (p, i) {
      var c = (n === 5 || n === 9) && i === Math.floor(n / 2) ? "#c8463c" : "#3f8a4a";
      return '<rect x="' + (p[0] - 2.2) + '" y="' + (p[1] - (n > 6 ? 4 : 5.5)) + '" width="4.4" height="' + (n > 6 ? 8 : 11) + '" rx="1.5" fill="' + c + '"/><line x1="' + (p[0] - 2.2) + '" y1="' + p[1] + '" x2="' + (p[0] + 2.2) + '" y2="' + p[1] + '" stroke="#f3eee3" stroke-width=".8"/>';
    }).join("") + "</svg>";
  }
  function face(c) {
    var s = c.charAt(0), n = +c.slice(1);
    if (s === "p") return dots(n) + '<span class="mjc">' + n + "</span>";
    if (s === "s") return bamboo(n) + '<span class="mjc">' + n + "</span>";
    if (s === "m") return '<span class="mjbig">' + NUM[n] + '</span><span class="mjwan">萬</span><span class="mjc">' + n + "</span>";
    if (s === "z") {
      if (n <= 4) return '<span class="mjhan">' + WIND[c][0] + '</span><span class="mjc">' + WIND[c][1] + "</span>";
      if (n === 5) return '<span class="mjwhite"></span><span class="mjc">Wh</span>';
      if (n === 6) return '<span class="mjhan green">發</span><span class="mjc">G</span>';
      return '<span class="mjhan red">中</span><span class="mjc">R</span>';
    }
    if (s === "f") return '<span class="mjhan flower">' + FLOWER[n] + '</span><span class="mjc">F' + n + "</span>";
    return '<span class="mjhan season">' + SEASON[n] + '</span><span class="mjc">S' + n + "</span>";
  }
  function tile(c, cls, attrs) {
    return '<span class="mjt' + (cls ? " " + cls : "") + '"' + (attrs || "") + ">" + (c ? face(c) : "") + "</span>";
  }
  function name(c) {
    var s = c.charAt(0), n = +c.slice(1);
    return s === "m" ? n + " of characters" : s === "p" ? n + " of dots" : s === "s" ? n + " of bamboo" :
      s === "z" ? ["", "East wind", "South wind", "West wind", "North wind", "White dragon", "Green dragon", "Red dragon"][n] :
      s === "f" ? "Flower " + n : "Season " + n;
  }
  return { tile: tile, name: name };
})();
