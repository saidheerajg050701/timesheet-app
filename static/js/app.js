// Site-wide behaviour of the layout (Change 14, D-176; Change 15, D-179): the theme menu, the
// collapsible sidebar, toasts, the loading bar, and moving between pages without a reload.
// Plain JavaScript, no build step. Everything still works without it: pages are rendered on
// the server and every link and form is an ordinary one.
(function () {
  var root = document.documentElement;
  var TS = (window.TS = window.TS || {});

  function store(key, value) {
    try {
      if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value);
    } catch (e) { /* storage blocked: the choice lasts for this page only */ }
  }

  // ---- Page scripts (D-179) -----------------------------------------------------------
  // Pages change without a reload, so a script that prepares a page (draws a chart, binds a
  // filter form) registers that work here: it runs now and again after every page change.
  var starters = [];
  function startPage() {
    starters.forEach(function (start) {
      try { start(); } catch (error) { window.console && console.error(error); }
    });
  }
  TS.onPage = function (start) {
    starters.push(start);
    try { start(); } catch (error) { window.console && console.error(error); }
  };
  function leavePage() {
    root.removeAttribute("data-ts-ready"); // Back / Forward too
    document.dispatchEvent(new CustomEvent("ts:pageleave")); // e.g. charts are destroyed
  }
  // "This page's scripts have run" (D-191): a mark on <html> that nothing shows and no style
  // uses. It is set when a page has been started (first load, every swap, Back / Forward) and
  // taken away while the next page is on its way in. The browser tests wait for it before they
  // click, so a test never acts on a page whose scripts have not arrived yet.
  function pageReady() { root.setAttribute("data-ts-ready", ""); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", pageReady);
  else pageReady();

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
  // Also after a page change: the new page's theme buttons show the current choice.
  TS.onPage(function () { applyTheme(root.getAttribute("data-theme-choice") || "system"); });

  // ---- Sidebar: collapse to icons on desktop, remembered per browser -------------------
  function showCollapsed() {
    var collapse = document.getElementById("sidebar-collapse");
    var collapsed = root.classList.contains("sidebar-collapsed");
    if (!collapse) return;
    collapse.setAttribute("aria-pressed", String(collapsed));
    collapse.setAttribute("aria-label", collapsed ? "Expand the sidebar" : "Collapse the sidebar");
  }
  document.addEventListener("click", function (event) {
    if (!event.target.closest("#sidebar-collapse")) return;
    var collapsed = root.classList.toggle("sidebar-collapsed");
    store("ts-sidebar", collapsed ? "collapsed" : null);
    showCollapsed();
  });
  TS.onPage(showCollapsed);

  // ---- Toasts: good news leaves after 6 seconds, problems stay until closed -------------
  var KEEP = { error: true, warning: true };
  function closeToast(toast) {
    toast.classList.add("is-leaving"); // fades out (theme.css), then goes
    window.setTimeout(function () { toast.remove(); }, 200);
  }
  function arm(toast) {
    if (!KEEP[toast.getAttribute("data-level")]) window.setTimeout(function () { closeToast(toast); }, 6000);
  }
  document.querySelectorAll("#toasts .app-toast").forEach(arm);
  document.addEventListener("click", function (event) {
    var close = event.target.closest("[data-toast-close]");
    if (close) closeToast(close.closest(".app-toast"));
  });
  // A problem this script meets itself (no answer from the server, …): stays until closed.
  TS.toast = function (text) {
    var area = document.getElementById("toasts");
    var template = document.getElementById("toast-template");
    if (!area || !template) return;
    var toast = template.content.firstElementChild.cloneNode(true);
    toast.querySelector(".toast-text").textContent = text;
    area.appendChild(toast);
  };

  // ---- When the login has expired (D-179) ----------------------------------------------
  // A request this page makes in the background (the grid saving itself, its day summary, a
  // row action, the project search) is then answered with the login page. That is never
  // put on the page: the person is told and taken to the login page, which returns them to
  // the page they were on. TS.leaving: we are on our way out, don't ask "leave this page?".
  var loginPath = document.body.getAttribute("data-login-url");
  TS.leaving = false;
  TS.loginExpired = function (url) {
    try {
      return !!loginPath && !!url && new URL(url, window.location.href).pathname === loginPath;
    } catch (error) { return false; }
  };
  TS.toLogin = function () {
    if (TS.leaving) return;
    document.dispatchEvent(new CustomEvent("ts:loginended")); // the grid keeps what isn't saved
    TS.leaving = true;
    TS.toast("Your login has expired. Taking you to the login page…");
    // Written as the server writes it when it sends someone to log in: /login/?next=/the/page/
    var back = encodeURIComponent(window.location.pathname + window.location.search).replace(/%2F/g, "/");
    window.setTimeout(function () { window.location.assign(loginPath + "?next=" + back); }, 1200);
  };

  // ---- Loading bar while HTMX talks to the server --------------------------------------
  var busy = 0;
  function setBusy(change) {
    busy = Math.max(0, busy + change);
    root.classList.toggle("htmx-busy", busy > 0);
  }
  document.addEventListener("htmx:beforeRequest", function () { setBusy(1); });
  document.addEventListener("htmx:afterRequest", function () { setBusy(-1); });

  // ---- Pages without a reload (D-179) --------------------------------------------------
  // <body hx-boost> makes HTMX fetch a clicked link or a sent form itself. The server answers
  // with the same whole page as always; from it only <main> is put on the page, plus the
  // parts of the layout that depend on the page: the sidebar's links (active item, badge),
  // the breadcrumbs and the messages. HTMX sets the title and the address. An answer that
  // is not an app page (the login page after the session ended, the Admin, a server error)
  // is opened the ordinary way.
  var arriving = null; // the fetched page while its <main> is being swapped in

  function closePhoneMenu() {
    var sidebar = document.getElementById("sidebar");
    var open = sidebar && sidebar.classList.contains("show") && window.bootstrap
      && window.bootstrap.Offcanvas.getInstance(sidebar);
    if (open) open.hide();
  }

  document.addEventListener("htmx:beforeRequest", function (event) {
    if (!event.detail.boosted) return;
    closePhoneMenu();
    root.removeAttribute("data-ts-ready"); // on its way to another page (D-191)
  });

  document.addEventListener("htmx:beforeSwap", function (event) {
    var detail = event.detail;
    var xhr = detail.xhr;
    if (!detail.boosted) {
      // A part of the page (day summary, row action, a new row): never the login page.
      if (TS.loginExpired(xhr.responseURL)) {
        detail.shouldSwap = false;
        TS.toLogin();
      }
      return;
    }
    var page = new DOMParser().parseFromString(xhr.responseText || "", "text/html");
    if (xhr.status >= 500 || !page.getElementById("main") || !page.getElementById("main-menu")) {
      detail.shouldSwap = false;
      if (TS.loginExpired(xhr.responseURL)) { // the login page, with ?next=
        document.dispatchEvent(new CustomEvent("ts:loginended"));
        TS.leaving = true;
      }
      if (xhr.status < 400 && xhr.responseURL) window.location.assign(xhr.responseURL);
      else if (detail.requestConfig.verb === "get") window.location.assign(detail.pathInfo.finalRequestPath);
      else {
        TS.toast("Something went wrong on the server. Reload the page to see what was saved.");
        pageReady(); // this page stays
      }
      return;
    }
    detail.shouldSwap = true; // also "not allowed" and "not found": they are app pages
    detail.isError = false;
    detail.target = document.getElementById("main");
    detail.selectOverride = "#main";
    detail.swapOverride = "outerHTML show:window:top";
    arriving = page;
    leavePage();
  });

  function copyLinks(fresh) {
    // The sidebar's links keep their place (and the keyboard focus); only what depends on
    // the page is copied: the active item and the open-requests badge.
    var now = document.querySelectorAll("#main-menu a.sidebar-link");
    var next = fresh.querySelectorAll("#main-menu a.sidebar-link");
    var menu = document.getElementById("main-menu");
    if (now.length !== next.length) {
      menu.innerHTML = fresh.getElementById("main-menu").innerHTML; // the menu itself changed
      window.htmx.process(menu);
      return;
    }
    now.forEach(function (link, index) {
      var other = next[index];
      link.className = other.className;
      if (other.hasAttribute("aria-current")) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
      if (link.innerHTML !== other.innerHTML) link.innerHTML = other.innerHTML;
    });
  }

  function arrive(fresh) {
    copyLinks(fresh);
    var crumbs = document.getElementById("crumbs");
    var freshCrumbs = fresh.getElementById("crumbs");
    if (crumbs && freshCrumbs) {
      crumbs.innerHTML = freshCrumbs.innerHTML;
      window.htmx.process(crumbs);
    }
    document.querySelectorAll(".app-user .dropdown-menu a[href]").forEach(function (link) {
      var other = fresh.querySelector('.app-user .dropdown-menu a[href="' + link.getAttribute("href") + '"]');
      if (other && other.hasAttribute("aria-current")) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    var area = document.getElementById("toasts");
    area.textContent = ""; // messages belong to the page they came with, as after a reload
    fresh.querySelectorAll("#toasts .app-toast").forEach(function (toast) {
      var copy = document.importNode(toast, true);
      area.appendChild(copy);
      arm(copy);
    });
  }

  function announce() {
    var main = document.getElementById("main");
    if (main) {
      main.classList.add("page-enter"); // a gentle fade (theme.css); off with reduced motion
      main.addEventListener("animationend", function () { main.classList.remove("page-enter"); }, { once: true });
      // Where the keyboard was is gone with the old page: start at the new content.
      if (!document.activeElement || document.activeElement === document.body) main.focus({ preventScroll: true });
    }
    var status = document.getElementById("route-status");
    if (status) status.textContent = document.title;
  }

  // Straight after the swap, in the same step: the layout never shows the old page's parts.
  document.addEventListener("htmx:afterSwap", function (event) {
    if (!event.detail.boosted || !arriving) return;
    var fresh = arriving;
    arriving = null;
    arrive(fresh);
    startPage();
    announce();
    pageReady();
  });

  document.addEventListener("htmx:sendError", function (event) {
    if (!event.detail.boosted) return;
    TS.toast("No answer from the server. Check your connection and try again.");
    pageReady(); // this page stays
  });
  ["htmx:sendAbort", "htmx:timeout"].forEach(function (name) {
    document.addEventListener(name, function (event) { if (event.detail.boosted) pageReady(); });
  });

  // Back / Forward: HTMX asks the server for that page again and replaces the app shell.
  // Nothing is kept in the browser (historyCacheSize 0, base.html), so the page is current.
  document.addEventListener("htmx:historyCacheMiss", leavePage);
  document.addEventListener("htmx:historyCacheMissLoad", function (event) {
    var answer = String(event.detail.response || "");
    var expired = TS.loginExpired(event.detail.xhr && event.detail.xhr.responseURL);
    if (!expired && answer.indexOf('id="main-menu"') !== -1) return; // an app page
    // Not an app page (the login has expired, …): load the address the ordinary way, so the
    // server sends the person where they belong — the login page returns them here.
    event.detail.response = "";
    TS.leaving = true;
    window.location.reload();
  });
  document.addEventListener("htmx:historyCacheMissLoadError", function () { window.location.reload(); });
  document.addEventListener("htmx:historyRestore", function () {
    if (!document.getElementById("main")) return;
    startPage();
    announce();
    pageReady();
  });
})();
