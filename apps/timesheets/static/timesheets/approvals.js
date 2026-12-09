// Approvals: the filter tabs (Change 14, D-177). They only show or hide rows that are already
// on the page (each row lists its tabs in data-filters); nothing is asked from the server and
// who can be approved doesn't change. A row that is hidden is unticked, so "Bulk approve
// selected" only ever acts on rows you can see.
// Started for every page through TS.onPage (D-179): pages change without a reload.
window.TS.onPage(function () {
  var tabs = document.querySelectorAll("#approval-filters [data-filter]");
  var rows = document.querySelectorAll("#approval-rows tbody tr[data-employee]");
  var empty = document.getElementById("filter-empty");
  if (!tabs.length) return;

  function show(filter) {
    var visible = 0;
    rows.forEach(function (row) {
      var match = filter === "all" || (" " + row.getAttribute("data-filters") + " ").indexOf(" " + filter + " ") !== -1;
      row.hidden = !match;
      if (match) visible += 1;
      else row.querySelectorAll("input[type=checkbox]").forEach(function (box) { box.checked = false; });
    });
    if (empty) empty.hidden = visible > 0 || rows.length === 0;
    tabs.forEach(function (tab) { tab.setAttribute("aria-pressed", String(tab.getAttribute("data-filter") === filter)); });
  }

  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () { show(tab.getAttribute("data-filter")); });
  });
});
