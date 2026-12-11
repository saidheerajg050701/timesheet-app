"""The app behaves the same on SQLite and on PostgreSQL (Refactor R4b, D-188): which databases
the settings choose, and the places where PostgreSQL is stricter or freer than SQLite."""

import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import environ
import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory import checks
from apps.directory.management.commands import backup_db
from apps.directory.models import Employee
from apps.directory.services.palette import people
from apps.payroll.services import locks
from apps.payroll.services.register.actions import mark_paid
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services import approvals
from apps.timesheets.services.weeks import entry_rows
from config.settings.databases import two_databases
from tests.factories import EmployeeFactory, TimeEntryFactory, TimesheetFactory
from tests.forms import form, work

BOTH = pytest.mark.django_db(databases=["default", "payroll"])


class FakePostgres:
    """Stands in for a PostgreSQL connection where the tests run on SQLite: it records the SQL
    it is asked and answers one row."""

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
POSTGRESQL = connection.vendor == "postgresql"


def test_settings_choose_the_two_databases(monkeypatch, tmp_path):
    """T-344: with neither DATABASE_URL nor PAYROLL_DATABASE_URL the app uses the two SQLite
    files, as always; with both, the two PostgreSQL databases they name; with only one, or the
    same database twice, it refuses to start; both databases are always the same kind; the
    router is unchanged and .env.example only offers the two lines commented out (D-188)."""
    env = environ.Env()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("PAYROLL_DATABASE_URL", raising=False)
    files = two_databases(env, tmp_path)
    assert {alias: db["ENGINE"] for alias, db in files.items()} == {
        "default": "django.db.backends.sqlite3",
        "payroll": "django.db.backends.sqlite3",
    }
    assert files["default"]["NAME"] == tmp_path / "db.sqlite3"
    assert files["payroll"]["NAME"] == tmp_path / "payroll.sqlite3"

    main = "postgres://someone:made-up@db.example:5432/timesheet"
    monkeypatch.setenv("DATABASE_URL", main)
    with pytest.raises(ImproperlyConfigured, match="both DATABASE_URL and PAYROLL_DATABASE_URL"):
        two_databases(env, tmp_path)
    monkeypatch.setenv("PAYROLL_DATABASE_URL", main)
    with pytest.raises(ImproperlyConfigured, match="same database"):
        two_databases(env, tmp_path)
    monkeypatch.setenv("PAYROLL_DATABASE_URL", main + "_payroll")
    servers = two_databases(env, tmp_path)
    assert servers["default"]["ENGINE"] == servers["payroll"]["ENGINE"]
    assert servers["default"]["ENGINE"] == "django.db.backends.postgresql"
    assert (servers["default"]["NAME"], servers["payroll"]["NAME"]) == (
        "timesheet",
        "timesheet_payroll",
    )
    assert servers["default"]["HOST"] == servers["payroll"]["HOST"] == "db.example"
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ImproperlyConfigured):
        two_databases(env, tmp_path)

    assert set(settings.DATABASES) == {"default", "payroll"}
    assert connections["default"].vendor == connections["payroll"].vendor
    assert settings.DATABASE_ROUTERS == ["apps.payroll.routers.PayrollRouter"]
    example = (Path(settings.BASE_DIR) / ".env.example").read_text()
    assert "\n# DATABASE_URL=postgres://" in example
    assert "\n# PAYROLL_DATABASE_URL=postgres://" in example
    assert "\nDATABASE_URL=" not in example and "\nPAYROLL_DATABASE_URL=" not in example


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
    """T-346: a day's rows without a start time (leave) come before the timed ones — SQLite's
    order, stated outright because PostgreSQL would put them last; people with the same name
    keep one order (a unique last key); and both databases sort text by its characters' codes
    ("C" order), capitals before small letters, as Python does (D-188)."""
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
        assert checks.sorts_like_sqlite(connections[alias])
    names = ["de Souza", "Dean", "O'Neil", "Oak", "prj-003", "PRJ-1"]
    for index, name in enumerate(names):
        EmployeeFactory(last_name=name, first_name=f"N{index}")
    stored = Employee.objects.filter(last_name__in=names).order_by("last_name")
    assert [person.last_name for person in stored] == sorted(names)
    assert checks.text_sorts_as_on_sqlite(None, databases=["default", "payroll"]) == []
    assert checks.text_sorts_as_on_sqlite(None, databases=None) == []


