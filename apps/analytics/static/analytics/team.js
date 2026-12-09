// Team charts (FR-6). Data only from the json_script block #team-data (D-80); every chart
// has a table with the same numbers. Same style and validated colour as the dashboard.
// Started for every page through TS.onPage (D-179): pages change without a reload.
window.TS.onPage(function () {
  var source = document.getElementById("team-data");
  if (!source || typeof Chart === "undefined" || !window.TS) return;
  var data = JSON.parse(source.textContent);
  // Colours come from the design tokens through js/charts.js (D-103, D-176).
  var theme = window.TS.chartTheme();
  var SERIES = theme.series;
  var MUTED = theme.muted; // reference line and axis text
  var GRID = theme.grid;
  var axis = { grid: { color: GRID }, border: { display: false }, beginAtZero: true };
  var noGrid = { grid: { display: false }, border: { display: false } };
  function label(c) {
    var value = c.parsed[c.chart.options.indexAxis === "y" ? "x" : "y"];
    return c.dataset.label + ": " + Number(value).toFixed(2) + " h";
  }

  var hours = document.getElementById("team-hours-chart");
  if (hours) {
    new Chart(hours, {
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
        plugins: { legend: { position: "bottom" }, tooltip: { callbacks: { label: label } } },
      },
    });
  }

  // Hours by project and by task; "Task not recorded" (history, D-153) is drawn muted.
  [["team-projects-chart", data.projects], ["team-tasks-chart", data.tasks]].forEach(function (pair) {
    var canvas = document.getElementById(pair[0]);
    if (!canvas) return;
    new Chart(canvas, {
      type: "bar",
      data: {
        labels: pair[1].map(function (p) { return p.label; }),
        datasets: [{ label: "Hours", data: pair[1].map(function (p) { return p.hours; }),
          backgroundColor: pair[1].map(function (p) { return p.unrecorded ? MUTED : SERIES; }),
          borderRadius: 4, borderSkipped: "start", maxBarThickness: 22 }],
      },
      options: {
        indexAxis: "y",
        maintainAspectRatio: false,
        scales: { x: axis, y: noGrid },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: label } } },
      },
    });
  });
});
