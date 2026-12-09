// The Chart.js theme (Change 14, D-176; D-103): chart colours come from the design tokens in
// css/tokens.css and follow light/dark. Load after chart.umd.min.js and before a page's own
// chart script, which asks TS.chartTheme() for its colours. When the theme changes, every
// chart on the page is re-coloured in place. Pages change without a reload (D-179): a page's
// charts are destroyed when it leaves, and its script draws them again through TS.onPage.
(function () {
  if (typeof Chart === "undefined") return;
  var NAMES = { series: "--ts-chart-series", muted: "--ts-chart-muted", soft: "--ts-chart-soft", grid: "--ts-chart-grid" };

  function read() {
    var style = getComputedStyle(document.documentElement);
    var theme = {};
    Object.keys(NAMES).forEach(function (key) { theme[key] = style.getPropertyValue(NAMES[key]).trim(); });
    return theme;
  }

  function defaults(theme) {
    Chart.defaults.color = theme.muted;
    Chart.defaults.borderColor = theme.grid;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  }

  var current = read();
  defaults(current);

  function swap(value, from, to) {
    if (Array.isArray(value)) return value.map(function (v) { return swap(v, from, to); });
    var found = Object.keys(from).filter(function (key) { return from[key] === value; })[0];
    return found ? to[found] : value;
  }

  document.addEventListener("ts:themechange", function () {
    var next = read();
    defaults(next);
    Object.keys(Chart.instances).forEach(function (id) {
      var chart = Chart.instances[id];
      chart.data.datasets.forEach(function (set) {
        set.backgroundColor = swap(set.backgroundColor, current, next);
        set.borderColor = swap(set.borderColor, current, next);
      });
      Object.keys(chart.options.scales || {}).forEach(function (axis) {
        var grid = chart.options.scales[axis].grid;
        if (grid && grid.color) grid.color = swap(grid.color, current, next);
      });
      chart.options.color = next.muted;
      chart.update("none");
    });
    current = next;
  });

  document.addEventListener("ts:pageleave", function () {
    Object.keys(Chart.instances).forEach(function (id) { Chart.instances[id].destroy(); });
  });

  window.TS = window.TS || {};
  window.TS.chartTheme = function () { return current; };
})();
