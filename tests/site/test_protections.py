"""Refactor R4c: the protections the readiness review found without a test of their own, the
"do not store" header (D-192) and the error log (D-195)."""

import io
import logging
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.test import Client, RequestFactory
from django.urls import get_resolver, reverse
from django.urls.resolvers import URLResolver

from apps.directory.logs import HIDDEN, TracebackFormatter
from apps.directory.models import User
from apps.directory.services import palette
from apps.directory.services.permissions import approvers_for
from apps.directory.services.uploads import MAX_BYTES, ImportRefused, read_file
from apps.reports.services.project_report.scope import report_people
from apps.timesheets.models import Timesheet
from tests.factories import UserFactory

ROOT = Path(settings.BASE_DIR)
WEEK = date(2026, 10, 11)

# The only addresses that answer someone who is not logged in (D-29): everything else sends
# them to the login page. A new page is covered by T-365 without being listed anywhere.
# (Sign-up and a new password need a one-time link from an email: T-378, T-383.)
OPEN_ADDRESSES = ("/login/", "/signup/", "/password/forgot/", "/password/new/", "/static/")
SAMPLES = {"isodate": "2026-10-11", "str": "EMP-1", "int": "1", "path": "1", "slug": "x"}


def every_address():
    """One address for every URL pattern of the app and the Admin."""

    def walk(patterns, prefix=""):
        for pattern in patterns:
            if isinstance(pattern, URLResolver):
                yield from walk(pattern.url_patterns, prefix + str(pattern.pattern))
            else:
                yield prefix + str(pattern.pattern)

    found = set()
    for route in walk(get_resolver().url_patterns):
        if route.startswith("^static/"):
            found.add("/static/css/tokens.css")
            continue
        route = re.sub(r"^admin/\^\(\?P<app_label>([a-z]+)\|[^)]*\)/\$$", r"admin/\1/", route)
        route = re.sub(r"\(\?P<url>\.\*\)\$$", "no-such-page", route)
        route = re.sub(r"<(?:(\w+):)?\w+>", lambda m: SAMPLES[m.group(1) or "str"], route)
        found.add("/" + route.lstrip("^"))
    return sorted(found)


@pytest.mark.django_db
def test_every_address_needs_a_login(client):
    """T-365: not logged in, every address of the app and the Admin answers with the way to the
    login page — GET and POST — except the login page, the pages of
    the links sent by email (sign-up, a new password) and static files."""
    addresses = every_address()
    assert (
        len(addresses) > 140 and "/payroll/" in addresses and "/admin/audit/auditlog/" in addresses
    )
    for address in addresses:
        if address.startswith(OPEN_ADDRESSES):
            continue
        for answer in (client.get(address), client.post(address)):
            assert answer.status_code == 302, address
            assert answer.url.startswith(("/login/?next=", "/admin/login/?next=")), address
    assert client.get("/admin/login/").url.startswith("/login/?next=")  # one login page (D-29)
    for address in ("/login/", "/signup/", "/password/forgot/", "/static/css/tokens.css"):
        assert client.get(address).status_code == 200


@pytest.mark.django_db
def test_forms_are_refused_without_the_csrf_token(org):
    """T-366: CSRF protection is on: a form sent without the page's token is refused (403),
    logged in or not; with the token it is accepted."""
    strict = Client(enforce_csrf_checks=True)
    assert strict.post(reverse("login"), {"username": "a", "password": "b"}).status_code == 403
    strict.force_login(UserFactory(employee=org.dev1))
    for name in ("logout", "profile", "approval_bulk"):
        assert strict.post(reverse(name)).status_code == 403
    assert strict.post(reverse("timesheet_autosave", args=[WEEK])).status_code == 403
    page = strict.get(reverse("profile"))
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode())[1]
    assert strict.post(reverse("logout"), {"csrfmiddlewaretoken": token}).status_code == 302
    assert "django.middleware.csrf.CsrfViewMiddleware" in settings.MIDDLEWARE


@pytest.mark.django_db
def test_security_headers_on_every_answer(client, org, login_as):
    """T-367: every answer says "never show me inside another site" (X-Frame-Options: DENY), "don't
    guess the file type", and keeps the address of a page from other sites — logged in or not."""
    pages = [client.get(reverse("login")), login_as(org.dev1).get(reverse("timesheets"))]
    pages.append(client.get(reverse("project_hours_csv")))
    for answer in pages:
        assert answer["X-Frame-Options"] == "DENY"
        assert answer["X-Content-Type-Options"] == "nosniff"
        assert answer["Referrer-Policy"] == "same-origin"
        assert answer["Cross-Origin-Opener-Policy"] == "same-origin"


