"""Two PostgreSQL databases (Refactor R4b, D-188; PostgreSQL only since Change 17, D-206): which
databases the settings choose, and the rules PostgreSQL needs stated outright."""

import os
import subprocess
import sys
import threading
import time
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import environ
import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import connections, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory import checks
from apps.directory.models import Employee
from apps.directory.services.palette import people
from apps.payroll.services import locks
from apps.payroll.services.register.actions import mark_paid
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services import approvals
from apps.timesheets.services.weeks import entry_rows
from config.settings.databases import example_addresses, two_databases
from tests.factories import EmployeeFactory, TimeEntryFactory, TimesheetFactory
from tests.forms import form, work

BOTH = pytest.mark.django_db(databases=["default", "payroll"])


class FakePostgres:
    """Stands in for a PostgreSQL connection: it records the SQL it is asked and answers one
    row."""

    vendor = "postgresql"

    def __init__(self, answer=None):
        self.answer, self.asked = answer, []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.asked.append(sql if params is None else (sql, params))

    def fetchone(self):
        return (self.answer,)


WEEK = date(2026, 10, 18)
MONDAY = WEEK + timedelta(days=1)
ADDRESSES = (
    "DATABASE_URL",
    "PAYROLL_DATABASE_URL",
    "DATABASE_OWNER_URL",
    "PAYROLL_DATABASE_OWNER_URL",
)


def test_settings_choose_the_two_databases(monkeypatch):
    """T-344: always two PostgreSQL databases (D-206). With no address set, docker.env.example's
    two databases in the Docker `db` container on 127.0.0.1:TIMESHEET_DB_PORT (5433), opened
    with the app logins, and with the owners for migrations; with addresses, the databases they
    name. Only one address of a pair, the same database twice, an address that isn't PostgreSQL
    or an unknown login refuse to start; without owner addresses the app logins build the
    tables, too (warning W004, D-208). The router is unchanged and .env.example offers the four
    lines commented out."""
    env = environ.Env()
    for name in (*ADDRESSES, "TIMESHEET_DB_PORT", "TIMESHEET_DB_LOGIN"):
        monkeypatch.delenv(name, raising=False)
    local, app_users, owners, from_example = two_databases(env)
    assert from_example and set(local) == {"default", "payroll"}
    for database in local.values():
        assert database["ENGINE"] == "django.db.backends.postgresql"
        assert (database["HOST"], int(database["PORT"])) == ("127.0.0.1", 5433)
    assert app_users == {"default": "timesheet_app", "payroll": "timesheet_payroll_app"}
    assert owners == {"default": "timesheet_owner", "payroll": "timesheet_payroll_owner"}
    assert two_databases(env, login="owner")[0]["payroll"]["USER"] == "timesheet_payroll_owner"
    monkeypatch.setenv("TIMESHEET_DB_PORT", "5434")
    assert int(two_databases(env)[0]["default"]["PORT"]) == 5434
    docker = dict(
        line.split("=", 1)
        for line in (Path(settings.BASE_DIR) / "docker.env.example").read_text().splitlines()
        if line[:1].isupper()
    )
    for name, address in example_addresses(5432).items():  # the same logins as in Docker
        assert docker[name] == address.replace("@127.0.0.1:5432/", "@db:5432/"), name

    main = "postgres://someone:made-up@db.example:5432/timesheet"
    monkeypatch.setenv("DATABASE_URL", main)
    with pytest.raises(ImproperlyConfigured, match="both DATABASE_URL and PAYROLL_DATABASE_URL"):
        two_databases(env)
    monkeypatch.setenv("PAYROLL_DATABASE_URL", main)
    with pytest.raises(ImproperlyConfigured, match="same database"):
        two_databases(env)
    monkeypatch.setenv("PAYROLL_DATABASE_URL", main.replace("someone", "other") + "_payroll")
    servers, app_users, owners, from_example = two_databases(env)
    assert not from_example and owners == app_users == {"default": "someone", "payroll": "other"}
    assert (servers["default"]["NAME"], servers["payroll"]["NAME"]) == (
        "timesheet",
        "timesheet_payroll",
    )
    assert servers["default"]["HOST"] == servers["payroll"]["HOST"] == "db.example"
    monkeypatch.setenv("DATABASE_OWNER_URL", main.replace("someone", "builder"))
    with pytest.raises(ImproperlyConfigured, match="both DATABASE_OWNER_URL"):
        two_databases(env)
    monkeypatch.setenv("PAYROLL_DATABASE_OWNER_URL", main.replace("someone", "pb") + "_payroll")
    servers, app_users, owners, _ = two_databases(env, login="owner")
    assert (
        owners == {"default": "builder", "payroll": "pb"}
        and servers["default"]["USER"] == "builder"
    )
    assert two_databases(env)[0]["default"]["USER"] == "someone"
    monkeypatch.setenv("TIMESHEET_DB_LOGIN", "root")
    with pytest.raises(ImproperlyConfigured, match="TIMESHEET_DB_LOGIN"):
        two_databases(env)
    monkeypatch.delenv("TIMESHEET_DB_LOGIN")
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/db.sqlite3")
    with pytest.raises(ImproperlyConfigured, match="PostgreSQL address"):
        two_databases(env)

    assert set(settings.DATABASES) == {"default", "payroll"}
    assert {connections[alias].vendor for alias in settings.DATABASES} == {"postgresql"}
    assert settings.DATABASE_ROUTERS == ["apps.payroll.routers.PayrollRouter"]
    example = (Path(settings.BASE_DIR) / ".env.example").read_text()
    for name in ADDRESSES:
        assert f"\n# {name}=postgres://" in example and f"\n{name}=" not in example, name


