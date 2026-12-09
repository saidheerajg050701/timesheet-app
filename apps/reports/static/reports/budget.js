// Reports → Project budget (Change 12, D-170): cost to date against budget per project.
// Data only from the json_script block #budget-chart-data; the table below the chart has the
// same numbers, so nothing depends on this file.
// Started for every page through TS.onPage (D-179): pages change without a reload.
window.TS.onPage(function () {
  var source = document.getElementById("budget-chart-data");
  var canvas = document.getElementById("budget-chart");
  if (!source || !canvas || typeof Chart === "undefined" || !window.TS) return;
  var data = JSON.parse(source.textContent);
  // Colours come from the design tokens through js/charts.js (D-103, D-176).
  var theme = window.TS.chartTheme();
  var SERIES = theme.series;
  var MUTED = theme.muted; // reference line and axis text
  var GRID = theme.grid;
  function usd(value) {
    return "$" + Number(value).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  new Chart(canvas, {
    type: "bar",
    data: {
      labels: data.map(function (p) { return p.label; }),
      datasets: [
        { label: "Total cost to date", data: data.map(function (p) { return p.cost; }),
          backgroundColor: SERIES, borderRadius: 4, borderSkipped: "start", maxBarThickness: 14 },
        { label: "Budget", data: data.map(function (p) { return p.budget; }),
          backgroundColor: theme.soft, borderRadius: 4, borderSkipped: "start", maxBarThickness: 14 },
      ],
    },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: GRID }, border: { display: false }, beginAtZero: true,
          ticks: { callback: function (v) { return usd(v).replace(".00", ""); } } },
        y: { grid: { display: false }, border: { display: false } },
      },
      plugins: {
        legend: { position: "bottom" },
        tooltip: { callbacks: { label: function (c) {
          return c.dataset.label + ": " + (c.parsed.x === null ? "No budget set" : usd(c.parsed.x));
        } } },
      },
    },
  });
});