@pytest.mark.django_db(databases=["default", "payroll"])
def test_browsers_keep_no_copy_of_a_logged_in_page(client, org, login_as):
    """T-363: every answer to a logged-in person — a page, a download, a piece of a page, the
    Admin — carries Cache-Control: no-store, for every role; static files keep their own
    caching and stay readable without a login (D-192)."""
    addresses = {
        org.dev1: ["home", "timesheets", "project_hours", "project_hours_csv", "search", "profile"],
        org.manager: ["approvals", "team", "project_budget", "project_budget_csv"],
        org.payroll: ["payroll", "payroll_registers_csv", "payroll_pending"],
        org.hr: ["admin:index", "admin:directory_employee_changelist", "styleguide"],
    }
    for person, names in addresses.items():
        for name in names:
            answer = login_as(person).get(reverse(name))
            assert answer.status_code == 200, name
            assert "no-store" in answer["Cache-Control"], name
    refused = login_as(org.dev1).get(reverse("payroll"))  # "not allowed" pages too
    assert refused.status_code == 403 and "no-store" in refused["Cache-Control"]
    static = client.get("/static/css/tokens.css")
    assert static.status_code == 200 and static["Cache-Control"] == "no-cache"
    client.logout()
    assert client.get("/static/css/tokens.css")["Cache-Control"] == "no-cache"
    order = settings.MIDDLEWARE
    assert order.index("apps.directory.middleware.NoStoreMiddleware") > order.index(
        "django.contrib.auth.middleware.AuthenticationMiddleware"
    )


@pytest.mark.django_db
def test_a_server_error_is_logged_with_its_traceback_and_no_data(org, login_as, monkeypatch):
    """T-364: with DEBUG off, a server error is written to the console with its traceback — and
    never what was sent (a password, a salary) nor the text of a database error (D-195)."""

    def broken(*args, **kwargs):
        try:
            raise IntegrityError("Failing row contains (7, 91234.56, 43.86)")
        except IntegrityError as error:
            raise RuntimeError("could not search") from error

    monkeypatch.setattr(palette, "search", broken)
    handlers = [
        h
        for name in ("django.request", "django.security", "apps")
        for h in logging.getLogger(name).handlers
        if isinstance(h.formatter, TracebackFormatter)
    ]
    assert len(handlers) == 3 and all(h.level == logging.ERROR for h in handlers)
    console = io.StringIO()
    handler = logging.getLogger("django.request").handlers[0]
    stream = handler.setStream(console)
    try:
        client = login_as(org.dev1)
        client.raise_request_exception = False
        assert not settings.DEBUG
        answer = client.get(reverse("search"), {"q": "Secret-Pass-123", "salary": "91234.56"})
    finally:
        handler.setStream(stream)
    assert answer.status_code == 500
    logged = console.getvalue()
    assert "ERROR django.request: Internal Server Error: /search/" in logged
    assert "Traceback (most recent call last):" in logged and "palette_search" in logged
    assert "RuntimeError: could not search" in logged
    assert f"caused by IntegrityError: {HIDDEN}" in logged
    for private in ("91234.56", "43.86", "Secret-Pass-123", "Failing row"):
        assert private not in logged


@pytest.mark.django_db
def test_an_employee_cannot_open_the_team_week_page(org, login_as, fixed_now):
    """T-368: the read-only "team member week" page refuses someone who manages nobody, also
    for their own week (403); their manager opens it."""
    for code in (org.dev1.employee_code, org.dev2.employee_code):
        url = reverse("team_member_week", args=[code, WEEK])
        assert login_as(org.dev1).get(url).status_code == 403
    url = reverse("team_member_week", args=[org.dev1.employee_code, WEEK])
    assert login_as(org.manager).get(url).status_code == 200


@pytest.mark.django_db
def test_nobody_is_their_own_approver(org):
    """T-369: someone without a manager is approved by the other admins, never by themselves —
    so the approver's emails never go to the person the email is about (D-11, D-175)."""
    assert approvers_for(org.ceo) == [org.hr]
    assert approvers_for(org.dev1) == [org.manager]
    org.hr.manager = None
    org.hr.save()
    assert approvers_for(org.hr) == [org.ceo]


