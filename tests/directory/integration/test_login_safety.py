"""Idle time-out, longest login and the lockout rules (Change 16, D-200, D-201)."""

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import time_machine
from axes.models import AccessAttempt
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.services import client_address as addresses
from apps.directory.services import lockout
from tests.factories import TEST_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))
ASK = "/session/"


@pytest.fixture(autouse=True)
def clock(settings):
    settings.SESSION_IDLE_MINUTES, settings.SESSION_MAX_HOURS = 30, 12
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


def log_in(client, person, password=TEST_PASSWORD, **extra):
    data = {"username": person.email, "password": password}
    return client.post(reverse("login"), data, **extra).status_code


def wrong(client, person, times, **extra):
    return [log_in(client, person, f"Wrong-Password-{n}", **extra) for n in range(times)][-1]


# --- the end of a login -----------------------------------------------------------------------


def test_the_usual_times_are_the_defaults():
    """Helper check: 30 minutes, 12 hours, 7 days and an hour are what the settings start with."""
    base = (Path(__file__).parents[3] / "config/settings/base.py").read_text()
    for name, default in (
        ("SESSION_IDLE_MINUTES", 30), ("SESSION_MAX_HOURS", 12), ("INVITATION_DAYS", 7),
        ("PASSWORD_RESET_MINUTES", 60), ("TRUSTED_PROXY_COUNT", 0),
    ):  # fmt: skip
        assert f'{name} = env.int("{name}", default={default})' in base


def test_a_login_ends_after_30_minutes_without_activity(org, login_as, clock):
    """T-384: 30 minutes after the last request the person is logged out — a page leads to the
    login page and back, which says why; any page before that keeps the login alive; the
    time is a setting (D-200)."""
    client = login_as(org.dev1)
    assert client.get("/timesheets/").status_code == 200
    for minutes in (29, 58, 87):
        clock.move_to(NOW + timedelta(minutes=minutes))
        assert client.get("/timesheets/").status_code == 200
    clock.move_to(NOW + timedelta(minutes=87 + 30))
    answer = client.get("/timesheets/")
    assert answer.status_code == 302 and answer.url == "/login/?next=/timesheets/"
    assert "_auth_user_id" not in client.session
    page = client.get(answer.url).content.decode()
    assert "You were logged out after 30 minutes without activity." in page
    user = get_user_model().objects.get(employee=org.dev1)
    assert client.post(answer.url, {"username": user.email, "password": TEST_PASSWORD}).url == (
        "/timesheets/"
    )
    assert "ts_ended" not in {k for k, v in client.cookies.items() if v.value}


def test_a_login_lasts_at_most_12_hours(org, login_as, clock, settings):
    """T-385: 12 hours after logging in the login ends, however active the person was; saving
    is refused then, not half done (D-200)."""
    client = login_as(org.dev1)
    client.get("/")
    for minutes in range(20, 12 * 60, 20):
        clock.move_to(NOW + timedelta(minutes=minutes))
        assert client.get("/timesheets/").status_code == 200, minutes
    clock.move_to(NOW + timedelta(hours=12))
    answer = client.post(reverse("timesheet_autosave", args=[date(2026, 10, 18)]))
    assert answer.status_code == 302 and answer.url.startswith("/login/")
    assert "at most 12 hours" in client.get("/login/").content.decode()
    settings.SESSION_IDLE_MINUTES = 5
    other = login_as(org.dev2)
    other.get("/")
    clock.move_to(NOW + timedelta(hours=12, minutes=5))
    assert other.get("/").status_code == 302


def test_what_counts_as_activity(org, login_as, clock):
    """T-386: asking how long is left, and what a page sends by itself before the login ends,
    don't keep the login alive; telling the server that the person is active does (D-200)."""
    client = login_as(org.dev1)
    assert client.get(ASK).json() == {"idle": 1800, "limit": 43200, "warn": 120}
    clock.move_to(NOW + timedelta(minutes=20))
    assert client.get(ASK).json()["idle"] == 600
    assert client.get("/timesheets/", headers={"X-Not-Activity": "1"}).status_code == 200
    assert client.get(ASK).json()["idle"] == 600
    assert client.post(ASK).json() == {"idle": 1800, "limit": 43200 - 1200, "warn": 120}
    clock.move_to(NOW + timedelta(minutes=50))
    assert client.get(ASK).status_code == 302
    assert client.put(ASK).status_code == 302


