"""The design system of Change 14 (D-176, D-178): sidebar, style guide, tokens, vendored assets,
toasts, the one page width, the filter bar, and the Admin, error page and emails."""

import re
from datetime import date
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

from apps.directory.services.navigation import GROUPS, sidebar
from apps.directory.services.permissions import menu_for
from apps.timesheets.templatetags.timesheet_tags import TONES
from tests.forms import form, work
from tests.site.test_ui_theme import contrast, tokens

ROOT = Path(settings.BASE_DIR)
STATIC = ROOT / "static"
THEME = (STATIC / "css" / "theme.css").read_text()
TOKENS_CSS = (STATIC / "css" / "tokens.css").read_text()
SPRITE = (STATIC / "vendor" / "lucide" / "sprite.svg").read_text()
ADMIN_CSS = (STATIC / "css" / "admin.css").read_text()
# The only files with colours written out: the 500 page is shown without static files and
# email programs need inline colours. Both must use the tokens' values (T-310).
NOT_YET = ("500.html", "email")

MY_WORK = ("My work", ["Dashboard", "Timesheets", "Requests"])
TEAM = ("Team", ["Team", "Approvals", "Change requests"])
PAYROLL = ("Payroll", ["Pay periods", "Pending approvals", "Corrections"])
ADMIN = ("Admin", ["Admin site", "Style guide"])


def groups_in(html):
    """[(group, [item labels])] of the sidebar as the page shows it."""
    menu = html.split('id="main-menu"')[1].split("</nav>")[0]
    found = []
    for part in menu.split('data-group="')[1:]:
        labels = re.findall(r'class="sidebar-label">([^<]+)<', part)
        found.append((part.split('"')[0], labels))
    return found


def app_templates():
    folders = [ROOT / "templates", *(ROOT / "apps").glob("*/templates")]
    for folder in folders:
        for path in folder.rglob("*.html"):
            if not any(part in NOT_YET for part in path.parts):
                yield path


def test_sidebar_shows_only_what_a_role_may_open(org, login_as, client):
    """T-296: the sidebar groups items as My work / Team / Reports / Payroll / Admin and shows
    only the groups and items the person may open (permissions.menu_for decides, nothing
    else); the current section is marked; a visitor gets no sidebar (D-176)."""
    reports_own = ("Reports", ["Project hours"])
    reports_costs = ("Reports", ["Project hours", "Project budget"])
    expected = {
        org.dev1: [MY_WORK, reports_own],
        org.manager: [MY_WORK, TEAM, reports_costs],
        org.payroll: [MY_WORK, reports_costs, PAYROLL],
        org.finance: [MY_WORK, TEAM, reports_costs, PAYROLL],
        org.hr: [MY_WORK, TEAM, reports_costs, PAYROLL, ADMIN],
    }
    for person, groups in expected.items():
        html = login_as(person).get(reverse("home")).content.decode()
        assert groups_in(html) == groups, person.employee_code
        built = sidebar(menu_for(person), "home")["groups"]
        assert [(g["label"], [i["label"] for i in g["items"]]) for g in built] == groups

    every_need = {item.need for _, items in GROUPS for item in items} - {""}
    assert every_need <= set(menu_for(org.hr))  # each item is tied to a menu_for permission

    detail = reverse("approval_detail", args=[date(2026, 9, 27), "DEV1"])
    html = login_as(org.manager).get(detail).content.decode()
    current = re.findall(r'<a class="sidebar-link active" href="([^"]+)" aria-current="page"', html)
    assert current == [reverse("approvals")]
    crumbs = html.split('aria-label="Breadcrumb"')[1].split("</nav>")[0]
    assert f'<a href="{reverse("approvals")}">Approvals</a>' in crumbs and "John Kim" in crumbs
    for name in ("sidebar-open", "sidebar-collapse", "who-am-i"):
        assert f'id="{name}"' in html
    assert 'class="skip-link" href="#main"' in html and '<main class="app-main" id="main"' in html

    client.logout()
    login_page = client.get(reverse("login")).content.decode()
    assert 'id="main-menu"' not in login_page and 'class="is-anon"' in login_page


