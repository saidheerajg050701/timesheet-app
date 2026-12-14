"""Shared fixtures (B.11): fixed clock and directory people. More arrive in later phases."""

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.conf import settings
from django.db import connections

from apps.directory.models import User
from apps.directory.services import db_logins
from tests.factories import (
    EmployeeFactory,
    ProjectFactory,
    TeamFactory,
    TimeEntryFactory,
    TimesheetFactory,
    UserFactory,
    act_as_app_login,
)


def pytest_collection_modifyitems(items):
    """Every database test may use both databases, as the app does: pay is in the payroll
    database since Change 17 (D-207), so even a "main" rule can read it."""
    for item in items:
        marker = item.get_closest_marker("django_db")
        if marker is None and "db" not in getattr(item, "fixturenames", ()):
            continue
        kwargs = dict(marker.kwargs) if marker else {}
        if kwargs.get("databases") is None:
            kwargs["databases"] = ["default", "payroll"]
            item.add_marker(
                pytest.mark.django_db(*(marker.args if marker else ()), **kwargs), append=False
            )


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """On PostgreSQL the test databases' tables are left alone by PostgreSQL's background
    housekeeping (autovacuum).

    A test writes its rows and reads them back at once, usually inside one transaction that is
    rolled back. If the housekeeping passes by in that moment it records "this table is empty"
    (it can't see rows of an unfinished transaction), PostgreSQL then plans the test's next
    queries for an empty table, and a report over a seeded company takes minutes instead of
    milliseconds — seen as a test that hangs, or a browser test that times out, once in a
    while. Real databases need the housekeeping and keep it: this is for test databases only."""
    from django.db import connections

    with django_db_blocker.unblock():
        for alias in connections:
            connection = connections[alias]
            with connection.cursor() as cursor:
                for table in connection.introspection.table_names(cursor):
                    name = connection.ops.quote_name(table)
                    cursor.execute(f"ALTER TABLE {name} SET (autovacuum_enabled = false)")


@pytest.fixture(autouse=True)
def app_login(request):
    """Every unit and integration test works with the APP login's rights (Change 17, D-208).

    The test databases are made by the owners, who build the tables; inside each test's own
    transaction the connection then acts as the app login (SET LOCAL ROLE), so a rule that
    needed more than reading and writing rows — or that changed an audit row — fails its test.
    Browser tests (whole transactions, tables emptied between tests) keep the owner."""
    if not {"_django_db_helper", "db"} & set(request.fixturenames) and not (
        request.node.get_closest_marker("django_db")
    ):
        return
    request.getfixturevalue("_django_db_helper")
    for alias in connections:
        connection = connections[alias]
        if connection.in_atomic_block and db_logins.separate_logins(alias):
            act_as_app_login(alias)


@pytest.fixture(autouse=True)
def pay_period_anchor(settings):
    """Every test uses the Sunday anchor, whatever .env says (D-113)."""
    settings.PAY_PERIOD_ANCHOR = date(2026, 1, 4)
    return settings.PAY_PERIOD_ANCHOR


@pytest.fixture
def company_tz():
    return ZoneInfo(settings.COMPANY_TZ)


@pytest.fixture
def fixed_now(company_tz):
    """Freeze the clock at Wednesday 2026-10-21 10:00 company time."""
    now = datetime(2026, 10, 21, 10, 0, tzinfo=company_tz)
    with time_machine.travel(now, tick=False):
        yield now


@pytest.fixture
def employee(db):
    return EmployeeFactory()


@pytest.fixture
def admin_employee(db):
    return EmployeeFactory(is_admin=True)


@pytest.fixture
def user(db):
    return UserFactory()


@pytest.fixture
def demo_password(settings):
    settings.DEMO_PASSWORD = "Demo-Password-2026!"
    return settings.DEMO_PASSWORD


@pytest.fixture
def admin_client(client, db):
    """A logged-in directory admin (is_staff/is_superuser come from is_admin, D-13)."""
    admin = UserFactory(employee__is_admin=True)
    client.force_login(admin)
    return client