# --- too many wrong passwords -------------------------------------------------------------------


def test_wrong_passwords_lock_the_account_only_where_they_were_typed(org):
    """T-387: 5 wrong passwords for one account from one network address lock it there, the right
    password included; the person still gets in from another address (D-201)."""
    UserFactory(employee=org.dev1)
    UserFactory(employee=org.dev2)
    attacker = {"REMOTE_ADDR": "10.0.0.66"}
    assert wrong(Client(), org.dev1, 4, **attacker) == 200
    assert wrong(Client(), org.dev1, 1, **attacker) == 429
    assert log_in(Client(), org.dev1, **attacker) == 429
    assert log_in(Client(), org.dev2, **attacker) == 302  # another account from there
    assert log_in(Client(), org.dev1, REMOTE_ADDR="10.0.0.7") == 302


def test_a_colleague_cannot_lock_out_a_known_browser(org, clock):
    """T-388: a browser that logged in to the account before is judged by its own wrong passwords
    only: a colleague at the same network address can't lock its owner out, and neither can a
    round of guessing that locks the whole address or account; its own 5 lock it; the mark
    is per account, can't be made up, and lasts 90 days (D-201)."""
    UserFactory(employee=org.dev1)
    UserFactory(employee=org.dev2)
    office = {"REMOTE_ADDR": "203.0.113.5"}
    mine = Client()
    assert log_in(mine, org.dev1, **office) == 302
    mine.post(reverse("logout"))
    assert wrong(Client(), org.dev1, 5, **office) == 429
    assert log_in(Client(), org.dev1, **office) == 429  # a browser nobody knows
    assert log_in(mine, org.dev1, **office) == 302
    mine.post(reverse("logout"))
    for n in range(60):
        AccessAttempt.objects.create(
            username=org.dev1.email, ip_address=f"198.51.100.{n}", user_agent="x",
            failures_since_start=4, attempt_time=NOW,
        )  # fmt: skip
    assert log_in(mine, org.dev1, **office) == 302
    mine.post(reverse("logout"))

    colleague = Client()  # known for dev2, not for dev1
    assert log_in(colleague, org.dev2, **office) == 302
    colleague.post(reverse("logout"))
    assert log_in(colleague, org.dev1, **office) == 429
    forged = Client()
    forged.cookies[lockout.COOKIE] = mine.cookies[lockout.COOKIE].value[:-2] + "xx"
    assert log_in(forged, org.dev1, **office) == 429

    assert wrong(mine, org.dev1, 5, **office) == 429
    assert log_in(mine, org.dev1, **office) == 429
    clock.move_to(NOW + timedelta(minutes=15, seconds=1))
    assert log_in(mine, org.dev1, **office) == 302


def test_guessing_across_accounts_locks_the_address(org, settings):
    """T-389: LOCKOUT_ADDRESS_LIMIT wrong passwords from one address, over any accounts, lock the
    address; a successful login from there doesn't wipe them out; LOCKOUT_ACCOUNT_LIMIT wrong
    passwords for one account from many addresses lock it for unknown browsers everywhere;
    a browser can't escape the count by its name (D-201)."""
    settings.LOCKOUT_ADDRESS_LIMIT, settings.LOCKOUT_ACCOUNT_LIMIT = 8, 12
    for person in (org.dev1, org.dev2, org.manager, org.ops1):
        UserFactory(employee=person)
    there = {"REMOTE_ADDR": "10.0.0.66"}
    wrong(Client(), org.dev1, 3, **there)
    wrong(Client(), org.dev2, 3, **there)
    assert log_in(Client(), org.manager, **there) == 302  # the guesser's own account
    disguised = {**there, "HTTP_USER_AGENT": "Known Browser 123"}
    assert wrong(Client(), org.ops1, 2, **disguised) == 429
    assert log_in(Client(), org.manager, **there) == 429
    assert log_in(Client(), org.manager, REMOTE_ADDR="10.0.0.7") == 302

    for n in range(1, 4):  # dev1 has 3 from above
        wrong(Client(), org.dev1, 3, REMOTE_ADDR=f"10.0.1.{n}")
    assert log_in(Client(), org.dev1, REMOTE_ADDR="10.0.9.9") == 429
    assert log_in(Client(), org.dev2, REMOTE_ADDR="10.0.9.9") == 302


