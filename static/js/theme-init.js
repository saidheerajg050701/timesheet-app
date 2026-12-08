// Runs in <head>, before the page paints (Change 14, D-176): light or dark, and whether the
// sidebar is collapsed. The theme follows the system unless this browser has a saved choice
// ("light" or "dark" under ts-theme); js/app.js handles the menu that changes it.
(function () {
  var root = document.documentElement;
  var choice = null;
  var collapsed = false;
  try {
    choice = localStorage.getItem("ts-theme");
    collapsed = localStorage.getItem("ts-sidebar") === "collapsed";
  } catch (e) { /* storage blocked: follow the system */ }
  if (choice !== "light" && choice !== "dark") choice = "system";
  var systemDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.setAttribute("data-theme-choice", choice);
  root.setAttribute("data-bs-theme", choice === "dark" || (choice === "system" && systemDark) ? "dark" : "light");
  if (collapsed) root.classList.add("sidebar-collapsed");
})();
