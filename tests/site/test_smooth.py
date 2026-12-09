"""Change 15, Part A on the server side (D-179, D-180, D-182): pages are boosted and what must
load normally is not; every page script starts through TS.onPage; motion comes from tokens
and stops for reduced motion; the keyboard shortcuts dialog."""

import re
from datetime import date
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from tests.site.test_design_system import THEME, TOKENS_CSS, app_templates

ROOT = Path(settings.BASE_DIR)
BASE = (ROOT / "templates" / "base.html").read_text()
APP_JS = (ROOT / "static" / "js" / "app.js").read_text()
PAGE_SCRIPTS = sorted(ROOT.glob("apps/*/static/*/*.js"))
# A link or form whose answer is a file, the Admin, or the login page: never boosted.
FILE_LINK = re.compile(r"csv|xlsx|excel|\sdownload[\s>]", re.I)

THIS_WEEK = date(2026, 10, 18)  # fixed_now's week

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])


def page_templates():
    """The app's own page templates: the Django Admin's pages are never boosted at all."""
    return [path for path in app_templates() if "admin" not in path.parts]


def tags(html, name):
    return re.findall(rf"<{name}\b[^>]*>", html)


def test_pages_are_boosted_and_files_admin_and_logout_are_not(org, login_as, client):
    """T-315: logged in, the page is boosted (links and forms swap the main content) with the
    app shell as the history element and no page copies kept in the browser; visitors' pages
    are not boosted; a boosted request gets the same whole page; every link or form that
    answers with a file, the Admin site link and Log out are marked hx-boost="false" — in
    every template (D-179)."""
    anonymous = client.get(reverse("login")).content.decode()
    assert "hx-boost" not in anonymous and "chart.umd" not in anonymous

    html = login_as(org.hr).get(reverse("home")).content.decode()
    body = tags(html, "body")[0]
    assert 'hx-boost="true"' in body and "X-CSRFToken" in body
    assert '<div class="app-shell" hx-history-elt>' in html
    assert "{#" not in html and "#}" not in html  # no template comment leaks onto the page
    assert """<meta name="htmx-config" content='{"historyCacheSize": 0}'>""" in html
    assert '<ol id="crumbs">' in html and 'id="route-status"' in html

    boosted = client.get(reverse("home"), headers={"HX-Request": "true", "HX-Boosted": "true"})
    page = boosted.content.decode()
    assert "<title>" in page and 'id="main-menu"' in page and 'id="main"' in page
    assert len(page) == len(html)  # nothing is cut down for a boosted request

    logout = next(t for t in tags(html, "form") if reverse("logout") in t)
    assert 'hx-boost="false"' in logout
    links = {
        re.search(r'title="([^"]+)"', t).group(1): t for t in tags(html, "a") if "sidebar-link" in t
    }
    assert 'hx-boost="false"' in links["Admin site"]
    assert not any("hx-boost" in tag for name, tag in links.items() if name != "Admin site")

    checked = 0
    for path in page_templates():
        source = path.read_text()
        for tag in tags(source, "a") + tags(source, "form"):
            if FILE_LINK.search(tag):
                assert 'hx-boost="false"' in tag, (path.name, tag)
                checked += 1
        assert "this.form.submit()" not in source, path.name  # requestSubmit() can be boosted
    assert checked >= 12  # payroll CSVs, report Excel / CSV, "Download all periods"

    payroll = login_as(org.payroll).get(reverse("payroll")).content.decode()
    download_all = next(t for t in tags(payroll, "form") if 'id="download-all"' in t)
    assert 'hx-boost="false"' in download_all


def test_every_page_script_is_loaded_once_and_starts_through_on_page(org, login_as):
    """T-316: pages change without a reload, so every page's script is loaded once in
    base.html (no template brings its own) and prepares its page through TS.onPage, which runs
    at the first load, after every swap and after Back / Forward; charts are destroyed when a
    page leaves (D-179)."""
    html = login_as(org.manager).get(reverse("approvals")).content.decode()
    for script in PAGE_SCRIPTS:
        name = f"{script.parent.name}/{script.name}"
        assert html.count(f'{name}"') == 1, name
        if script.name != "project_search.js":  # only document-wide listeners: nothing to start
            assert "TS.onPage(" in script.read_text(), name
    order = [
        html.index(name)
        for name in (
            "htmx.min.js",
            "js/app.js",
            "chart.umd.min.js",
            "js/charts.js",
            "timesheets/grid.js",
        )
    ]
    assert order == sorted(order) and html.index('id="toasts"') < order[0]
    for path in page_templates():
        if path.name != "base.html":
            assert "<script" not in path.read_text(), path.name

    assert "TS.onPage = function" in APP_JS
    for event in (
        "htmx:beforeSwap",
        "htmx:afterSwap",
        "htmx:historyRestore",
        "htmx:historyCacheMissLoad",
    ):
        assert f'"{event}"' in APP_JS, event
    assert 'detail.selectOverride = "#main"' in APP_JS and "window.location.assign" in APP_JS
    charts = (ROOT / "static" / "js" / "charts.js").read_text()
    assert '"ts:pageleave"' in charts and ".destroy()" in charts
    grid = (ROOT / "apps/timesheets/static/timesheets/grid.js").read_text()
    for guard in ('"htmx:confirm"', '"popstate"', '"beforeunload"'):  # links, Back, the tab
        assert guard in grid, guard
    assert "TS.loginExpired = function" in APP_JS and "TS.toLogin = function" in APP_JS
    assert 'data-login-url="/login/"' in html  # where an expired login is sent (D-179)


