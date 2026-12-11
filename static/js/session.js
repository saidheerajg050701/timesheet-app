// Before a login ends by itself (Change 16, D-200). The server ends it, after a time without
// activity or at the longest login; this script warns two minutes before, saves the week that
// is open, and tells the server about typing that needs no request of its own. Used on every
// page of the app and in the Django Admin.
(function () {
  var TS = (window.TS = window.TS || {});
  var dialog = document.getElementById("session-dialog");
  if (!dialog || !window.fetch) return;
  var part = function (role) { return dialog.querySelector("[data-role=" + role + "]"); };
  var idleAt, limitAt;
  var WARN = Number(dialog.dataset.warn) * 1000;
  // Tell the server about typing in good time before the warning (a page load is activity, so
  // data-idle is the whole idle time).
  var PING = Math.min(240000, Math.max((Number(dialog.dataset.idle) * 1000 - WARN) / 3, 5000));
  var typedAt = 0; // when the person last typed, clicked or touched; 0 = the server knows
  var heard = Date.now(); // when the server last heard from this page
  var limitRead = false; // the "at most 12 hours" warning was closed with OK
  var asking = null;

  function know(left) {
    idleAt = Date.now() + left.idle * 1000;
    limitAt = Date.now() + left.limit * 1000;
  }
  know({ idle: Number(dialog.dataset.idle), limit: Number(dialog.dataset.limit) });

  ["keydown", "pointerdown", "touchstart", "wheel"].forEach(function (name) {
    document.addEventListener(name, function () { if (!dialog.open) typedAt = Date.now(); }, { passive: true, capture: true });
  });

  // Typing from before the computer slept isn't activity now.
  function active() { return typedAt > 0 && Date.now() - typedAt < PING + 60000; }

  // GET asks how long is left and is not activity; POST says the person is here.
  function ask(method) {
    if (asking) return asking;
    var headers = { "X-Requested-With": "XMLHttpRequest" };
    if (method === "POST") {
      headers["X-CSRFToken"] = dialog.querySelector("[name=csrfmiddlewaretoken]").value;
      heard = Date.now();
      typedAt = 0;
    }
    asking = fetch(dialog.dataset.sessionUrl, { method: method, headers: headers, credentials: "same-origin" })
      .then(function (response) {
        var path = new URL(response.url, window.location.href).pathname;
        if (response.redirected && path === dialog.dataset.loginUrl) { end(); return null; }
        return response.ok ? response.json() : null;
      })
      .then(function (left) { if (left) know(left); return left; })
      .catch(function () { return null; }) // no answer: asked again in a moment
      .then(function (left) { asking = null; return left; });
    return asking;
  }

  function end() {
    if (TS.leaving) return;
    document.dispatchEvent(new CustomEvent("ts:loginended")); // the grid keeps what isn't saved
    TS.leaving = true;
    var back = encodeURIComponent(window.location.pathname + window.location.search).replace(/%2F/g, "/");
    window.location.assign(dialog.dataset.loginUrl + "?next=" + back);
  }

  function show() {
    var limit = limitAt - Date.now() <= WARN;
    part("session-idle").hidden = limit;
    part("session-limit").hidden = !limit;
    part("session-stay").hidden = limit;
    part("session-ok").hidden = !limit;
    if (dialog.open) return;
    dialog.showModal();
    part(limit ? "session-ok" : "session-stay").focus();
    TS.quiet = true; // what the page sends by itself from now on is not activity
    document.dispatchEvent(new CustomEvent("ts:loginending")); // the grid saves itself
  }

  function hide() {
    TS.quiet = false;
    if (dialog.open) dialog.close();
  }

  function stay() {
    // The warning goes once the server has heard it: until then the login isn't saved yet.
    (asking || Promise.resolve()).then(function () { return ask("POST"); }).then(function (left) {
      if (left) hide(); else decide();
    });
  }

  function countdown() {
    var seconds = Math.max(0, Math.round((Math.min(idleAt, limitAt) - Date.now()) / 1000));
    part("session-countdown").textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
    return seconds;
  }

  function decide() {
    if (TS.leaving) return;
    var now = Date.now();
    if (limitAt - now <= WARN && !limitRead) show();
    else if (idleAt - now <= WARN) show();
    else if (dialog.open && limitAt - now > WARN) hide(); // the person is active in another tab
    if (dialog.open) countdown();
  }

  function check() {
    // Somebody working in another tab keeps this one alive too: the server knows best.
    return ask(active() && !dialog.open ? "POST" : "GET").then(decide);
  }

  part("session-stay").addEventListener("click", stay);
  part("session-ok").addEventListener("click", function () { limitRead = true; hide(); });
  dialog.addEventListener("cancel", function (event) { // Esc
    event.preventDefault();
    part("session-ok").hidden ? stay() : part("session-ok").click();
  });

  var ticks = 0;
  window.setInterval(function () {
    if (TS.leaving) return;
    ticks += 1;
    var now = Date.now();
    if (dialog.open) {
      if (countdown() === 0 || ticks % 10 === 0) check();
    } else if (active() && now - heard > PING) {
      ask("POST").then(decide);
    } else if (Math.min(idleAt - WARN, limitRead ? limitAt : limitAt - WARN) <= now) {
      check();
    }
  }, 1000);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && Math.min(idleAt, limitAt) - Date.now() <= WARN) check();
  });

  // Requests HTMX makes while the warning is open are the page's own, not the person's.
  document.addEventListener("htmx:configRequest", function (event) {
    if (TS.quiet) event.detail.headers["X-Not-Activity"] = "1";
  });

  TS.session = { check: check };
})();
