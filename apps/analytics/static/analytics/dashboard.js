// Dashboard charts (FR-5). Data comes only from the json_script block #dashboard-data
// (D-80); every chart has a table with the same numbers, so nothing depends on this file.
// Started for every page through TS.onPage (D-179): pages change without a reload.
window.TS.onPage(function () {
  var source = document.getElementById("dashboard-data");
  if (!source || typeof Chart === "undefined" || !window.TS) return;
  var data = JSON.parse(source.textContent);

  // Colours come from the design tokens through js/charts.js (D-103, D-176).
  var theme = window.TS.chartTheme();
  var SERIES = theme.series;
  var MUTED = theme.muted; // reference line and axis text
  var GRID = theme.grid;

  function hours(value) {
    return Number(value).toFixed(2) + " h";
  }

  function draw(id, config) {
    var canvas = document.getElementById(id);
    if (canvas) new Chart(canvas, config);
  }

  var axis = { grid: { color: GRID }, border: { display: false }, beginAtZero: true };
  var noGrid = { grid: { display: false }, border: { display: false } };
  var tooltip = { callbacks: { label: function (c) { return c.dataset.label + ": " + hours(c.parsed[c.chart.options.indexAxis === "y" ? "x" : "y"]); } } };

  draw("hours-chart", {
    data: {
      labels: data.weeks.map(function (w) { return w.label; }),
      datasets: [
        { type: "bar", label: "Hours worked", data: data.weeks.map(function (w) { return w.worked; }),
          backgroundColor: SERIES, borderRadius: 4, borderSkipped: "bottom", maxBarThickness: 28 },
        { type: "line", label: "Expected", data: data.weeks.map(function (w) { return w.expected; }),
          borderColor: MUTED, borderDash: [6, 4], borderWidth: 2, pointRadius: 0, stepped: "middle" },
      ],
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: { y: axis, x: noGrid },
      plugins: { tooltip: tooltip, legend: { position: "bottom" } },
    },
  });

  // "Task not recorded" (history, D-153) is drawn muted; its label says the same thing.
  function colours(rows) {
    return rows.map(function (r) { return r.unrecorded ? MUTED : SERIES; });
  }

  [["projects-chart", data.projects], ["categories-chart", data.categories], ["tasks-chart", data.tasks]].forEach(function (pair) {
    draw(pair[0], {
      type: "bar",
      data: {
        labels: pair[1].map(function (r) { return r.label; }),
        datasets: [{ label: "Hours", data: pair[1].map(function (r) { return r.hours; }),
          backgroundColor: colours(pair[1]), borderRadius: 4, borderSkipped: "start", maxBarThickness: 22 }],
      },
      options: {
        indexAxis: "y",
        maintainAspectRatio: false,
        scales: { x: axis, y: noGrid },
        plugins: { legend: { display: false }, tooltip: tooltip },
      },
    });
  });
});