@pytest.fixture
def org(db):
    """A small company mirroring the core demo roles (B.7).

    ceo (admin) → hr (admin), director → manager → dev1, dev2; ceo → ops_manager → ops1;
    ceo → finance (payroll + manager) → payroll (payroll only).
    """

    # Fixed names: random ones depend on test order and can collide with searches ("Kim").
    names = {
        "CEO": ("Asha", "Rao"),
        "HR": ("Hana", "Reed"),
        "DIRECTOR": ("Mark", "Lee"),
        "MANAGER": ("Priya", "Shah"),
        "DEV1": ("John", "Kim"),
        "DEV2": ("Sara", "Ng"),
        "OPSMGR": ("Omar", "Diaz"),
        "OPS1": ("Lena", "Park"),
        "FINANCE": ("Fay", "Moss"),
        "PAYROLL": ("Paul", "Ames"),
    }

    def person(code, manager=None, **extra):
        first, last = names[code]
        extra = {"first_name": first, "last_name": last, **extra}
        return EmployeeFactory(
            employee_code=code, email=f"{code.lower()}@yourcompany.com", manager=manager, **extra
        )

    platform = TeamFactory(name="Platform", department="Technology")
    ceo = person("CEO", is_admin=True, job_title="CEO")
    hr = person("HR", ceo, is_admin=True, job_title="HR Manager")
    director = person("DIRECTOR", ceo, job_title="Engineering Director")
    manager = person("MANAGER", director, job_title="Engineering Manager", team=platform)
    dev1 = person("DEV1", manager, team=platform)
    dev2 = person("DEV2", manager, team=platform)
    ops_manager = person("OPSMGR", ceo, job_title="Operations Manager")
    ops1 = person("OPS1", ops_manager, job_title="Operations Analyst")
    finance = person("FINANCE", ceo, is_payroll=True, job_title="Finance Manager")
    payroll = person("PAYROLL", finance, is_payroll=True, job_title="Payroll Specialist")
    return SimpleNamespace(
        ceo=ceo,
        hr=hr,
        director=director,
        manager=manager,
        dev1=dev1,
        dev2=dev2,
        ops_manager=ops_manager,
        ops1=ops1,
        finance=finance,
        payroll=payroll,
    )


@pytest.fixture
def login_as(client):
    """Log the client in as an employee, creating their account if needed."""

    def _login(employee):
        user = User.objects.filter(employee=employee).first() or UserFactory(employee=employee)
        client.force_login(user)
        return client

    return _login


@pytest.fixture
def project(db):
    return ProjectFactory(code="I-001", name="Customer Portal")


@pytest.fixture
def draft_sheet_week_of_oct_18(db):
    """A DRAFT timesheet for the week of Sunday 2026-10-18 (deadline Sat 24 Oct 12:00)."""
    return TimesheetFactory(week_start=date(2026, 10, 18))


@pytest.fixture
def make_week(project, fixed_now):
    """A week (its Sunday) with full 09:00–17:00 days Mon–Fri (40 h, no flags) unless told
    otherwise; `days` counts working days from Monday (D-114)."""

    def make(employee, week, status="SUBMITTED", days=5, end=time(17), **extra):
        on_time = datetime(2026, 10, 2, 16, 0, tzinfo=ZoneInfo("America/Chicago"))
        extra.setdefault("submitted_at", on_time if status != "DRAFT" else None)
        sheet = TimesheetFactory(employee=employee, week_start=week, status=status, **extra)
        minutes = (end.hour - 9) * 60
        for offset in range(days):
            TimeEntryFactory(
                timesheet=sheet,
                work_date=week + timedelta(days=1 + offset),  # Monday is the week's 2nd day
                project=project,
                end_time=end,
                minutes=minutes,
            )
        return sheet

    return make


@pytest.fixture
def approve_everyone(django_capture_on_commit_callbacks):
    """Approve everyone still pending in a period, as their manager (an admin for no-manager
    staff), the Change 9 way: weeks they never submitted are approved with what is entered —
    usually nothing, 0.00. A register is READY only once everyone is approved (D-142)."""
    from apps.directory.models import Employee
    from apps.timesheets.models import PeriodApproval
    from apps.timesheets.services.approvals import approve_period, company_period_rows

    def _approve(period_start, now):
        for row in company_period_rows(period_start, now):
            if row.status == PeriodApproval.Status.APPROVED:
                continue
            person = row.employee
            admins = Employee.objects.filter(is_admin=True).exclude(pk=person.pk)
            approver = person.manager or admins.order_by("employee_code").first()
            with django_capture_on_commit_callbacks(execute=True):
                approve_period(approver, person, period_start, now=now, confirm_unsubmitted=True)

    return _approve


@pytest.fixture
def mail_on(settings, mailoutbox):
    """Email notifications on for this test (Change 13, D-175); off everywhere else
    (config/settings/test.py). Returns Django's in-memory mailbox — nothing is really sent."""
    settings.NOTIFICATIONS_ENABLED = True
    return mailoutbox