def test_a_database_in_another_sort_order_gets_a_warning(monkeypatch):
    """T-347: migrate and `check --database` warn (directory.W002) when a PostgreSQL database
    does not sort text in "C" order, naming the database and how to create it (D-188)."""
    assert checks.sorts_like_sqlite(FakePostgres(answer=True))
    other_order = FakePostgres(answer=False)  # e.g. en_US.UTF-8: 'a' before 'B'
    assert not checks.sorts_like_sqlite(other_order)
    assert other_order.asked == ["SELECT 'B' < 'a' AND 'Z' < 'a' AND 'De' < 'de'"]
    monkeypatch.setattr(checks, "sorts_like_sqlite", lambda connection: False)
    (warning,) = checks.text_sorts_as_on_sqlite(None, databases=["payroll"])
    assert warning.id == "directory.W002" and '"payroll"' in warning.msg
    assert "LC_COLLATE 'C'" in warning.hint


@BOTH
def test_nul_characters_are_refused(org, project, login_as, fixed_now):
    """T-348: a request with a NUL character in its address or its form is refused with 400 on
    every database (PostgreSQL can't store it; SQLite kept it) and saves nothing; ordinary
    requests are untouched (D-188)."""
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
    about, and every payroll transaction first takes the payroll lock: real locks on
    PostgreSQL (a row lock that doesn't hold up rows pointing at the person; an advisory lock
    for payroll), nothing on SQLite, which lets one writer in at a time anyway (D-188)."""
    client = login_as(org.dev1)
    week = reverse("timesheet_week", args=[WEEK])
    with CaptureQueriesContext(connections["default"]) as queries:
        client.post(week, form(work(MONDAY, "09:00", "17:00", project), action="submit"))
    assert Timesheet.objects.get().status == "SUBMITTED"
    sql = [query["sql"] for query in queries]
    person_locks = [s for s in sql if "directory_employee" in s and "FOR NO KEY UPDATE" in s]
    first_change = next(i for i, s in enumerate(sql) if s.startswith(("INSERT", "UPDATE")))
    if POSTGRESQL:
        assert person_locks and sql.index(person_locks[0]) < first_change
    else:
        assert not person_locks and not any("FOR UPDATE" in s for s in sql)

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
    assert bool(advisory) == POSTGRESQL

    fake = FakePostgres()
    monkeypatch.setattr(locks, "connections", {"payroll": fake})
    locks.one_writer()
    assert fake.asked == [("SELECT pg_advisory_xact_lock(%s)", [locks.LOCK_ID])]


@pytest.mark.skipif(not POSTGRESQL, reason="SQLite already lets only one writer in at a time")
@pytest.mark.django_db(databases=["default", "payroll"], transaction=True)
def test_a_second_payroll_writer_waits_for_the_first():
    """T-350: on PostgreSQL a second payroll transaction waits at one_writer() until the first
    has finished, as it always did on SQLite (D-188)."""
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


@BOTH
def test_backup_db_is_for_sqlite_only(tmp_path, monkeypatch):
    """T-351: backup_db copies SQLite database files — checked here with two SQLite files of
    its own, whatever database the tests run on; on PostgreSQL it stops with one clear message
    naming PostgreSQL's own tools and writes nothing (D-188)."""
    files = {}
    for alias, table in (("default", "main_things"), ("payroll", "payroll_things")):
        files[alias] = tmp_path / f"{alias}.sqlite3"
        with closing(sqlite3.connect(files[alias])) as made:
            made.execute(f"create table {table} (id integer primary key)")
            made.commit()
    as_sqlite = {
        alias: SimpleNamespace(vendor="sqlite", settings_dict={"NAME": path})
        for alias, path in files.items()
    }
    monkeypatch.setattr(backup_db, "connections", as_sqlite)
    out = StringIO()
    call_command("backup_db", "--dir", str(tmp_path / "copies"), stdout=out)
    (main,) = (tmp_path / "copies").glob("db-*.sqlite3")
    (payroll,) = (tmp_path / "copies").glob("payroll-*.sqlite3")
    assert main.name.removeprefix("db-") == payroll.name.removeprefix("payroll-")  # same time
    for copy, table in ((main, "main_things"), (payroll, "payroll_things")):
        with closing(sqlite3.connect(copy)) as opened:
            assert [name for (name,) in opened.execute("select name from sqlite_master")] == [table]
    assert "Both databases backed up" in out.getvalue()

    as_postgres = {alias: SimpleNamespace(vendor="postgresql") for alias in files}
    monkeypatch.setattr(backup_db, "connections", as_postgres)
    with pytest.raises(CommandError, match="SQLite database files only.*pg_dump"):
        call_command("backup_db", "--dir", str(tmp_path / "none"), stdout=StringIO())
    assert not (tmp_path / "none").exists()