@pytest.mark.django_db
def test_audit_rows_hold_long_emails_and_team_names(tmp_path):
    """T-345: the audit log's entity id holds an email of 254 characters and a team name of
    100, which PostgreSQL refused while the column was 40 wide; the CSV import reports a value
    longer than its column as a line error and imports nothing, on every database (D-188)."""
    assert AuditLog._meta.get_field("entity_id").max_length == 254
    email = f"{'a' * 238}@yourcompany.com"
    assert len(email) == 254
    row = record(AuditLog.Action.UPDATE, "User", email, system_actor="test")
    assert AuditLog.objects.get(pk=row.pk).entity_id == email

    header = (
        "employee_code,email,first_name,last_name,job_title,team,department,manager_code,"
        "location,hire_date,is_admin,is_payroll,status"
    )
    team = "T" * 100
    good = (
        f"E-1,boss@yourcompany.com,Big,Boss,CEO,{team},Executive,,Dallas,"
        "2019-01-07,true,false,ACTIVE"
    )
    path = tmp_path / "people.csv"
    path.write_text(f"{header}\n{good}\n", encoding="utf-8")
    call_command("import_employees", str(path), stdout=StringIO(), stderr=StringIO())
    assert AuditLog.objects.get(entity_type="Team").entity_id == team  # 100 characters: kept

    too_long = (
        f"E-2,dev@yourcompany.com,{'F' * 61},One,{'J' * 101},{'T' * 101},Technology,E-1,"
        f"{'L' * 101},2024-02-01,false,false,ACTIVE"
    )
    path.write_text(f"{header}\n{good}\n{too_long}\n", encoding="utf-8")
    errors = StringIO()
    with pytest.raises(Exception) as refused:  # noqa: B017, PT011 — CommandError, checked below
        call_command("import_employees", str(path), stdout=StringIO(), stderr=errors)
    told = f"{refused.value}\n{errors.getvalue()}"
    for column, limit in (("first_name", 60), ("job_title", 100), ("team", 100), ("location", 100)):
        assert f"Line 3: {column} is longer than {limit} characters." in told, column
    assert not Employee.objects.filter(employee_code="E-2").exists()


@BOTH
def test_lists_come_out_in_the_same_order_on_every_database(org, project, fixed_now):
    """T-346: a day's rows without a start time (leave) come before the timed ones — stated
    outright because PostgreSQL would put them last; people with the same name keep one order
    (a unique last key); and both databases sort text by its characters' codes ("C" order),
    capitals before small letters, as Python does (D-188)."""
    sheet = TimesheetFactory(employee=org.dev1, week_start=WEEK)
    timed = TimeEntryFactory(timesheet=sheet, work_date=MONDAY, project=project)
    off = TimeEntryFactory(
        timesheet=sheet,
        work_date=MONDAY,
        category="PTO",
        project=None,
        task=None,
        start_time=None,
        end_time=None,
        minutes=240,
    )
    assert timed.pk < off.pk  # the leave row was written last, and still comes first
    assert [row.category for row in entry_rows(sheet)] == ["PTO", "PROJECT"]
    ordered = TimeEntry.objects.order_by("work_date", TimeEntry.BY_START_TIME, "pk")
    assert list(ordered) == [off, timed]

    twins = [
        EmployeeFactory(first_name="Alex", last_name="Twin", manager=org.manager) for _ in range(3)
    ]
    found = people(org.manager, ["twin"], fixed_now)
    assert len(found) == 3
    codes = [person.employee_code for person in twins]  # written, so numbered, in this order
    assert [next(code for code in codes if code in str(hit)) for hit in found] == codes

    for alias in ("default", "payroll"):
        assert checks.sorts_in_c_order(connections[alias])
    names = ["de Souza", "Dean", "O'Neil", "Oak", "prj-003", "PRJ-1"]
    for index, name in enumerate(names):
        EmployeeFactory(last_name=name, first_name=f"N{index}")
    stored = Employee.objects.filter(last_name__in=names).order_by("last_name")
    assert [person.last_name for person in stored] == sorted(names)
    assert checks.text_sorts_in_c_order(None, databases=["default", "payroll"]) == []
    assert checks.text_sorts_in_c_order(None, databases=None) == []