def test_style_guide_is_for_admins(org, login_as, client):
    """T-297: /styleguide/ opens for admins only (403 for a manager, an employee and payroll; a
    visitor is sent to log in) and shows every colour token, type size, icon, status tone and
    the components in a light and a dark pane (D-176)."""
    url = reverse("styleguide")
    for person in (org.dev1, org.manager, org.payroll):
        assert login_as(person).get(url).status_code == 403, person.employee_code
    client.logout()
    assert client.get(url).status_code == 302
    page = login_as(org.hr).get(url)
    html = page.content.decode()
    assert page.status_code == 200
    for name in ("--ts-accent", "--ts-brand-600", "--ts-surface", "--ts-danger-text"):
        assert f'style="background: var({name})"' in html, name
    for tone in set(TONES.values()):
        assert f"tone-{tone}" in html, tone
    labels = "Draft Submitted Locked Reopened Approved Rejected Missed Late Overdue Paid Finalized"
    for label in (*labels.split(), "On track", "At risk", "Over budget"):
        assert f">{label}</span>" in html, label
    for icon in re.findall(r'<symbol id="i-([\w-]+)"', SPRITE):
        assert f"sprite.svg#i-{icon}" in html, icon
    assert html.count('data-bs-theme="light" data-pane="light"') == 1
    assert html.count('data-bs-theme="dark" data-pane="dark"') == 1
    assert html.count("Project search box") == 2  # the same components in both panes


def test_tokens_cover_both_themes_and_nothing_bypasses_them():
    """T-298: every colour token has a light and a dark value; in the dark theme too every
    badge tone, body and muted text, the accent and success buttons, links and the active menu
    item reach 4.5:1 (WCAG AA); theme.css and the page templates use only tokens that exist
    and never a literal colour (D-176)."""
    light, dark = tokens("light"), tokens("dark")
    dark_block = TOKENS_CSS[TOKENS_CSS.index('[data-bs-theme="dark"] {') :]
    redefined = set(re.findall(r"(--ts-[\w-]+):", dark_block))
    prefixes = ("--ts-tone-", "--ts-text", "--ts-bg", "--ts-surface", "--ts-border", "--ts-link")
    prefixes += ("--ts-chart-", "--ts-accent-soft")
    colour = re.compile(r"#[0-9a-fA-F]{6}$|rgba\(|\d+, \d+, \d+$")
    themed = {n for n, value in light.items() if n.startswith(prefixes) and colour.match(value)}
    assert themed <= redefined, sorted(themed - redefined)
    assert redefined <= set(light)  # dark never invents a token

    for theme in (light, dark):
        tones = {name[len("--ts-tone-") : -3] for name in theme if name.startswith("--ts-tone-")}
        pairs = [(theme[f"--ts-tone-{t}-fg"], theme[f"--ts-tone-{t}-bg"]) for t in tones]
        pairs += [
            (theme["--ts-text"], theme["--ts-bg"]),
            (theme["--ts-text"], theme["--ts-surface"]),
            (theme["--ts-text-muted"], theme["--ts-bg"]),
            (theme["--ts-text-muted"], theme["--ts-surface"]),
            (theme["--ts-text-muted"], theme["--ts-surface-muted"]),
            (theme["--ts-text-subtle"], theme["--ts-surface"]),
            (theme["--ts-on-accent"], theme["--ts-accent"]),
            (theme["--ts-on-accent"], theme["--ts-success"]),
            (theme["--ts-link"], theme["--ts-surface"]),
            (theme["--ts-link"], theme["--ts-bg"]),
            (theme["--ts-accent-soft-text"], theme["--ts-accent-soft"]),
            (theme["--ts-danger-text"], theme["--ts-surface"]),
            (theme["--ts-success-text"], theme["--ts-surface"]),
            (theme["--ts-warning-text"], theme["--ts-warning-soft"]),
            (theme["--ts-danger-text"], theme["--ts-danger-soft"]),
            (theme["--ts-info-text"], theme["--ts-info-soft"]),
        ]
        for fg, bg in pairs:
            assert contrast(fg, bg) >= 4.5, (fg, bg, round(contrast(fg, bg), 2))

    literal = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")
    assert literal.findall(THEME) == [] and literal.findall(ADMIN_CSS) == []
    sources = {"theme.css": THEME, "admin.css": ADMIN_CSS} | {
        str(p.relative_to(ROOT)): p.read_text() for p in app_templates()
    }
    for name, text in sources.items():
        used = set(re.findall(r"var\((--ts-[\w-]+)\)", text))
        assert used <= set(light), (name, sorted(used - set(light)))
        if not name.endswith(".css"):
            assert not re.search(r"#[0-9a-fA-F]{6}\b", text), name


