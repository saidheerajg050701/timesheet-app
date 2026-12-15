// The search boxes for a project (Change 10b, D-157; shared with Reports → Project hours, D-161)
// and for a task (Change 21, D-224): one script for both. A box is a [data-search-box] field
// ("project" or "task") holding a combobox; the server lists and sorts the choices (a project
// box asks the closest data-projects-url, a task box its data-search-url for its data-project);
// this only shows the list, moves through it (↑/↓, Enter, Esc, click) and keeps the chosen id in
// the hidden new-project / new-task field, then announces "project-chosen" / "task-chosen" so
// the page can react (the grid shows the Task box, the report adds a project). The server checks
// every choice again when it is used.
//
// In a week grid the list ends with "Not in the list?" (Change 20, D-218; Change 21, D-224):
// "Add … with code X" and "Other – … not in the list" open a small form below the box (the
// closest data-add-url / data-task-add-url), and what was added — or what the server suggests
// instead — is chosen like any other choice. A task box may also offer "Use <task> on this
// project": the server allows that existing task on the project, then it is chosen.
(function () {
  var NOUNS = { project: ["project", "projects"], task: ["task", "tasks"] };

  function combo(input) {
    var field = input.closest("[data-search-box]");
    var kind = field.dataset.searchBox;
    return {
      kind: kind,
      field: field,
      input: input,
      list: document.getElementById(input.getAttribute("aria-controls")),
      value: field.querySelector("[data-role=new-" + kind + "]"),
      status: field.querySelector("[data-role=" + kind + "-count]"),
    };
  }

  function boxOf(element) {
    var field = element.closest("[data-search-box]");
    return field ? combo(field.querySelector("[role=combobox]")) : null;
  }

  function comboOptions(box) {
    return Array.prototype.slice.call(box.list.querySelectorAll("[role=option]"));
  }

  function setActive(box, option) {
    comboOptions(box).forEach(function (o) {
      o.classList.toggle("is-active", o === option);
      o.setAttribute("aria-selected", o === option ? "true" : "false");
    });
    if (option) {
      box.input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    } else {
      box.input.removeAttribute("aria-activedescendant");
    }
  }

  function showList(box, show) {
    box.list.hidden = !show;
    box.input.setAttribute("aria-expanded", show ? "true" : "false");
    if (!show) setActive(box, null);
  }

  function searchUrl(box) {
    if (box.kind === "task") {
      return box.field.dataset.searchUrl + "?project="
        + encodeURIComponent(box.field.dataset.project || "") + "&q=";
    }
    return box.input.closest("[data-projects-url]").dataset.projectsUrl + "?q=";
  }

  function addUrl(box) {
    if (box.kind === "task") {
      return box.input.closest("[data-task-add-url]").dataset.taskAddUrl
        + "&project=" + encodeURIComponent(box.field.dataset.project || "");
    }
    return box.input.closest("[data-add-url]").dataset.addUrl;
  }

  function search(box, then) {
    // The box still showing the chosen item means "show me the list", not a search.
    var typed = box.input.value.trim();
    var query = box.value.value && typed === box.input.dataset.chosen ? "" : typed;
    var seq = String(Number(box.input.dataset.seq || 0) + 1);
    box.input.dataset.seq = seq;
    fetch(searchUrl(box) + encodeURIComponent(query), { credentials: "same-origin" })
      .then(function (response) {
        if (response.redirected && window.TS && window.TS.loginExpired(response.url)) {
          window.TS.toLogin(); // the login has expired: never the login page in the list
          return "";
        }
        return response.ok ? response.text() : "";
      })
      .then(function (html) {
        if (box.input.dataset.seq !== seq) return; // an older answer arriving late
        box.list.innerHTML = html;
        rememberTasks(box.list);
        var options = comboOptions(box);
        options.forEach(function (o) { o.id = box.list.id + "-" + o.dataset.value; });
        var found = options.filter(function (o) { return !o.dataset.add; }).length;
        var noun = NOUNS[box.kind];
        box.status.textContent = (found
          ? found + " " + (found === 1 ? noun[0] : noun[1])
          : "No matching " + noun[0]) + (found < options.length ? ", or add one" : "");
        showList(box, true);
        var current = options.filter(function (o) { return o.dataset.value === box.value.value; })[0];
        if (current) current.scrollIntoView({ block: "nearest" });
        if (then) then(options);
      });
  }

  function chooseOption(box, option) {
    if (option.dataset.add === "allow") {
      showList(box, false);
      sendAllow(box, option.dataset.task);
      return;
    }
    if (option.dataset.add) {
      startAdding(box, option.dataset.code || "");
      return;
    }
    choose(box, option.dataset.value, option.dataset.label);
  }

  function choose(box, value, label) {
    box.value.value = value;
    box.input.value = label;
    box.input.dataset.chosen = label;
    showList(box, false);
    announce(box, value, label);
  }

  function announce(box, value, label) {
    box.input.dispatchEvent(new CustomEvent(box.kind + "-chosen", {
      bubbles: true, detail: { value: value, label: label },
    }));
  }

  function moveActive(box, step) {
    var options = comboOptions(box);
    if (!options.length) return;
    var at = options.indexOf(box.list.querySelector(".is-active"));
    var next = at < 0 ? (step > 0 ? 0 : options.length - 1)
      : Math.min(Math.max(at + step, 0), options.length - 1);
    setActive(box, options[next]);
  }

  function reset(field) {
    // Back to the choice the page was drawn with (the grid's ⋮ Change row), or empty.
    var box = combo(field.querySelector("[role=combobox]"));
    box.value.value = box.value.dataset.initial || "";
    box.input.value = box.input.defaultValue;
    box.input.dataset.chosen = box.input.defaultValue;
    showList(box, false);
    stopAdding(field);
  }

  function set(field, value, label) {
    // Choose (or clear) without announcing it: the page itself decided.
    var box = combo(field.querySelector("[role=combobox]"));
    box.value.value = value;
    box.input.value = label;
    box.input.dataset.chosen = label;
    showList(box, false);
    stopAdding(field);
  }
  window.SearchBox = { reset: reset, set: set };

  // --- adding a missing project or task from a week grid (D-218, D-224) -----------------

  function rememberTasks(container) {
    // Tasks of projects the page didn't know yet (or that just got a task) for the Task box.
    var page = document.getElementById("task-choices");
    container.querySelectorAll('script[type="application/json"]').forEach(function (script) {
      if (page) {
        var known = JSON.parse(page.textContent);
        var fresh = JSON.parse(script.textContent);
        Object.keys(fresh).forEach(function (key) { known[key] = fresh[key]; });
        page.textContent = JSON.stringify(known);
      }
      script.remove();
    });
  }

  function addSlot(box) {
    return box.field.querySelector("[data-role=" + box.kind + "-add]");
  }

  function stopAdding(field) {
    var slot = field.querySelector("[data-role=" + field.dataset.searchBox + "-add]");
    if (slot) {
      slot.innerHTML = "";
      slot.hidden = true;
    }
  }

  function addError(slot, message) {
    var error = slot.querySelector("[data-role=add-error]");
    if (!error) {
      slot.innerHTML = '<p class="invalid-feedback d-block mb-0" data-role="add-error" role="alert"></p>';
      error = slot.firstChild;
    }
    error.textContent = message;
    error.hidden = !message;
    slot.hidden = false;
  }

  function loggedOut(response) {
    if (response.redirected && window.TS && window.TS.loginExpired(response.url)) {
      window.TS.toLogin(); // the login has expired: never the login page in the dialog
      return true;
    }
    return false;
  }

  function refused(box) {
    return "You can't add a " + NOUNS[box.kind][0] + " here.";
  }

  function startAdding(box, code) {
    var slot = addSlot(box);
    if (!slot) return;
    if (box.value.value) choose(box, "", ""); // nothing chosen until it is added
    showList(box, false);
    var url = addUrl(box) + "&code=" + encodeURIComponent(code)
      + "&combo=" + encodeURIComponent(box.input.id);
    fetch(url, { credentials: "same-origin" }).then(function (response) {
      if (loggedOut(response)) return;
      return response.text().then(function (text) {
        if (!response.ok) {
          addError(slot, response.status === 400 ? text : refused(box));
          return;
        }
        slot.innerHTML = text;
        slot.hidden = false;
        slot.querySelector("[data-role=add-name]").focus();
      });
    });
  }

  function csrfToken() {
    var headers = JSON.parse(document.body.getAttribute("hx-headers") || "{}");
    return headers["X-CSRFToken"] || "";
  }

  function post(box, data, then) {
    var slot = addSlot(box);
    fetch(addUrl(box), {
      method: "POST", body: data, credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    }).then(function (response) {
      if (loggedOut(response)) return;
      return response.text().then(function (text) {
        if (!response.ok) {
          then(null);
          addError(slot, response.status === 400 ? text : refused(box));
          return;
        }
        then(text);
      });
    });
  }

  function picked(box, container) {
    // The answer chose something (added, or an existing task allowed here): use it.
    rememberTasks(container);
    var added = container.querySelector("[data-role=" + box.kind + "-added]");
    if (!added) return false;
    choose(box, added.dataset.value, added.dataset.label);
    stopAdding(box.field);
    box.status.textContent = added.dataset.status || "";
    box.input.focus();
    return true;
  }

  function sendAdd(slot, confirmed) {
    var box = boxOf(slot);
    var form = slot.querySelector("[data-role=add-form]");
    var data = new FormData();
    data.set("code", form.dataset.code);
    data.set("name", form.querySelector("[data-role=add-name]").value);
    data.set("description", form.querySelector("[data-role=add-description]").value);
    if (confirmed) data.set("confirmed", "1");
    post(box, data, function (text) {
      var answer = form.querySelector("[data-role=add-answer]");
      if (text === null) {
        answer.innerHTML = "";
        return;
      }
      addError(slot, "");
      answer.innerHTML = text;
      if (!picked(box, answer)) {
        var first = answer.querySelector("[data-add-action]");
        if (first) first.focus();
      }
    });
  }

  function sendAllow(box, task) {
    // "Use <task> on this project": the server allows it there (D-224), then it is chosen.
    var data = new FormData();
    data.set("use", task);
    post(box, data, function (text) {
      if (text === null) return;
      var answer = document.createElement("div");
      answer.innerHTML = text;
      picked(box, answer);
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-add-action]");
    if (!button) return;
    var slot = button.closest("[data-add-slot]");
    var box = boxOf(slot);
    var action = button.dataset.addAction;
    if (action === "back") {
      stopAdding(box.field);
      box.input.focus();
      search(box);
    } else if (action === "add" || action === "add-anyway") {
      sendAdd(slot, action === "add-anyway");
    } else if (action === "use") {
      choose(box, button.dataset.value, button.dataset.label);
      stopAdding(box.field);
      box.input.focus();
    } else if (action === "allow") {
      sendAllow(box, button.dataset.value);
    }
  });

  document.addEventListener("keydown", function (event) {
    // Enter in the name adds it; it never submits the week around it.
    if (event.key !== "Enter" || !event.target.matches("[data-role=add-name]")) return;
    event.preventDefault();
    sendAdd(event.target.closest("[data-add-slot]"), false);
  });

  var searchTimer = null;

  document.addEventListener("keydown", function (event) {
    var input = event.target.closest && event.target.closest("[data-search-box] [role=combobox]");
    if (!input) return;
    var box = combo(input);
    var open = !box.list.hidden;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      var step = event.key === "ArrowDown" ? 1 : -1;
      if (open) moveActive(box, step);
      else search(box, function () { moveActive(box, step); });
    } else if (event.key === "Enter") {
      event.preventDefault(); // never submits the form (the week, the report filters)
      var active = box.list.querySelector(".is-active");
      if (open && active) chooseOption(box, active);
    } else if (event.key === "Escape" && open) {
      event.preventDefault(); // closes the list only; a second Esc closes the dialog
      event.stopPropagation();
      showList(box, false);
    } else if (event.key === "Tab") {
      showList(box, false);
    }
  });

  document.addEventListener("input", function (event) {
    if (!event.target.matches("[data-search-box] [role=combobox]")) return;
    var box = combo(event.target);
    if (box.value.value && event.target.value !== box.input.dataset.chosen) {
      box.value.value = ""; // typing again: choose again ("Choose a project." / "… a task.")
      announce(box, "", "");
    }
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { search(box); }, 150);
  });

  document.addEventListener("mousedown", function (event) {
    // Keep the focus in the box while an option is clicked or tapped.
    if (event.target.closest(".project-combo-list")) event.preventDefault();
  });

  document.addEventListener("click", function (event) {
    var option = event.target.closest(".project-combo-list [role=option]");
    if (option) {
      var box = boxOf(option);
      chooseOption(box, option);
      box.input.focus();
    } else if (event.target.matches("[data-search-box] [role=combobox]")) {
      var clicked = combo(event.target);
      if (clicked.list.hidden) search(clicked);
    }
  });

  document.addEventListener("focusout", function (event) {
    var field = event.target.closest && event.target.closest("[data-search-box]");
    if (field && !field.contains(event.relatedTarget)) {
      showList(combo(field.querySelector("[role=combobox]")), false);
    }
  });
})();