@pytest.mark.django_db
def test_time_entries_in_the_admin_are_read_only(org):
    """T-370: the time entries shown inside a timesheet in the Admin cannot be added, changed
    or deleted, even by an HR admin (D-87)."""
    request = RequestFactory().get("/admin/timesheets/timesheet/")
    request.user = User.objects.filter(employee=org.hr).first() or UserFactory(employee=org.hr)
    inlines = admin.site._registry[Timesheet].get_inline_instances(request)
    assert [type(inline).__name__ for inline in inlines] == ["TimeEntryInline"]
    for inline in inlines:
        assert inline.has_view_permission(request)
        assert not inline.has_add_permission(request, None)
        assert not inline.has_change_permission(request, None)
        assert not inline.has_delete_permission(request, None)


@pytest.mark.django_db
def test_someone_who_manages_nobody_is_alone_in_their_report(org):
    """T-371: Project hours for someone who manages nobody holds that person only, whatever
    scope or manager is asked for; a manager asking for someone else's group is refused."""
    managers = {e.pk: e.manager_id for e in vars(org).values()}
    for scope in ("tree", "direct", "manager"):
        asked = SimpleNamespace(scope=scope, manager=org.director)
        assert report_people(org.dev1, asked, managers, False) == {org.dev1.pk}
    with pytest.raises(PermissionDenied):
        report_people(
            org.manager, SimpleNamespace(scope="manager", manager=org.ops_manager), managers, False
        )


def test_the_employee_import_refuses_a_big_or_unreadable_file():
    """T-372: an import refuses a file over 1 MB and one that is not UTF-8, each with a plain
    message; a small UTF-8 file is read (D-92)."""

    def problems(content):
        try:
            read_file("people.csv", content, ("employee_code", "email"))
        except ImportRefused as refused:
            return refused.errors
        return []

    assert problems(b"x" * (MAX_BYTES + 1)) == ["The file is larger than 1 MB."]
    assert problems("née".encode("latin-1")) == ["Save the file as CSV UTF-8 and try again."]
    assert problems(b"employee_code,email\n") == []


@pytest.mark.django_db
def test_an_expired_or_altered_pay_import_preview_imports_nothing(org, login_as):
    """T-373: confirming a Pay import whose preview has expired or was altered imports nothing
    and asks for the file again (D-166)."""
    client = login_as(org.hr)
    url = reverse("admin:directory_employee_pay_import")
    answer = client.post(
        url, {"confirm": "1", "payload": "not-what-the-preview-signed"}, follow=True
    )
    assert answer.redirect_chain[-1][0] == reverse("admin:data_upload", args=["pay"])  # D-228
    assert "The preview expired; upload the file again." in answer.content.decode()
    from apps.compensation.models import PayRecord

    assert not PayRecord.objects.exists()


def test_browser_tests_wait_until_a_page_is_ready():
    """T-357: every browser test gets its pages from conftest.new_context, whose pages cannot be
    clicked before js/app.js has marked them ready (first load, every page change, Back); no
    browser test opens a context of its own, or logs in except through conftest, which waits
    until the page after the login is ready (D-191)."""
    conftest = (ROOT / "tests/e2e/conftest.py").read_text()
    assert "context.add_init_script(WAIT_UNTIL_READY)" in conftest
    assert "html:not([data-ts-ready]) body { pointer-events: none !important; }" in conftest
    for file in sorted((ROOT / "tests/e2e").glob("*.py")):
        text = file.read_text()
        allowed = 1 if file.name == "conftest.py" else 0
        assert text.count("browser.new_context(") == allowed, file.name
        assert "time.sleep(" not in text, file.name
        # A login loads a whole new page: only conftest.log_in_here waits for it properly.
        assert text.count('name="Log in").click(') == allowed, file.name
        assert "wait_for_load_state(" not in text, file.name  # can be answered by the old page
    script = (ROOT / "static/js/app.js").read_text()
    assert script.count("pageReady();") >= 6  # first load, swap, Back / Forward, "this page stays"
    assert script.count('root.removeAttribute("data-ts-ready")') == 2  # leaving, by link or Back
    assert "data-ts-ready" not in (ROOT / "static/css/theme.css").read_text()  # no style uses it