def test_a_database_in_another_sort_order_gets_a_warning(monkeypatch):
    """T-347: migrate and `check --database` warn (directory.W002) when a database does not sort
    text in "C" order, naming the database and how to create it (D-188)."""
    assert checks.sorts_in_c_order(FakePostgres(answer=True))
    other_order = FakePostgres(answer=False)  # e.g. en_US.UTF-8: 'a' before 'B'
    assert not checks.sorts_in_c_order(other_order)
    assert other_order.asked == ["SELECT 'B' < 'a' AND 'Z' < 'a' AND 'De' < 'de'"]
    monkeypatch.setattr(checks, "sorts_in_c_order", lambda connection: False)
    (warning,) = checks.text_sorts_in_c_order(None, databases=["payroll"])
    assert warning.id == "directory.W002" and '"payroll"' in warning.msg
    assert "LC_COLLATE 'C'" in warning.hint


@BOTH
def test_nul_characters_are_refused(org, project, login_as, fixed_now):
    """T-348: a request with a NUL character in its address or its form is refused with 400
    (PostgreSQL can't store it) and saves nothing; ordinary requests are untouched (D-188)."""
    client = login_as(org.dev1)
    assert client.get(reverse("search"), {"q": "ki\x00m"}).status_code == 400
    week = reverse("timesheet_week", args=[WEEK])
    bad = work(MONDAY, "09:00", "12:00", project, reason="Login\x00page")
    assert client.post(week, form(bad)).status_code == 400
    assert not TimeEntry.objects.exists()
    assert client.get(reverse("search"), {"q": "kim"}).status_code == 200
    good = work(MONDAY, "09:00", "12:00", project, reason="Login page")
    assert client.post(week, form(good)).status_code == 302
    assert TimeEntry.objects.get().reason == "Login page"


@BOTH
def test_one_person_and_one_payroll_writer_at_a_time(
    org, project, login_as, fixed_now, monkeypatch
):
    """T-349: saving, submitting, approving and rejecting first lock the person they are
    about, and every payroll transaction first takes the payroll lock: a row lock that doesn't
    hold up rows pointing at the person, and an advisory lock for payroll (D-188)."""
    client = login_as(org.dev1)
    week = reverse("timesheet_week", args=[WEEK])
    with CaptureQueriesContext(connections["default"]) as queries:
        client.post(week, form(work(MONDAY, "09:00", "17:00", project), action="submit"))
    assert Timesheet.objects.get().status == "SUBMITTED"
    sql = [query["sql"] for query in queries]
    person_locks = [s for s in sql if "directory_employee" in s and "FOR NO KEY UPDATE" in s]
    first_change = next(i for i, s in enumerate(sql) if s.startswith(("INSERT", "UPDATE")))
    assert person_locks and sql.index(person_locks[0]) < first_change

    called = []
    original = approvals.lock_person
    approvals.lock_person = lambda employee: (called.append(employee), original(employee))[1]
    try:
        with transaction.atomic():
            approvals.reject_period(
                org.manager, org.dev1, date(2026, 10, 11), "Fix it", now=fixed_now
            )
    except Exception:  # noqa: BLE001 — whatever the rules say today, the lock came first
        pass
    finally:
        approvals.lock_person = original
    assert called[:1] == [org.dev1]

    with CaptureQueriesContext(connections["payroll"]) as queries:
        with pytest.raises(Exception):  # noqa: B017, PT011 — no such register: nothing to pay
            mark_paid(date(2026, 9, 27), actor=org.payroll, at=fixed_now)
    advisory = [q["sql"] for q in queries if "pg_advisory_xact_lock" in q["sql"]]
    assert advisory

    fake = FakePostgres()
    monkeypatch.setattr(locks, "connections", {"payroll": fake})
    locks.one_writer()
    assert fake.asked == [("SELECT pg_advisory_xact_lock(%s)", [locks.LOCK_ID])]