def test_font_and_icons_are_vendored_with_their_licences():
    """T-299: Inter and the Lucide icons are files in static/vendor with their licences (SIL OFL
    1.1, ISC), listed in the vendor README; no page, stylesheet or script loads anything from
    outside the app; every icon a template or the sidebar asks for is in the sprite (D-176)."""
    inter = STATIC / "vendor" / "inter"
    assert (inter / "InterVariable.woff2").stat().st_size > 100_000
    assert "SIL Open Font License, Version 1.1" in (inter / "LICENSE.txt").read_text()
    assert "ISC License" in (STATIC / "vendor" / "lucide" / "LICENSE").read_text()
    assert 'url("../vendor/inter/InterVariable.woff2")' in TOKENS_CSS
    readme = (STATIC / "vendor" / "README.md").read_text()
    for word in ("Inter", "SIL Open Font License", "Lucide", "ISC", "inter/LICENSE.txt"):
        assert word in readme, word

    outside = re.compile(r"""(?:src|href|url\()\s*=?\s*["'(]?\s*(?:https?:)?//""")
    files = [*app_templates(), *(STATIC / "css").glob("*.css"), *(STATIC / "js").glob("*.js")]
    files += list((ROOT / "apps").glob("*/static/*/*.js"))
    for path in files:
        assert not outside.search(path.read_text()), path

    icons = set(re.findall(r'<symbol id="i-([\w-]+)"', SPRITE))
    assert "<script" not in SPRITE and "href" not in SPRITE
    asked = {item.icon for _, items in GROUPS for item in items}
    for path in app_templates():
        asked |= set(re.findall(r'icon\.html" with name="([\w-]+)"', path.read_text()))
    assert asked <= icons, sorted(asked - icons)


def test_messages_are_toasts(org, login_as, project, fixed_now):
    """T-300: the message after an action is a toast in the toast area (role="alert", an icon,
    a close button), not a banner at the top of the page: green for success, red for a
    refusal, which stays until closed (D-176)."""
    week = date(2026, 10, 18)
    client = login_as(org.dev1)
    rows = form(work(date(2026, 10, 19), "09:00", "17:00", project))
    html = client.post(reverse("timesheet_week", args=[week]), rows, follow=True).content.decode()
    toasts = html.split('id="toasts"')[1].split("<script")[0]
    assert 'class="toast show app-toast toast-success" role="alert" data-level="success"' in toasts
    assert '<div class="toast-text">Draft saved.</div>' in toasts
    assert "data-toast-close" in toasts and "sprite.svg#i-circle-check" in toasts
    main = html.split('<main class="app-main')[1].split("</main>")[0]
    assert "Draft saved." not in main and "alert-success" not in main

    refused = client.post(reverse("request_change", args=[week]), {"reason": ""}, follow=True)
    toasts = refused.content.decode().split('id="toasts"')[1]
    assert 'toast-danger" role="alert" data-level="error"' in toasts
    app_js = (STATIC / "js" / "app.js").read_text()
    assert "KEEP = { error: true, warning: true }" in app_js and "6000" in app_js


@pytest.mark.parametrize("name", ["theme-init.js", "app.js", "charts.js"])
def test_layout_scripts_are_served(client, name):
    """The layout's scripts are served like every static file (D-96, D-131)."""
    response = client.get(f"/static/js/{name}")
    assert response.status_code == 200 and response["Cache-Control"] == "no-cache"


@pytest.mark.django_db(databases=["default", "payroll"])  # the payroll pages too
def test_every_page_has_the_same_width(org, login_as):
    """T-308: every page starts at the same left edge beside the sidebar and has the same
    maximum width: one .app-main rule with one width token, not centred, and no page asks for
    a width of its own; only visitors' pages (no sidebar) are centred (D-178)."""
    main = THEME.split(".app-main {")[1].split("}")[0]
    assert "max-width: var(--ts-max-width);" in main and "margin-inline: 0;" in main
    assert ".is-anon .app-main { margin-inline: auto; }" in THEME
    assert THEME.count("max-width: var(--ts-max-width") == 1
    assert [name for name in tokens("light") if name.startswith("--ts-max-width")] == [
        "--ts-max-width"
    ]
    for path in app_templates():
        text = path.read_text()
        assert "main_class" not in text and "app-main-wide" not in text, path
    client = login_as(org.hr)
    names = ("home", "timesheets", "requests", "team", "approvals", "project_hours")
    for name in (*names, "project_budget", "payroll", "payroll_corrections", "profile"):
        html = client.get(reverse(name)).content.decode()
        assert html.count('<main class="app-main" id="main" tabindex="-1">') == 1, name