def test_the_payroll_database_has_a_login_of_its_own(monkeypatch):
    """T-417: when both PostgreSQL databases are opened with one user the app warns
    (directory.W003), and the production settings refuse to start; two users and SQLite are
    fine; salaries are said to be in the main database (D-205)."""

    def warnings(main, payroll):
        both = SimpleNamespace(DATABASES={"default": main, "payroll": payroll})
        monkeypatch.setattr(checks, "settings", both)
        return [w.id for w in checks.payroll_database_has_its_own_login(None)]

    server = {"ENGINE": "django.db.backends.postgresql", "USER": "timesheet"}
    assert warnings(server, server) == ["directory.W003"]
    assert warnings(server, {**server, "USER": "timesheet_payroll"}) == []
    files = {"ENGINE": "django.db.backends.sqlite3"}
    assert warnings(files, files) == []

    def start(main, payroll):
        env = {
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DATABASE_URL": f"postgres://{main}@db.example:5432/timesheet",
            "PAYROLL_DATABASE_URL": f"postgres://{payroll}@db.example:5432/timesheet_payroll",
        }
        code = "from django.conf import settings; print(settings.DEMO_ALLOWED)"
        command = [sys.executable, "-c", code]
        return subprocess.run(
            command, cwd=settings.BASE_DIR, env=env, capture_output=True, text=True
        )

    same, two = start("one:made-up", "one:made-up"), start("one:made-up", "two:made-up")
    assert same.returncode != 0 and "use the same database user" in same.stderr
    assert two.returncode == 0 and two.stdout.strip() == "False", two.stderr
    handover = " ".join((Path(settings.BASE_DIR) / "docs/handover.md").read_text().split())
    assert "Salaries and hourly rates are in the main database" in handover


def test_docker_makes_a_login_for_each_database():
    """T-418: the script the PostgreSQL container and GitHub run makes two databases, each owned by
    its own login, and takes everyone else's right to open them; neither login is a
    superuser; with a docker.env from before, it still makes both databases (D-205)."""
    script = (Path(settings.BASE_DIR) / "docker/postgres/10-create-databases.sql").read_text()
    new, old = script.split("\\if :{?payroll_user}")[1].split("\\else")
    for name, database in (("main", "timesheet"), ("payroll", "timesheet_payroll")):
        assert f"""CREATE ROLE :"{name}_user" LOGIN CREATEDB PASSWORD :'{name}_password';""" in new
        assert f'CREATE DATABASE {database} OWNER :"{name}_user";' in new
        assert f"REVOKE CONNECT ON DATABASE {database} FROM PUBLIC;" in new
    assert "SUPERUSER" not in script and "CREATE DATABASE timesheet_payroll;" in old