@pytest.mark.django_db(databases=["default", "payroll"], transaction=True)
def test_a_second_payroll_writer_waits_for_the_first():
    """T-350: a second payroll transaction waits at one_writer() until the first has finished
    (D-188)."""
    order = []

    def second():
        try:
            with transaction.atomic(using="payroll"):
                locks.one_writer()
                order.append("second in")
        finally:
            connections["payroll"].close()

    with transaction.atomic(using="payroll"):
        locks.one_writer()
        worker = threading.Thread(target=second)
        worker.start()
        time.sleep(0.5)
        order.append("first done")
    worker.join(timeout=10)
    assert order == ["first done", "second in"]


def test_the_payroll_database_has_a_login_of_its_own(monkeypatch):
    """T-417: when both databases are opened with one user the app warns (directory.W003); when
    a database is opened with the login that owns its tables it warns, too (directory.W004,
    D-208); production settings refuse both and start with four different logins; salaries are
    said to be in the payroll database (D-205, D-207)."""

    def warnings(app_users, owners):
        logins = SimpleNamespace(DATABASE_APP_USERS=app_users, DATABASE_OWNERS=owners)
        monkeypatch.setattr(checks, "settings", logins)
        found = checks.payroll_database_has_its_own_login(None)
        return [w.id for w in found + checks.app_login_is_not_the_owner(None)]

    apps = {"default": "timesheet_app", "payroll": "timesheet_payroll_app"}
    owners = {"default": "timesheet_owner", "payroll": "timesheet_payroll_owner"}
    assert warnings(apps, owners) == []
    one = {"default": "timesheet", "payroll": "timesheet"}
    assert warnings(one, one) == ["directory.W003", "directory.W004"]
    assert warnings(apps, {**owners, "payroll": "timesheet_payroll_app"}) == ["directory.W004"]

    def start(main, payroll, main_owner, payroll_owner):
        env = {
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DATABASE_URL": f"postgres://{main}@db.example:5432/timesheet",
            "PAYROLL_DATABASE_URL": f"postgres://{payroll}@db.example:5432/timesheet_payroll",
            "DATABASE_OWNER_URL": f"postgres://{main_owner}@db.example:5432/timesheet",
            "PAYROLL_DATABASE_OWNER_URL": (
                f"postgres://{payroll_owner}@db.example:5432/timesheet_payroll"
            ),
        }
        code = "from django.conf import settings; print(settings.DEMO_ALLOWED)"
        command = [sys.executable, "-c", code]
        return subprocess.run(
            command, cwd=settings.BASE_DIR, env=env, capture_output=True, text=True
        )

    users = ("a:made-up", "b:made-up", "c:made-up", "d:made-up")
    same = start(users[0], users[0], users[2], users[3])
    owner_runs = start(users[0], users[1], users[0], users[3])
    four = start(*users)
    for refused in (same, owner_runs):
        assert refused.returncode != 0 and "four different database users" in refused.stderr
    assert four.returncode == 0 and four.stdout.strip() == "False", four.stderr
    handover = " ".join((Path(settings.BASE_DIR) / "docs/handover.md").read_text().split())
    assert "Salaries and hourly rates are in the payroll database" in handover


def test_docker_makes_two_logins_for_each_database():
    """T-418: the script the PostgreSQL container and GitHub run makes two databases, each owned
    by its owner login, with an app login that may only connect (its rights in the tables come
    from the app, D-208); it takes everyone else's right to open them; no login is a
    superuser or may make logins; with a docker.env from before, it still makes both databases
    (D-205)."""
    script = (Path(settings.BASE_DIR) / "docker/postgres/10-create-databases.sql").read_text()
    new, older = script.split("\\if :{?main_owner}")[1].split("\\elif")
    for name, database in (("main", "timesheet"), ("payroll", "timesheet_payroll")):
        owner, app = f'"{name}_owner"', f'"{name}_app"'
        password = f"PASSWORD :'{name}_owner_password'"
        assert f"CREATE ROLE :{owner} LOGIN CREATEDB {password};" in new
        assert f"CREATE ROLE :{app} LOGIN PASSWORD :'{name}_app_password';" in new
        assert f"CREATE DATABASE {database} OWNER :{owner};" in new
        assert f"REVOKE CONNECT ON DATABASE {database} FROM PUBLIC;" in new
        assert f"GRANT CONNECT ON DATABASE {database} TO :{app};" in new
        assert f"GRANT :{app} TO :{owner} WITH INHERIT FALSE, SET TRUE;" in new  # tests only
    assert "SUPERUSER" not in script and "CREATEROLE" not in script
    assert "CREATE DATABASE timesheet_payroll" in older
