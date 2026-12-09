// The command palette (Change 15, D-185): ⌘K / Ctrl+K or the Search button opens a dialog
// (templates/includes/palette.html); what is typed is searched on the server, which answers
// with links only to pages this person may already open. Up / Down choose, Enter opens. A
// result is an ordinary link, so opening it goes through everything a link does: no reload
// (D-179), the "leave without saving?" question, and the login page when the login expired.
(function () {
  var timer = null;
  var asked = 0; // only the newest answer is shown

  function dialog() {
    return document.getElementById("palette");
  }

  function options(list) {
    return Array.from(list.querySelectorAll(".palette-option"));
  }

  function activate(panel, option) {
    var input = panel.querySelector("#palette-input");
    options(panel).forEach(function (other) {
      other.classList.toggle("is-active", other === option);
      other.setAttribute("aria-selected", String(other === option));
    });
    if (option) {
      input.setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({ block: "nearest" });
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function show(panel, html) {
    var list = panel.querySelector("#palette-results");
    list.innerHTML = html;
    window.htmx.process(list); // the results are boosted links, like every other link
    activate(panel, options(list)[0] || null);
  }

  function search(panel, text) {
    var mine = ++asked;
    fetch(panel.dataset.searchUrl + "?q=" + encodeURIComponent(text), {
      credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" },
    }).then(function (response) {
      if (response.redirected && window.TS.loginExpired(response.url)) {
        panel.close();
        window.TS.toLogin(); // never the login page inside the results
        return null;
      }
      if (!response.ok) throw new Error("search failed");
      return response.text();
    }).then(function (html) {
      if (html !== null && mine === asked) show(panel, html);
    }).catch(function () {
      if (mine === asked) show(panel, '<p class="palette-empty">Could not search — no answer from the server.</p>');
    });
  }

  function open() {
    var panel = dialog();
    if (!panel || document.querySelector("dialog[open]")) return false; // not over another dialog
    var input = panel.querySelector("#palette-input");
    input.value = "";
    show(panel, ""); // never the last search's results while the new answer is on its way
    panel.showModal();
    input.focus();
    search(panel, "");
    return true;
  }

  document.addEventListener("keydown", function (event) {
    var panel = dialog();
    if (!panel) return;
    if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
      if (panel.open) {
        event.preventDefault();
        panel.close();
      } else if (open()) {
        event.preventDefault();
      }
      return;
    }
    if (!panel.open || event.target.id !== "palette-input") return;
    var all = options(panel);
    var at = all.indexOf(panel.querySelector(".palette-option.is-active"));
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!all.length) return;
      var next = event.key === "ArrowDown" ? at + 1 : at - 1;
      activate(panel, all[(next + all.length) % all.length]);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (all[at]) all[at].click();
    }
  });

  document.addEventListener("input", function (event) {
    if (event.target.id !== "palette-input") return;
    var panel = dialog();
    clearTimeout(timer);
    timer = setTimeout(function () { search(panel, event.target.value.trim()); }, 150);
  });

  document.addEventListener("click", function (event) {
    var panel = dialog();
    if (!panel) return;
    if (event.target.closest("[data-palette-open]")) open();
    else if (event.target.closest(".palette-option")) panel.close(); // the link takes over
    else if (event.target === panel) panel.close(); // a click on the dimmed page around it
  });
})();