def test_report_filters_are_one_filter_bar(org, login_as):
    """T-309: Project hours and Project budget show their filters as one filter bar — every
    filter a field with the same label style, the project search box and the Apply button in
    the same bar — and the top bar says "Reports › Project hours"; the small "Reports" line
    above the heading is gone. The filters themselves are unchanged (D-178)."""
    client = login_as(org.hr)
    for name, title, labels in (
        ("project_hours", "Project hours", ["Period", "From", "To", "Hours", "People", "Manager"]),
        ("project_budget", "Project budget", ["Period", "From", "To", "People", "Manager"]),
    ):
        html = client.get(reverse(name)).content.decode()
        form = html.split('id="report-filters"')[1].split("</form>")[0]
        assert '<form method="get" class="filter-bar" id="report-filters"' in html
        found = re.findall(r'<label for="id_\w+" class="([\w -]+)">([^<]+)</label>', form)
        assert [label for _, label in found][: len(labels)] == labels, name
        assert {cls for cls, _ in found} == {"form-label"}  # one label style
        assert form.count('class="filter-field') >= len(labels) + 1  # + the project search box
        assert '<label class="form-label" for="report-project">Project</label>' in form
        assert 'data-role="project-chips"' in form and 'data-role="all-projects"' in form
        assert form.rstrip().endswith(
            '<div class="filter-actions"><button type="submit" class="btn btn-sm btn-primary">'
            "Apply</button></div>"
        )
        assert 'class="row' not in form and 'class="col-' not in form
        crumbs = html.split('aria-label="Breadcrumb"')[1].split("</nav>")[0]
        assert f'<li class="crumb-group">Reports</li><li><span class="crumb-here">{title}' in crumbs
        header = html.split('<header class="page-header">')[1].split("</header>")[0]
        assert "Reports" not in header and f">{title}</h1>" in header
    hours = client.get(reverse("project_hours")).content.decode()
    assert 'name="empty" value="1" id="id_empty"' in hours.split('id="report-filters"')[1]
    home = client.get(reverse("home")).content.decode()
    assert "crumb-group" not in home  # only Reports names its group
    for group in sidebar(menu_for(org.hr), "payroll")["groups"]:
        for item in group["items"]:
            assert item["group"] == ("Reports" if group["label"] == "Reports" else "")


def test_admin_error_page_and_emails_use_the_brand(org, login_as):
    """T-310: the Django Admin loads the tokens and css/admin.css (which maps the admin's
    colours and font to tokens only), follows the app's theme and shows the logo; the 500 page
    and the email templates, which must write colours out, use only the tokens' values — the
    indigo brand and the Inter font first (D-178)."""
    html = login_as(org.hr).get(reverse("admin:index")).content.decode()
    for asset in ("css/tokens.css", "css/admin.css", "js/theme-init.js"):
        assert f"/static/{asset}" in html, asset
    assert "dark_mode.css" not in html and "admin/js/theme.js" not in html
    assert '<span class="admin-logo" aria-hidden="true">T</span>Timesheets Admin' in html
    assert ">Pending approvals</a>" in html  # the admin's own links are still there
    for name in ("--primary", "--body-bg", "--link-fg", "--button-bg", "--font-family-primary"):
        assert re.search(rf"{name}: var\(--ts-[\w-]+\);", ADMIN_CSS), name
    assert ":root[data-bs-theme] {" in ADMIN_CSS and ".theme-toggle { display: none; }" in ADMIN_CSS

    light, dark = tokens("light"), tokens("dark")
    hexes = re.compile(r"#[0-9a-fA-F]{6}\b")
    page = (ROOT / "templates" / "500.html").read_text()
    light_part, dark_part = page.split("@media (prefers-color-scheme: dark)")
    assert set(hexes.findall(light_part.split("</style>")[0])) <= set(light.values())
    assert set(hexes.findall(dark_part.split("</style>")[0])) <= set(dark.values())
    assert f"--accent: {light['--ts-accent']};" in light_part and '"Inter"' in page

    emails = ROOT / "apps" / "notifications" / "templates" / "notifications" / "email"
    for path in emails.glob("*.html"):
        used = set(hexes.findall(path.read_text()))
        assert used <= set(light.values()), (path.name, sorted(used - set(light.values())))
    base = (emails / "_base.html").read_text()
    assert f"background:{light['--ts-accent']};color:#ffffff" in base
    assert "font-family:Inter,-apple-system" in base and ">TIMESHEETS</p>" in base