def test_motion_tokens_reduced_motion_and_the_shortcuts_dialog(org, login_as, client):
    """T-317: motion is tokens (--ts-motion-fast / base / slow, --ts-ease) used by the page
    fade, dialogs, menus, toasts and the sidebar, with no duration written out for them; the
    reduced-motion rule switches transitions and animations off; the style guide shows them;
    the Keyboard shortcuts dialog is on every logged-in page and in the user menu (D-180,
    D-182)."""
    for token in ("--ts-motion-fast", "--ts-motion-base", "--ts-motion-slow", "--ts-ease"):
        assert re.search(rf"{token}:\s*[^;]+;", TOKENS_CSS), token
    motion = THEME.split("/* ---- Motion (Change 15, D-180)")[1].split("/* Reports")[0]
    for selector in (
        ".app-main.page-enter",
        "dialog.cell-dialog[open]",
        ".dropdown-menu.show",
        "@starting-style",
    ):
        assert selector in motion, selector
    moving = [line for line in THEME.splitlines() if re.search(r"\b(transition|animation):", line)]
    loops = ("htmx-bar", "skeleton")  # endless loading loops, not a movement from A to B
    for line in moving:
        if not any(loop in line for loop in loops):
            assert not re.search(r"\d(ms|s)\b", line), line  # durations only through tokens
    assert re.search(r"\.app-sidebar \{[^}]*transition: width var\(--ts-motion-base\)", THEME)
    assert "animation: ts-toast-in var(--ts-motion-base)" in THEME
    reduced = THEME.split("@media (prefers-reduced-motion: reduce)")[1].split("\n}")[0]
    assert "transition-duration: 0.01ms !important" in reduced
    assert "animation-duration: 0.01ms !important" in reduced

    guide = login_as(org.hr).get(reverse("styleguide")).content.decode()
    assert 'id="guide-motion"' in guide
    for name in ("fast", "base", "slow"):
        assert f"--ts-motion-{name}" in guide
    assert guide.count('class="autosave-note" data-state="saved"') == 2  # light and dark pane

    html = login_as(org.dev1).get(reverse("timesheets")).content.decode()
    dialog = html.split('<dialog class="cell-dialog" id="shortcuts"')[1].split("</dialog>")[0]
    for text in (
        "Keyboard shortcuts",
        "<kbd>?</kbd>",
        "<kbd>Esc</kbd>",
        "<kbd>←</kbd>",
        "<kbd>Home</kbd>",
        "<kbd>Enter</kbd>",
    ):
        assert text in dialog, text
    assert "data-shortcuts-open" in html.split('aria-labelledby="who-am-i"')[1].split("</ul>")[0]
    assert "js/keyboard.js" in html
    client.logout()  # visitors have no shortcuts to show
    assert 'id="shortcuts"' not in client.get(reverse("login")).content.decode()


def test_palette_and_phone_day_view_are_part_of_every_page(org, login_as, client, fixed_now):
    """T-333: every logged-in page has the command palette (dialog, Search button, its script)
    and names it in the Keyboard shortcuts; it mentions people only to those it finds people
    for; visitors have none. The weekly grid carries the phone's day bar, hidden until the
    script shows it, and the one-day view only hides columns — below 576 px, with no change to
    the form (D-185, D-186)."""
    html = login_as(org.dev1).get(reverse("timesheet_week", args=[THIS_WEEK])).content.decode()
    palette = html.split('<dialog class="cell-dialog palette" id="palette"')[1].split("</dialog>")[
        0
    ]
    assert f'data-search-url="{reverse("search")}"' in palette
    assert 'role="combobox"' in palette and 'id="palette-results" role="listbox"' in palette
    assert "data-palette-open" in html and "js/palette.js" in html
    assert "people" not in palette  # an employee finds no people
    shortcuts = html.split('id="shortcuts"')[1].split("</dialog>")[0]
    assert "<kbd>⌘K</kbd>" in shortcuts and "Search pages, your weeks, projects</dd>" in shortcuts
    for person in (org.manager, org.hr, org.payroll):
        page = login_as(person).get(reverse("home")).content.decode()
        assert "Search pages, your weeks, projects, people…" in page, person
    client.logout()
    assert 'id="palette"' not in client.get(reverse("login")).content.decode()

    bar = html.split('data-role="day-nav"')[1].split("</div>")[0]
    assert html.count('data-role="day-nav" hidden') == 1  # hidden without the script
    assert 'data-grid-action="day-prev"' in bar and 'aria-label="Previous day"' in bar
    whole_bar = html.split('data-role="day-nav"')[1].split('class="table-responsive')[0]
    for part in ('aria-label="Next day"', 'data-role="day-name"', 'data-role="day-nav-total"'):
        assert part in whole_bar, part
    grid = (ROOT / "apps/timesheets/static/timesheets/grid.js").read_text()
    assert 'window.matchMedia("(max-width: 575.98px)")' in grid
    view = THEME.split("The phone's one-day view")[1].split("/* ---- Motion")[0]
    hidden = ".is-day-view .week-grid :is(th.grid-day, td.grid-cell, td.grid-day-total)"
    assert hidden + " { display: none; }" in view
    for day in range(7):  # day n is the table's column n + 2
        assert f'[data-day-shown="{day}"] tr > :nth-child({day + 2})' in view
    assert "name=" not in view and "disabled" not in view  # nothing leaves the form
