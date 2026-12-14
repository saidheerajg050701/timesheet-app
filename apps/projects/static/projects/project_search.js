// The project search box (Change 10b, D-157; shared with Reports → Project hours, D-161).
// A combobox: the server lists and sorts the projects (the address is the closest
// data-projects-url); this only shows the list, moves through it (↑/↓, Enter, Esc, click) and
// keeps the chosen id in the hidden new-project field, then announces "project-chosen" so the
// page can react (the grid fills its Task list, the report adds a project). The server checks
// every project again when it is used. In a week grid the list ends with "Add project with
// code X" and "Other – project not in the list" (Change 20, D-218): they open a small form
// below the box (/projects/add/), and the project added — or one the server suggests instead —
// is chosen like any other.
(function () {
  function combo(input) {
    var field = input.closest("[data-role=new-project-field]");
    return {
      input: input,
      list: document.getElementById(input.getAttribute("aria-controls")),
      value: field.querySelector("[data-role=new-project]"),
      status: field.querySelector("[data-role=project-count]"),
    };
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

  function searchProjects(box, then) {
    // The box still showing the chosen project means "show me the list", not a search.
    var typed = box.input.value.trim();
    var query = box.value.value && typed === box.input.dataset.chosen ? "" : typed;
    var seq = String(Number(box.input.dataset.seq || 0) + 1);
    box.input.dataset.seq = seq;
    var url = box.input.closest("[data-projects-url]").dataset.projectsUrl;
    fetch(url + "?q=" + encodeURIComponent(query), { credentials: "same-origin" })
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
        box.status.textContent = (found
          ? found + (found === 1 ? " project" : " projects")
          : "No matching project") + (found < options.length ? ", or add one" : "");
        showList(box, true);
        var current = options.filter(function (o) { return o.dataset.value === box.value.value; })[0];
        if (current) current.scrollIntoView({ block: "nearest" });
        if (then) then(options);
      });
  }

  function chooseProject(box, option) {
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
    box.input.dispatchEvent(new CustomEvent("project-chosen", {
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
    // Back to the project the page was drawn with (the grid's ⋮ Change row), or empty.
    var input = field.querySelector("[data-role=project-search]");
    var box = combo(input);
    box.value.value = box.value.dataset.initial || "";
    input.value = input.defaultValue;
    input.dataset.chosen = input.defaultValue;
    showList(box, false);
    stopAdding(field);
  }
  window.ProjectSearch = { reset: reset };

  // --- adding a missing project from a week grid (Change 20, D-218) ---------------------

  function rememberTasks(container) {
    // Tasks of projects the page didn't know yet (added since it was drawn) for the Task list.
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
    return box.input.closest("[data-role=new-project-field]").querySelector("[data-role=project-add]");
  }

  function stopAdding(field) {
    var slot = field.querySelector("[data-role=project-add]");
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

  function startAdding(box, code) {
    var slot = addSlot(box);
    if (!slot) return;
    if (box.value.value) choose(box, "", ""); // nothing chosen until the project is added
    showList(box, false);
    var url = box.input.closest("[data-add-url]").dataset.addUrl;
    url += "&code=" + encodeURIComponent(code) + "&combo=" + encodeURIComponent(box.input.id);
    fetch(url, { credentials: "same-origin" }).then(function (response) {
      if (loggedOut(response)) return;
      return response.text().then(function (text) {
        if (!response.ok) {
          addError(slot, response.status === 400 ? text : "You can't add a project here.");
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

  function sendAdd(slot, confirmed) {
    var form = slot.querySelector("[data-role=add-form]");
    var input = slot.closest("[data-role=new-project-field]").querySelector("[data-role=project-search]");
    var data = new FormData();
    data.set("code", form.dataset.code);
    data.set("where", form.dataset.where);
    data.set("name", form.querySelector("[data-role=add-name]").value);
    data.set("description", form.querySelector("[data-role=add-description]").value);
    if (confirmed) data.set("confirmed", "1");
    var url = input.closest("[data-add-url]").dataset.addUrl;
    fetch(url, {
      method: "POST", body: data, credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    }).then(function (response) {
      if (loggedOut(response)) return;
      return response.text().then(function (text) {
        var answer = form.querySelector("[data-role=add-answer]");
        if (!response.ok) {
          answer.innerHTML = "";
          addError(slot, response.status === 400 ? text : "You can't add a project here.");
          return;
        }
        addError(slot, "");
        answer.innerHTML = text;
        rememberTasks(answer);
        var added = answer.querySelector("[data-role=project-added]");
        if (added) {
          usePicked(slot, input, added.dataset.value, added.dataset.label);
          combo(input).status.textContent = "Project added: " + added.dataset.label + ". HR will review it.";
        } else {
          var first = answer.querySelector("[data-add-action]");
          if (first) first.focus();
        }
      });
    });
  }

  function usePicked(slot, input, value, label) {
    choose(combo(input), value, label);
    stopAdding(slot.closest("[data-role=new-project-field]"));
    input.focus();
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-add-action]");
    if (!button) return;
    var slot = button.closest("[data-role=project-add]");
    var input = slot.closest("[data-role=new-project-field]").querySelector("[data-role=project-search]");
    var action = button.dataset.addAction;
    if (action === "back") {
      stopAdding(slot.closest("[data-role=new-project-field]"));
      input.focus();
      searchProjects(combo(input));
    } else if (action === "add" || action === "add-anyway") {
      sendAdd(slot, action === "add-anyway");
    } else if (action === "use") {
      usePicked(slot, input, button.dataset.value, button.dataset.label);
    }
  });

  document.addEventListener("keydown", function (event) {
    // Enter in the name adds the project; it never submits the week around it.
    if (event.key !== "Enter" || !event.target.matches("[data-role=add-name]")) return;
    event.preventDefault();
    sendAdd(event.target.closest("[data-role=project-add]"), false);
  });

  var searchTimer = null;

  document.addEventListener("keydown", function (event) {
    var input = event.target.closest && event.target.closest("[data-role=project-search]");
    if (!input) return;
    var box = combo(input);
    var open = !box.list.hidden;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      var step = event.key === "ArrowDown" ? 1 : -1;
      if (open) moveActive(box, step);
      else searchProjects(box, function () { moveActive(box, step); });
    } else if (event.key === "Enter") {
      event.preventDefault(); // never submits the form (the week, the report filters)
      var active = box.list.querySelector(".is-active");
      if (open && active) chooseProject(box, active);
    } else if (event.key === "Escape" && open) {
      event.preventDefault(); // closes the list only; a second Esc closes the dialog
      event.stopPropagation();
      showList(box, false);
    } else if (event.key === "Tab") {
      showList(box, false);
    }
  });

  document.addEventListener("input", function (event) {
    if (!event.target.matches("[data-role=project-search]")) return;
    var box = combo(event.target);
    if (box.value.value && event.target.value !== box.input.dataset.chosen) {
      box.value.value = ""; // typing again: choose again ("Choose a project.")
      announce(box, "", "");
    }
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { searchProjects(box); }, 150);
  });

  document.addEventListener("mousedown", function (event) {
    // Keep the focus in the box while an option is clicked or tapped.
    if (event.target.closest(".project-combo-list")) event.preventDefault();
  });

  document.addEventListener("click", function (event) {
    var option = event.target.closest(".project-combo-list [role=option]");
    if (option) {
      var input = option.closest("[data-role=new-project-field]").querySelector("[data-role=project-search]");
      chooseProject(combo(input), option);
      input.focus();
    } else if (event.target.matches("[data-role=project-search]")) {
      var box = combo(event.target);
      if (box.list.hidden) searchProjects(box);
    }
  });

  document.addEventListener("focusout", function (event) {
    var field = event.target.closest && event.target.closest("[data-role=new-project-field]");
    if (field && !field.contains(event.relatedTarget)) {
      showList(combo(field.querySelector("[data-role=project-search]")), false);
    }
  });
})();