def test_the_real_address_behind_a_proxy(settings, monkeypatch):
    """T-390: without a trusted proxy the X-Forwarded-For header is ignored (and reported once);
    with one or two, the address our own proxy saw counts, never what the client wrote further
    left; an IPv6 address counts as its /64 network (D-201)."""

    def address(forwarded=None, direct="10.1.1.1"):
        extra = {"HTTP_X_FORWARDED_FOR": forwarded} if forwarded else {}
        return addresses.client_address(RequestFactory().get("/", REMOTE_ADDR=direct, **extra))

    reported = []
    monkeypatch.setattr(addresses, "_warned", False)
    monkeypatch.setattr(addresses.logger, "error", lambda text: reported.append(text))
    assert address() == "10.1.1.1" and reported == []
    assert address("1.2.3.4") == address("5.6.7.8") == "10.1.1.1" and len(reported) == 1
    settings.TRUSTED_PROXY_COUNT = 1
    assert address("6.6.6.6, 1.2.3.4") == "1.2.3.4"
    assert address("not an address") == "10.1.1.1" and address() == "10.1.1.1"
    settings.TRUSTED_PROXY_COUNT = 2
    assert address("6.6.6.6, 1.2.3.4, 10.0.0.9") == "1.2.3.4"
    assert address("10.0.0.9") == "10.1.1.1"  # it didn't pass both
    assert address(direct="2001:db8:1:2:aaaa::1") == address(direct="2001:db8:1:2:bbbb::9")
    assert address(direct="::ffff:10.0.0.4") == "10.0.0.4" and address(direct="") == "0.0.0.0"


def test_hr_clears_a_lockout(org, login_as):
    """T-391: HR clears a lockout on the person's Admin page or in the list of failed attempts,
    audited; nobody else can; the unaudited clean-up that came with the package is gone (D-201)."""
    UserFactory(employee=org.dev1)
    wrong(Client(), org.dev1, 5)
    url = reverse("admin:directory_employee_clear_lockout", args=[org.dev1.pk])
    page = reverse("admin:directory_employee_change", args=[org.dev1.pk])
    for person in (org.dev2, org.manager, org.payroll):
        assert login_as(person).post(url).status_code == 403
    hr = login_as(org.hr)
    hr.get(url)
    assert log_in(Client(), org.dev1) == 429
    assert 'id="clear-lockout"' in hr.get(page).content.decode()
    assert "was cleared" in hr.post(url, follow=True).content.decode()
    assert log_in(Client(), org.dev1) == 302
    assert 'id="clear-lockout"' not in hr.get(page).content.decode()
    assert "Nothing to clear" in hr.post(url, follow=True).content.decode()
    row = AuditLog.objects.get(entity_type="Lockout")
    assert (row.actor, row.entity_id) == (org.hr, org.dev1.email)

    wrong(Client(), org.dev1, 5)
    records = reverse("admin:axes_accessattempt_changelist")
    html = hr.get(records).content.decode()
    assert "Clear selected lockouts" in html and "Clean up expired" not in html
    for name in ("accesslog", "accessfailurelog"):  # records of logins: nothing to clear
        page = hr.get(reverse(f"admin:axes_{name}_changelist")).content.decode()
        assert "clear_lockouts" not in page
    chosen = AccessAttempt.objects.values_list("pk", flat=True)
    data = {"action": "clear_lockouts", "_selected_action": list(chosen)}
    assert "Cleared 1 record(s)" in hr.post(records, data, follow=True).content.decode()
    assert log_in(Client(), org.dev1) == 302
    assert AuditLog.objects.filter(entity_type="Lockout").count() == 2
