// Site-wide behaviour of the layout (Change 14, D-176): the theme menu, the collapsible
// sidebar, toasts and the loading bar for HTMX requests. Plain JavaScript, no build step.
// Everything still works without it: pages are rendered on the server.
(function () {
  var root = document.documentElement;

  function store(key, value) {
    try {
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
    } catch (e) { /* storage blocked: the choice lasts for this page only */ }
  }

  // ---- Theme: System / Light / Dark, remembered per browser ---------------------------
  var systemDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function applyTheme(choice) {
    var dark = choice === "dark" || (choice === "system" && systemDark && systemDark.matches);
    var theme = dark ? "dark" : "light";
    var changed = root.getAttribute("data-bs-theme") !== theme;
    root.setAttribute("data-theme-choice", choice);
    root.setAttribute("data-bs-theme", theme);
    document.querySelectorAll("[data-theme-choice][aria-pressed]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.getAttribute("data-theme-choice") === choice));
    });
    if (changed) document.dispatchEvent(new CustomEvent("ts:themechange", { detail: { theme: theme } }));
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-theme-choice]");
    if (!button) return;
    var choice = button.getAttribute("data-theme-choice");
    store("ts-theme", choice === "system" ? null : choice);
    applyTheme(choice);
  });
  if (systemDark && systemDark.addEventListener) {
    systemDark.addEventListener("change", function () {
      if (root.getAttribute("data-theme-choice") === "system") applyTheme("system");
    });
  }
  applyTheme(root.getAttribute("data-theme-choice") || "system");

  // ---- Sidebar: collapse to icons on desktop, remembered per browser -------------------
  var collapse = document.getElementById("sidebar-collapse");
  function showCollapsed() {
    var collapsed = root.classList.contains("sidebar-collapsed");
    if (!collapse) return;
    collapse.setAttribute("aria-pressed", String(collapsed));
    collapse.setAttribute("aria-label", collapsed ? "Expand the sidebar" : "Collapse the sidebar");
  }
  if (collapse) {
    collapse.addEventListener("click", function () {
      var collapsed = root.classList.toggle("sidebar-collapsed");
      store("ts-sidebar", collapsed ? "collapsed" : null);
      showCollapsed();
    });
  }
  showCollapsed();

  // ---- Toasts: good news leaves after 6 seconds, problems stay until closed -------------
  var KEEP = { error: true, warning: true };
  function closeToast(toast) {
    toast.classList.remove("show");
    window.setTimeout(function () { toast.remove(); }, 200);
  }
  document.querySelectorAll("#toasts .app-toast").forEach(function (toast) {
    if (!KEEP[toast.getAttribute("data-level")]) window.setTimeout(function () { closeToast(toast); }, 6000);
  });
  document.addEventListener("click", function (event) {
    var close = event.target.closest("[data-toast-close]");
    if (close) closeToast(close.closest(".app-toast"));
  });

  // ---- Loading bar while HTMX talks to the server --------------------------------------
  var busy = 0;
  function setBusy(change) {
    busy = Math.max(0, busy + change);
    root.classList.toggle("htmx-busy", busy > 0);
  }
  document.addEventListener("htmx:beforeRequest", function () { setBusy(1); });
  document.addEventListener("htmx:afterRequest", function () { setBusy(-1); });
})();
