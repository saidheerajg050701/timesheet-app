import re
from datetime import date
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse

from apps.payroll.models import PayrollWeek
from apps.timesheets.models import ChangeRequest, PeriodApproval, Timesheet
from apps.timesheets.templatetags.timesheet_tags import TONES, status_label, status_tone

THEME = Path(settings.BASE_DIR) / "static" / "css" / "theme.css"
TOKENS = Path(settings.BASE_DIR) / "static" / "css" / "tokens.css"
TEMPLATES = Path(settings.BASE_DIR) / "templates"
DARK = '[data-bs-theme="dark"] {'


def tokens(theme="light"):
    """{name: value} for every --ts-* custom property of one theme in css/tokens.css (D-176).
    Dark only re-defines what differs, so it starts from the light values."""
    css = TOKENS.read_text()
    light = dict(re.findall(r"(--ts-[\w-]+):\s*([^;]+);", css[: css.index(DARK)]))
    if theme == "light":
        return light
    return {**light, **dict(re.findall(r"(--ts-[\w-]+):\s*([^;]+);", css[css.index(DARK) :]))}


def luminance(hex_colour):
    channels = [int(hex_colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first, second):
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.django_db
def test_theme_stylesheet_is_loaded_and_served(settings, user):
    """T-157: every page links css/tokens.css and css/theme.css after Bootstrap; both are
    served with DEBUG off."""
    settings.DEBUG = False
    browser = Client()
    login_page = browser.get(reverse("login")).content.decode()
    browser.force_login(user)
    for html in (login_page, browser.get(reverse("home")).content.decode()):
        bootstrap = html.index("/static/vendor/bootstrap/bootstrap.min.css")
        tokens_link = html.index('href="/static/css/tokens.css"')
        assert html.index('href="/static/css/theme.css"') > tokens_link > bootstrap
    for name, marker in (("tokens", b"--ts-accent:"), ("theme", b"var(--ts-accent)")):
        css = Client().get(f"/static/css/{name}.css")
        assert css.status_code == 200 and css["Content-Type"].startswith("text/css")
        assert marker in b"".join(css.streaming_content)


@pytest.mark.django_db
@pytest.mark.parametrize("debug", [False, True])
def test_static_files_are_revalidated_on_every_page_load(settings, debug):
    """T-201: CSS/JS answer with Cache-Control: no-cache, and 304 while unchanged (D-131)."""
    settings.DEBUG = debug
    browser = Client()  # anonymous: the login page needs them too
    for path in (
        "/static/timesheets/grid.js",
        "/static/css/theme.css",
        "/static/vendor/htmx/htmx.min.js",
    ):
        first = browser.get(path)
        assert first.status_code == 200 and first["Cache-Control"] == "no-cache", path
        again = browser.get(path, headers={"If-Modified-Since": first["Last-Modified"]})
        assert again.status_code == 304 and again["Cache-Control"] == "no-cache", path
    assert browser.get("/static/js/nope.js").status_code == 404


@pytest.mark.django_db
def test_one_status_badge_component(org, login_as, make_week, fixed_now):
    """T-158: every status and flag has a tone with CSS; pages use only the shared component."""
    codes = {
        *Timesheet.Status.values,
        *PeriodApproval.Status.values,
        *ChangeRequest.Status.values,
        *PayrollWeek.Status.values,
        "NOT_STARTED", "OUTSIDE_EMPLOYMENT", "IN_PROGRESS",
        "LATE", "MISSED", "OVERTIME", "MISSING", "CHANGE_REQUESTED", "READ_ONLY",
    }  # fmt: skip
    css = THEME.read_text()
    for code in codes:
        assert code in TONES, code
        assert f".tone-{status_tone(code)} {{" in css, code
        assert status_label(code) and status_label(code) == status_label(code).strip()
    assert (status_label("IN_PROGRESS"), status_label("PAID")) == ("In progress", "Paid")

    legacy = [
        str(path.relative_to(TEMPLATES))
        for path in TEMPLATES.rglob("*.html")
        if "admin" not in path.parts and re.search(r"text-bg-|\|status_badge\b", path.read_text())
    ]
    assert legacy == []

    make_week(org.dev1, date(2026, 10, 11))
    html = login_as(org.dev1).get(reverse("timesheet_week", args=[date(2026, 10, 11)]))
    page = html.content.decode()
    assert 'class="badge status-badge tone-submitted" id="week-status">Submitted<' in page


def test_theme_contrast_meets_wcag_aa():
    """T-159: badge tones, body and muted text, and the accent button reach 4.5:1 (WCAG AA)."""
    t = tokens()
    tones = {name[len("--ts-tone-") : -3] for name in t if name.startswith("--ts-tone-")}
    assert tones == {
        "neutral",
        "draft",
        "submitted",
        "approved",
        "danger",
        "reopened",
        "warning",
        "info",
    }
    pairs = [(t[f"--ts-tone-{tone}-fg"], t[f"--ts-tone-{tone}-bg"]) for tone in tones]
    pairs += [
        (t["--ts-text"], t["--ts-bg"]),
        (t["--ts-text-muted"], t["--ts-bg"]),
        (t["--ts-text-muted"], t["--ts-surface"]),
        ("#ffffff", t["--ts-accent"]),
        ("#ffffff", t["--ts-success"]),
        (t["--ts-accent-soft-text"], t["--ts-accent-soft"]),  # active menu item
        (t["--ts-danger-text"], t["--ts-surface"]),
    ]
    for fg, bg in pairs:
        assert contrast(fg, bg) >= 4.5, (fg, bg, round(contrast(fg, bg), 2))
