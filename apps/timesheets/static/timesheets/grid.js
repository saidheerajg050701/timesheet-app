// The weekly grid (Change 2, D-106–D-110; Change 5, D-127; Change 7, D-129; Change 10, D-152;
// Change 10b, D-157). Convenience only:
// open a cell's dialog, add and remove time slots, add rows (or point at the row that is
// already there), change or delete a whole row (the server re-draws the grid as typed), keep
// the cell / row / day totals and the multi-slot hint live, and warn before leaving with
// unsaved changes. Every slot is posted as the usual entry-N-* fields and the server
// checks every rule again when saving; it also recomputes the day summary below the grid.
// Change 15: the employee's own open week saves itself a moment after a change (D-181), the
// arrow keys move between day cells (D-182), and pages change without a reload (D-179), so
// the grid on a new page is started through TS.onPage.
(function () {
  var dirty = false;
  var opener = null;
  var LEAVE = "This week has changes that are not saved. Leave without saving them?";
  var here = null; // the address of the page the unsaved changes are on

  function minutesOf(value) {
    var match = /^(\d{1,2}):(\d{2})/.exec(value || "");
    return match ? Number(match[1]) * 60 + Number(match[2]) : null;
  }

  function leaveMinutes(text) {
    text = (text || "").trim();
    if (!text) return 0;
    if (text.indexOf(":") >= 0) {
      var parts = text.split(":");
      return (Number(parts[0]) || 0) * 60 + (Number(parts[1]) || 0);
    }
    var hours = Number(text);
    return isFinite(hours) && hours > 0 ? Math.round(hours * 60) : 0;
  }

  function slotMinutes(slot) {
    var hours = slot.querySelector("[data-role=hours]");
    if (hours) return leaveMinutes(hours.value);
    var start = minutesOf(slot.querySelector("[data-role=start]").value);
    var end = minutesOf(slot.querySelector("[data-role=end]").value);
    return start !== null && end !== null && end > start ? end - start : 0;
  }

  function text(minutes) {
    return (minutes / 60).toFixed(2);
  }

  function slotTime(slot) {
    // "08:00–13:00" (leave: "4.00 h"), as Cell.slot_times writes it on the server.
    var hours = slot.querySelector("[data-role=hours]");
    if (hours) return text(leaveMinutes(hours.value)) + " h";
    return slot.querySelector("[data-role=start]").value + "–" + slot.querySelector("[data-role=end]").value;
  }

  function showHint(cell, filled, minutes) {
    // "8.00 · 2 slots" with the slot times as tooltip and in the accessible name (D-127).
    var button = cell.querySelector(".cell-button");
    var count = filled.length;
    var times = filled.map(slotTime).join(", ");
    cell.querySelector("[data-role=cell-hours]").textContent = count ? text(minutes) : "";
    cell.querySelector("[data-role=cell-meta]").textContent = count > 1 ? " · " + count + " slots" : "";
    if (count > 1) button.title = times;
    else button.removeAttribute("title");
    button.setAttribute("aria-label", button.dataset.label + ": " + (count ? text(minutes) : "0.00")
      + " hours, " + (count ? count + " slot" + (count === 1 ? "" : "s") : "empty")
      + (count > 1 ? " (" + times + ")" : "")
      + (button.getAttribute("aria-invalid") === "true" ? ", has errors" : ""));
  }

  // --- phone: one day at a time (Change 15, D-186) ---------------------------------------
  // Below 576 px the grid shows the label, one day and the row total; the bar above it has
  // previous / next day and the week total. Only what is shown changes: every day's fields
  // stay in the form, so saving, autosave and every rule work exactly as on a wide screen.
  // Without this script the table scrolls sideways, as before.
  var PHONE = window.matchMedia("(max-width: 575.98px)");
  var keptDay = {}; // table id → the day shown, kept when the server re-draws the grid
  var keptFor = window.location.pathname; // … and after Save draft, while it is the same page

  function showDay(grid, day) {
    var table = grid.querySelector("table.week-grid");
    var nav = grid.querySelector("[data-role=day-nav]");
    day = Math.max(0, Math.min(6, day));
    keptDay[table.id] = day;
    table.dataset.dayShown = String(day);
    var head = table.querySelectorAll("thead th.grid-day")[day];
    nav.querySelector("[data-role=day-name]").textContent =
      head.querySelector(".grid-dayname").firstChild.textContent.trim() + ", "
      + head.querySelector(".grid-date").textContent.trim()
      + (head.classList.contains("is-today") ? " · Today" : "");
    nav.querySelector("[data-grid-action=day-prev]").disabled = day === 0;
    nav.querySelector("[data-grid-action=day-next]").disabled = day === 6;
  }

  function dayView(grid) {
    var nav = grid.querySelector("[data-role=day-nav]");
    if (!nav) return;
    var table = grid.querySelector("table.week-grid");
    var on = PHONE.matches;
    grid.classList.toggle("is-day-view", on);
    nav.hidden = !on;
    nav.querySelector("[data-role=day-nav-total]").textContent =
      table.querySelector("[data-role=week-total]").textContent;
    if (!on) {
      delete table.dataset.dayShown;
      return;
    }
    var day = keptDay[table.id];
    if (day === undefined) day = table.dataset.today !== undefined ? Number(table.dataset.today) : 1; // today, else Monday
    showDay(grid, day);
  }

  function showDayOf(element) {
    // Make sure the day this cell (or its dialog) belongs to is the one shown.
    var cell = element.closest("td.grid-cell");
    var grid = element.closest("[data-week-grid]");
    if (!cell || !grid || !grid.classList.contains("is-day-view")) return;
    showDay(grid, Array.from(cell.parentElement.querySelectorAll("td.grid-cell")).indexOf(cell));
  }

  function allGrids(work) {
    document.querySelectorAll("[data-week-grid]").forEach(work);
  }
  if (PHONE.addEventListener) PHONE.addEventListener("change", function () { allGrids(dayView); });

  // --- totals -------------------------------------------------------------------------
  function refresh(grid) {
    refreshTotals(grid);
    dayView(grid); // also copies the week total into the phone's day bar
  }

  function refreshTotals(grid) {
    var dayTotals = [0, 0, 0, 0, 0, 0, 0];
    grid.querySelectorAll("tbody tr.grid-row").forEach(function (row) {
      var rowTotal = 0;
      row.querySelectorAll("td.grid-cell").forEach(function (cell, day) {
        var slots = cell.querySelectorAll("dialog [data-role=slots] .grid-slot");
        if (!cell.querySelector("[data-role=slots]")) return; // read-only grid: server totals
        if (cell.hasAttribute("data-uncounted")) return; // after the last working day (D-213)
        var minutes = 0;
        slots.forEach(function (slot) {
          var value = slotMinutes(slot);
          minutes += value;
          var shown = slot.querySelector("[data-role=slot-hours]");
          if (shown) shown.textContent = value ? text(value) + " h" : "";
        });
        // The empty slot offered when the dialog opens isn't a slot yet (it is never posted).
        showHint(cell, Array.from(slots).filter(function (slot) { return !isEmpty(slot); }), minutes);
        rowTotal += minutes;
        if (row.dataset.kind === "work") dayTotals[day] += minutes;
      });
      if (row.querySelector("[data-role=slots]")) {
        row.querySelector("[data-role=row-total]").textContent = text(rowTotal);
      }
    });
    if (!grid.querySelector("[data-role=slots]")) return;
    grid.querySelectorAll("[data-role=day-total]").forEach(function (cell, day) {
      cell.textContent = text(dayTotals[day]);
    });
    grid.querySelector("[data-role=week-total]").textContent = text(
      dayTotals.reduce(function (a, b) { return a + b; }, 0)
    );
  }

  function changed(grid) {
    dirty = true;
    here = window.location.href;
    refresh(grid);
    document.body.dispatchEvent(new Event("rows-changed")); // the server's day summary
    if (!dialogOpen()) scheduleSave(); // typing in an open day box waits until it is closed
  }

  // --- autosave (Change 15, D-181) ------------------------------------------------------
  // Only a form with data-autosave-url saves itself: the employee's own week while it can
  // be changed. The server runs Save draft's checks (never a submit) and answers in JSON.
  // Save draft and Submit stay, and are all there is when this script doesn't run.
  var saveTimer = null;
  var saving = null; // the save that is on its way, if any

  function autosaveForm() {
    return document.querySelector("form[data-autosave-url]");
  }

  function dialogOpen() {
    return !!document.querySelector("[data-week-grid] dialog[open]");
  }

  function saveNote(state, message) {
    var note = document.getElementById("autosave-note");
    if (!note) return;
    note.hidden = false;
    note.dataset.state = state;
    note.textContent = message;
  }

  function scheduleSave() {
    if (!autosaveForm()) return;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(autosave, 1500);
  }

  function autosave(evenWithDialog) {
    // Resolves to true when nothing is left unsaved.
    clearTimeout(saveTimer);
    var form = autosaveForm();
    if (!form) return Promise.resolve(true);
    // One save at a time: after the one on its way, whatever is still unsaved (it failed, or
    // more was typed meanwhile) is saved next.
    if (saving) return saving.then(function () { return dirty ? autosave() : true; });
    if (!dirty) return Promise.resolve(true);
    if (dialogOpen() && !evenWithDialog) return Promise.resolve(false);
    saveNote("saving", "Saving…");
    dirty = false; // whatever is typed from now on is a new change
    saving = fetch(form.dataset.autosaveUrl, {
      method: "POST", body: new FormData(form), credentials: "same-origin",
      headers: window.TS.quiet
        ? { "X-Requested-With": "XMLHttpRequest", "X-Not-Activity": "1" } // before the login ends (D-200)
        : { "X-Requested-With": "XMLHttpRequest" },
    }).then(function (response) {
      if (response.redirected && window.TS.loginExpired(response.url)) return { expired: true };
      return response.json();
    }).then(function (answer) {
      if (!document.contains(form)) return true; // another page meanwhile
      if (answer.expired) {
        dirty = true;
        saveNote("error", "Could not save: your login has ended. Log in again — this page then offers your hours back.");
        window.TS.toLogin(); // back to this week after logging in
        return false;
      }
      if (answer.saved) {
        saveNote("saved", "Saved at " + answer.at);
        var badge = document.getElementById("week-status");
        if (badge && answer.badges) badge.closest(".badges").outerHTML = answer.badges;
        if (answer.changed) document.body.dispatchEvent(new Event("rows-changed")); // Status tile
        return true;
      }
      dirty = true;
      var problems = answer.errors || [];
      saveNote("error", "Could not save: " + (problems[0] || "please try Save draft.")
        + (problems.length > 1 ? " (and " + (problems.length - 1) + " more — press Save draft to see them all)" : ""));
      return false;
    }).catch(function () {
      dirty = true;
      saveNote("error", "Could not save — no answer from the server. Your changes are still on this page; press Save draft to try again.");
      return false;
    }).then(function (ok) {
      saving = null;
      return ok;
    });
    return saving;
  }

  // --- hours that could not be saved when the login ended (Change 16, D-200) ------------
  // They stay in this browser tab (sessionStorage): the fields of the week's form as typed,
  // who typed them and on which page. After the same person has logged in again that page
  // offers them back; someone else logging in, Discard, or closing the tab removes them.
  var KEPT = "ts-kept-hours";

  function weekForm() {
    var grid = document.querySelector("form [data-week-grid][data-rows-url]");
    return grid ? grid.closest("form") : null;
  }

  function forgetKept() {
    try { sessionStorage.removeItem(KEPT); } catch (error) { /* storage blocked */ }
  }

  function keepHours() {
    var form = weekForm();
    if (!form || (!dirty && !saving)) return;
    var fields = Array.from(new FormData(form)).filter(function (field) {
      return typeof field[1] === "string" && field[0] !== "csrfmiddlewaretoken" && field[0] !== "action";
    });
    try {
      sessionStorage.setItem(KEPT, JSON.stringify({
        who: document.body.dataset.me, path: window.location.pathname, fields: fields,
      }));
    } catch (error) { /* storage blocked: as before, they have to be typed again */ }
  }

  function offerKept() {
    var kept = null;
    try { kept = JSON.parse(sessionStorage.getItem(KEPT) || "null"); } catch (error) { forgetKept(); }
    if (!kept || !document.body.dataset.me) return; // on the login page: wait
    if (kept.who !== document.body.dataset.me) { forgetKept(); return; }
    if (kept.path !== window.location.pathname) return;
    var form = weekForm();
    if (!form) { // submitted, locked or approved meanwhile
      forgetKept();
      window.TS.toast("The hours you typed before your login ended can't be put back: this week can't be changed any more.");
      return;
    }
    form.querySelector("[data-role=kept-hours]").hidden = false;
  }

  function restoreKept() {
    var form = weekForm();
    var grid = form.querySelector("[data-week-grid]");
    var tableId = grid.querySelector("table.week-grid").id;
    var kept = JSON.parse(sessionStorage.getItem(KEPT));
    var data = new FormData();
    kept.fields.forEach(function (field) { data.append(field[0], field[1]); });
    data.set("row-action", "restore");
    data.set("csrfmiddlewaretoken", form.querySelector("[name=csrfmiddlewaretoken]").value);
    return fetch(grid.dataset.rowsUrl, { method: "POST", body: data, credentials: "same-origin" })
      .then(function (response) {
        if (response.redirected && window.TS.loginExpired(response.url)) { window.TS.toLogin(); return; }
        if (!response.ok) throw new Error("refused");
        return response.text().then(function (html) {
          grid.outerHTML = html;
          var fresh = document.getElementById(tableId).closest("[data-week-grid]");
          window.htmx.process(fresh);
          kept.fields.forEach(function (field) { // the note beside the grid (Edit directly)
            var box = form.elements[field[0]];
            if (box && box.matches && box.matches("textarea") && !fresh.contains(box)) box.value = field[1];
          });
          forgetKept();
          changed(fresh);
          notice(fresh, fresh.querySelector("[data-role=grid-notice]").dataset.notice);
          fresh.querySelector("[data-grid-action=add-row]").focus();
        });
      })
      .catch(function () {
        window.TS.toast("The hours could not be put back. Reload the page and try again.");
      });
  }

  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-role=kept-restore]")) restoreKept();
    if (event.target.closest("[data-role=kept-discard]")) {
      forgetKept();
      event.target.closest("[data-role=kept-hours]").hidden = true;
    }
  });
  document.addEventListener("ts:loginending", function () { autosave(true); });
  document.addEventListener("ts:loginended", keepHours);
  window.TS.onPage(offerKept);

  // Leaving by a link inside the app doesn't reload the page any more (D-179), so the
  // browser's own "leave this page?" question isn't asked: save first, or ask here.
  document.addEventListener("htmx:confirm", function (event) {
    var from = event.detail.elt;
    if (!from || !from.matches || !from.matches("a, form")) return; // not the grid's own requests
    if (from.matches("form") && from.querySelector("[data-week-grid]")) {
      // Save draft / Submit: an autosave still on its way finishes first, so the button's
      // save is always the last word.
      if (!saving) return;
      event.preventDefault();
      saving.then(function () { event.detail.issueRequest(true); });
      return;
    }
    if (!dirty && !saving) return; // a save still on its way isn't "saved" yet
    event.preventDefault();
    function leave() {
      dirty = false;
      event.detail.issueRequest(true);
    }
    if (!autosaveForm()) {
      if (window.confirm(LEAVE)) leave();
      return;
    }
    autosave().then(function (ok) {
      if (window.TS.leaving) return; // the login expired: on the way to the login page
      if (ok || window.confirm(LEAVE)) leave();
    });
  });

  // Back / Forward (D-179): the browser has already moved to the other address when it tells
  // us, and inside the app nothing is unloaded, so its own question isn't asked. With unsaved
  // changes we stop HTMX from loading that page and put this page's address back; a week
  // that saves itself is saved first. Leaving after all goes back to where the browser was
  // heading. Registered before HTMX's own listener, so it runs first.
  window.addEventListener("popstate", function (event) {
    if ((!dirty && !saving) || window.TS.leaving) return;
    if (!autosaveForm()) {
      if (window.confirm(LEAVE)) {
        dirty = false; // HTMX carries on to that page
        return;
      }
      event.stopImmediatePropagation();
      window.history.pushState({ htmx: true }, "", here);
      return;
    }
    event.stopImmediatePropagation();
    window.history.pushState({ htmx: true }, "", here);
    autosave().then(function (ok) {
      if (window.TS.leaving) return;
      if (ok || window.confirm(LEAVE)) {
        dirty = false;
        window.history.back();
      }
    });
  }, true);

  // --- slots --------------------------------------------------------------------------
  function nextIndex() {
    var used = Array.from(document.querySelectorAll(".grid-slot[data-index]"), function (s) {
      return Number(s.dataset.index);
    });
    var table = document.querySelector(".week-grid[data-next-index]");
    var floor = table ? Number(table.dataset.nextIndex) : 0;
    return Math.max.apply(null, [floor].concat(used.map(function (i) { return i + 1; })));
  }

  function addSlot(dialog) {
    var template = dialog.querySelector("template[data-role=slot-template]");
    var holder = dialog.querySelector("[data-role=slots]");
    var index = String(nextIndex());
    holder.insertAdjacentHTML("beforeend", template.innerHTML.split("__INDEX__").join(index));
    var slot = holder.lastElementChild;
    slot.querySelector("input:not([type=hidden])").focus();
    return slot;
  }

  function isEmpty(slot) {
    return Array.from(slot.querySelectorAll("input:not([type=hidden])")).every(function (input) {
      return !input.value.trim();
    });
  }

  // --- dialogs ------------------------------------------------------------------------
  function open(dialog, from) {
    opener = from || null;
    showDayOf(dialog); // a dialog inside a hidden day couldn't be shown (the phone's day view)
    if (!dialog.open) dialog.showModal();
    var slots = dialog.querySelector("[data-role=slots]");
    var row = dialog.closest("tr.grid-row");
    // An empty cell starts with one slot; a work or Break cell that already has slots lists
    // them and offers one more, empty and focused, ready to fill (D-127). Leave keeps one.
    if (slots && (!slots.children.length || row.dataset.kind !== "leave")) {
      addSlot(dialog); // focuses the new slot's first field
      return;
    }
    var first = dialog.querySelector("input:not([type=hidden]), select")
      || dialog.querySelector("[data-grid-action=close]");
    if (first) first.focus();
  }

  document.addEventListener("close", function (event) {
    var dialog = event.target;
    if (!dialog.matches || !dialog.matches("dialog.cell-dialog")) return;
    dialog.querySelectorAll(".grid-slot").forEach(function (slot) {
      if (isEmpty(slot)) slot.remove(); // nothing typed: not posted at all (D-107)
    });
    var grid = dialog.closest("[data-week-grid]");
    if (grid) refresh(grid);
    if (opener && document.contains(opener)) opener.focus();
    opener = null;
    if (dirty) scheduleSave(); // the day box is closed: what was typed in it can be saved
  }, true);

  // --- add a row ----------------------------------------------------------------------
  function notice(grid, message) {
    var area = grid.querySelector("[data-role=grid-notice]");
    area.textContent = "";
    if (!message) return;
    var p = document.createElement("p");
    p.className = "grid-notice";
    p.textContent = message;
    area.appendChild(p);
  }

  function pointAt(grid, row) {
    // "+ Add row" for a row that is already there: no error, show that row instead (D-127).
    var label = row.dataset.rowLabel;
    notice(grid, row.dataset.kind === "leave"
      ? label + " already has a row. Click a day to enter or change its hours."
      : label + " already has a row. Click a day to add another time slot (for example 2:00 PM – 5:00 PM).");
    row.classList.remove("is-highlighted");
    void row.offsetWidth; // restart the highlight when it is pointed at twice in a row
    row.classList.add("is-highlighted");
    clearTimeout(row.highlightTimer);
    row.highlightTimer = setTimeout(function () { row.classList.remove("is-highlighted"); }, 3000);
    var first = row.querySelector(".cell-button");
    first.focus({ preventScroll: true });
    var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    row.scrollIntoView({ block: "center", inline: "nearest", behavior: still ? "auto" : "smooth" });
  }

  // --- project and task choices (Change 10, D-152) ------------------------------------
  function chosen(dialog) {
    // The category, project and task picked in a dialog, and the grid row key they make.
    var category = dialog.querySelector("[data-role=new-category]").value;
    var isProject = category === "PROJECT";
    var project = isProject ? dialog.querySelector("[data-role=new-project]").value : "";
    var task = isProject ? dialog.querySelector("[data-role=new-task]").value : "";
    var key = category + ":" + project + (task ? ":" + task : "");
    var problem = !category ? "Choose a category."
      : isProject && !project ? "Choose a project."
      : isProject && !task ? "Choose a task." : "";
    return { category: category, project: project, task: task, key: key, problem: problem };
  }

  function fillTasks(dialog) {
    // The Task box follows the project (D-152, D-224): shown once a project is chosen, it lists
    // that project's allowed, active tasks (search_box.js asks for them; the server checks them
    // again). It keeps its task while no project is chosen (typing another one) and when the
    // chosen project allows it; otherwise it is empty again ("Choose a task.").
    var field = dialog.querySelector("[data-role=new-task-field]");
    var category = dialog.querySelector("[data-role=new-category]").value;
    var project = dialog.querySelector("[data-role=new-project]").value;
    field.hidden = category !== "PROJECT" || !project;
    if (!project) return;
    var source = document.getElementById("task-choices");
    var choices = source ? JSON.parse(source.textContent) : {};
    var task = field.querySelector("[data-role=new-task]").value;
    var kept = (choices[project] || []).filter(function (choice) { return choice[0] === task; })[0];
    if (task && !kept) window.SearchBox.set(field, "", "");
    field.dataset.project = project;
  }

  function addRow(dialog) {
    var pick = chosen(dialog);
    var category = pick.category, project = pick.project, task = pick.task;
    var error = dialog.querySelector("[data-role=add-row-error]");
    var grid = dialog.closest("[data-week-grid]");
    error.textContent = pick.problem;
    error.hidden = !pick.problem;
    if (pick.problem) return;
    var existing = grid.querySelector('tr[data-row-key="' + pick.key + '"]');
    if (existing) {
      opener = null; // focus goes to the existing row, not back to "+ Add row"
      dialog.close();
      pointAt(grid, existing);
      return;
    }
    notice(grid, "");
    var body = grid.querySelector("[data-role=grid-rows]");
    htmx.ajax("GET", dialog.dataset.rowUrl, {
      target: body, swap: "beforeend", values: { category: category, project: project, task: task },
    }).then(function () {
      var empty = body.querySelector("tr.grid-empty");
      if (empty) empty.remove();
      dialog.close();
      var row = body.querySelector('tr[data-row-key="' + pick.key + '"]');
      if (row) row.querySelector(".cell-button").focus();
      changed(grid);
    });
  }

  // --- row actions: change project / category, delete (D-129, D-130) --------------------
  function filledSlots(row) {
    return Array.from(row.querySelectorAll("[data-role=slots] .grid-slot")).filter(function (slot) {
      return !isEmpty(slot);
    });
  }

  function slotsText(row, count) {
    if (row.dataset.kind === "leave") return count + (count === 1 ? " leave entry" : " leave entries");
    return count + (count === 1 ? " time slot" : " time slots");
  }

  function changeNotes(dialog) {
    // Say before saving what the change does: merge into an existing row, or Break pay.
    var row = dialog.closest("tr.grid-row");
    var pick = chosen(dialog);
    var category = pick.category, key = pick.key;
    var target = !pick.problem && key !== row.dataset.rowKey
      && row.closest("[data-week-grid]").querySelector('tr[data-row-key="' + key + '"]');
    var merge = dialog.querySelector("[data-role=merge-note]");
    merge.textContent = target ? target.dataset.rowLabel + " already has a row this week: the "
      + slotsText(row, filledSlots(row).length) + " of this row will be added to it." : "";
    merge.hidden = !target;
    var fromBreak = row.dataset.kind === "break";
    var note = dialog.querySelector("[data-role=break-note]");
    note.textContent = category === "BREAK" && !fromBreak
      ? "Break is unpaid: these hours will no longer count as worked time."
      : fromBreak && category !== "BREAK" ? "These hours will count as worked time." : "";
    note.hidden = !note.textContent;
  }

  function gridAction(grid, values, focus) {
    // Post the week as typed; the server returns the whole grid changed (a row changed or
    // deleted, a day copied to the other weekdays, last week's rows added). Nothing is saved
    // by this. `focus`: a selector inside the new grid for where the keyboard goes.
    var tableId = grid.querySelector("table.week-grid").id;
    return htmx.ajax("POST", grid.dataset.rowsUrl, {
      source: grid, target: grid, swap: "outerHTML", values: values,
    }).then(function () {
      if (document.contains(grid)) return; // refused: the message is shown
      opener = null;
      var fresh = document.getElementById(tableId).closest("[data-week-grid]");
      changed(fresh);
      var area = fresh.querySelector("[data-role=grid-notice]");
      notice(fresh, area.dataset.notice);
      var target = focus && fresh.querySelector(focus);
      if (target) showDayOf(target); // the phone's one-day view shows the day it is in
      (target || fresh.querySelector("[data-grid-action=add-row]")).focus();
    }).catch(function () {}); // a network error leaves the grid as it was
  }

  function rowAction(row, values, focusKey) {
    values["row-key"] = row.dataset.rowKey;
    return gridAction(row.closest("[data-week-grid]"), values,
      focusKey && 'tr[data-row-key="' + focusKey + '"] .row-actions-toggle');
  }

  document.body.addEventListener("htmx:responseError", function (event) {
    var from = event.detail.elt;
    if (!from || !from.matches || !from.matches("[data-week-grid]")) return; // a grid action
    var status = event.detail.xhr.status;
    var message = status === 400 ? event.detail.xhr.responseText
      : "This week can't be changed any more. Reload the page to see it.";
    var error = document.querySelector("dialog[open] [data-role=row-error]");
    if (!error) {
      notice(from, message); // no dialog is open (Copy last week's rows)
      return;
    }
    error.textContent = message;
    error.hidden = false;
  });

  // --- project and task search boxes (D-157, D-224): projects/search_box.js --------------
  // They announce "project-chosen" / "task-chosen" (also with an empty value when typing
  // clears a choice).
  document.addEventListener("project-chosen", function (event) {
    var dialog = event.target.closest("dialog");
    if (!dialog || !dialog.closest("[data-week-grid]")) return;
    fillTasks(dialog);
    if (dialog.matches("[data-role=change-row-dialog]")) changeNotes(dialog);
  });

  document.addEventListener("task-chosen", function (event) {
    var dialog = event.target.closest("[data-role=change-row-dialog]");
    if (dialog) changeNotes(dialog);
  });

  function resetProject(dialog) {
    // ⋮ Change row opens on the row's own project and task again, whatever was typed last time.
    window.SearchBox.reset(dialog.querySelector("[data-role=new-project-field]"));
    var tasks = dialog.querySelector("[data-role=new-task-field]");
    window.SearchBox.reset(tasks);
    tasks.dataset.project = dialog.querySelector("[data-role=new-project]").value;
  }

  // --- events -------------------------------------------------------------------------
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-grid-action]");
    if (!button) return;
    var values;
    var action = button.dataset.gridAction;
    var dialog = button.closest("dialog");
    if (action === "open") {
      event.preventDefault();
      open(document.getElementById(button.getAttribute("aria-controls")), button);
    } else if (action === "close") {
      dialog.close();
    } else if (action === "add-slot") {
      addSlot(dialog);
      changed(dialog.closest("[data-week-grid]"));
    } else if (action === "remove-slot") {
      var grid = dialog.closest("[data-week-grid]");
      button.closest(".grid-slot").remove();
      var next = dialog.querySelector("[data-grid-action=add-slot]");
      if (next) next.focus();
      changed(grid);
    } else if (action === "add-row") {
      var adder = button.closest("[data-week-grid]").querySelector("#add-row-dialog");
      adder.querySelector("[data-role=add-row-error]").hidden = true;
      fillTasks(adder);
      open(adder, button);
    } else if (action === "insert-row") {
      addRow(dialog);
    } else if (action === "change-row" || action === "delete-row") {
      var row = button.closest("tr.grid-row");
      var toggle = row.querySelector(".row-actions-toggle");
      var count = filledSlots(row).length;
      if (action === "delete-row" && !count) {
        rowAction(row, { "row-action": "delete" }); // nothing typed in it: no question to ask
        return;
      }
      var panel = row.querySelector("[data-role=" + action + "-dialog]");
      panel.querySelector("[data-role=row-error]").hidden = true;
      if (action === "change-row") {
        resetProject(panel);
        fillTasks(panel);
        changeNotes(panel);
      } else {
        var minutes = filledSlots(row).reduce(function (sum, slot) { return sum + slotMinutes(slot); }, 0);
        panel.querySelector("[data-role=delete-text]").textContent = "Delete "
          + panel.dataset.rowName + "? This removes "
          + slotsText(row, count) + " (" + text(minutes) + " h) from this week.";
      }
      open(panel, toggle);
    } else if (action === "confirm-change") {
      var changing = dialog.closest("tr.grid-row");
      var pick = chosen(dialog);
      var problem = dialog.querySelector("[data-role=row-error]");
      problem.textContent = pick.problem;
      problem.hidden = !problem.textContent;
      if (!problem.hidden) return;
      if (pick.key === changing.dataset.rowKey) {
        dialog.close(); // nothing to change
        return;
      }
      rowAction(changing, {
        "row-action": "change", "new-category": pick.category, "new-project": pick.project,
        "new-task": pick.task,
      }, pick.key);
    } else if (action === "confirm-delete") {
      rowAction(dialog.closest("tr.grid-row"), { "row-action": "delete" });
    } else if (action === "day-prev" || action === "day-next") {
      var wrap = button.closest("[data-week-grid]");
      var shown = Number(wrap.querySelector("table.week-grid").dataset.dayShown);
      showDay(wrap, shown + (action === "day-next" ? 1 : -1));
    } else if (action === "copy-last-week") {
      // Last week's rows, without hours, on a week that has no rows yet (D-183).
      gridAction(button.closest("[data-week-grid]"), { "row-action": "copy" }, ".cell-button");
    } else if (action === "fill-across") {
      // This day's time to the other weekdays, Mon–Fri; the server skips days that already
      // have time or where it would break a rule, and says which (D-184).
      dialog.querySelector("[data-role=row-error]").hidden = true;
      dialog.querySelectorAll(".grid-slot").forEach(function (slot) {
        if (isEmpty(slot)) slot.remove(); // the empty slot offered on opening is nothing typed
      });
      var filling = dialog.closest("tr.grid-row");
      values = { "row-action": "fill", "fill-day": dialog.dataset.day, "row-key": filling.dataset.rowKey };
      gridAction(filling.closest("[data-week-grid]"), values, '[aria-controls="' + dialog.id + '"]');
    }
  });

  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-role=new-category]")) {
      var field = event.target.closest("dialog").querySelector("[data-role=new-project-field]");
      field.hidden = event.target.value !== "PROJECT";
    }
    if (event.target.matches("[data-role=new-category]")) {
      fillTasks(event.target.closest("dialog"));
    }
    var changing = event.target.closest("[data-role=change-row-dialog]");
    if (changing) changeNotes(changing);
  });

  document.addEventListener("input", function (event) {
    var grid = event.target.closest("[data-week-grid]");
    if (grid && event.target.closest(".grid-slot")) changed(grid);
  });

  document.addEventListener("keydown", function (event) {
    // Enter in a slot field moves on instead of submitting the whole week by accident.
    if (event.key === "Enter" && event.target.closest(".grid-slot")) {
      event.preventDefault();
      event.target.closest("dialog").querySelector("[data-grid-action=close]").focus();
    }
  });

  // --- arrow keys between day cells (Change 15, D-182) -----------------------------------
  // Left / Right: the day before / after; Up / Down: the same day in the row above / below;
  // Home / End: the first / last day of the row. Enter opens the day (it is a button).
  var MOVES = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] };
  document.addEventListener("keydown", function (event) {
    var button = event.target.closest && event.target.closest(".week-grid td.grid-cell .cell-button");
    if (!button || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    var move = MOVES[event.key];
    if (!move && event.key !== "Home" && event.key !== "End") return;
    var row = button.closest("tr.grid-row");
    var rows = Array.from(row.parentElement.querySelectorAll("tr.grid-row"));
    var at = rows.indexOf(row);
    var day = Array.from(row.querySelectorAll("td.grid-cell")).indexOf(button.closest("td"));
    var step = move || [0, event.key === "Home" ? 1 : -1];
    if (!move) day = event.key === "Home" ? -1 : 7; // walk in from the edge
    var target = null;
    while (!target) { // skip cells that have nothing to open (a read-only week)
      at += step[0];
      day += step[1];
      if (at < 0 || at >= rows.length || day < 0 || day > 6) break;
      var cell = rows[at].querySelectorAll("td.grid-cell")[day];
      target = cell && cell.querySelector(".cell-button");
    }
    if (!target) return;
    event.preventDefault();
    showDayOf(target); // on a phone, Left / Right also change the day shown
    target.focus();
  });

  // Capture: before HTMX reads the form for a boosted save (D-179).
  document.addEventListener("submit", function (event) {
    if (!event.target.querySelector("[data-week-grid]")) return;
    event.target.querySelectorAll(".grid-slot").forEach(function (slot) {
      if (isEmpty(slot)) slot.remove();
    });
    clearTimeout(saveTimer);
    dirty = false; // leaving by saving is fine
  }, true);

  window.addEventListener("beforeunload", function (event) {
    if ((!dirty && !saving) || window.TS.leaving) return;
    event.preventDefault();
    event.returnValue = ""; // the browser shows its own "leave this page?" question
  });

  // Every page that shows a grid, at the first load and after each page change (D-179).
  window.TS.onPage(function () {
    dirty = false;
    clearTimeout(saveTimer);
    if (keptFor !== window.location.pathname) keptDay = {}; // another page: start at today
    keptFor = window.location.pathname;
    allGrids(refresh);
  });
})();
