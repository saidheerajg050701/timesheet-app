// Keyboard help (Change 15, D-182): "?" opens the "Keyboard shortcuts" dialog
// (templates/includes/shortcuts.html); so does "Keyboard shortcuts" in your menu. Esc closes
// it, as it closes every dialog and menu (the browser's and Bootstrap's own behaviour). The
// weekly grid's arrow keys live with the grid, in timesheets/grid.js.
(function () {
  function dialog() {
    return document.getElementById("shortcuts");
  }

  function typing(target) {
    return !!(target && target.closest && target.closest("input, textarea, select, [contenteditable]"));
  }

  document.addEventListener("keydown", function (event) {
    if (event.key !== "?" || event.ctrlKey || event.metaKey || event.altKey) return;
    var help = dialog();
    // Not while typing (a "?" belongs in a note), and not on top of another dialog.
    if (!help || typing(event.target) || document.querySelector("dialog[open]")) return;
    event.preventDefault();
    help.showModal();
  });

  document.addEventListener("click", function (event) {
    var help = dialog();
    if (!help) return;
    if (event.target.closest("[data-shortcuts-open]") && !help.open) help.showModal();
    else if (event.target.closest("[data-shortcuts-close]")) help.close();
  });
})();
