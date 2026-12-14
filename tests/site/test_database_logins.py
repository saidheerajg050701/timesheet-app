"""Least privilege in PostgreSQL (Change 17, D-208): the app login works with rows only, and only
reads and adds in the append-only tables; the rights are set after every migrate; the tests
themselves run with the app login's rights."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import ProgrammingError, connections, transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.audit.services.pay_views import What, record_view
from apps.compensation.services.pay import add_pay
from apps.directory.management.commands import migrate as migrate_command
from apps.directory.services import db_logins
from tests.factories import owner_rights

BOTH = pytest.mark.django_db(databases=["default", "payroll"])
TODAY = date(2026, 10, 21)


def ask(alias, sql, params=None):
    with connections[alias].cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchone() if cursor.description else None


def refused(alias, sql, params=None):
    """The database refuses `sql` to the app login. A savepoint keeps the test's transaction."""
    with pytest.raises(ProgrammingError) as error, transaction.atomic(using=alias):
        ask(alias, sql, params)
    assert "permission denied" in str(error.value) or "must be owner" in str(error.value), sql


@BOTH
def test_the_app_login_works_with_rows_only(org):
    """T-420: the app login reads, adds, changes and deletes rows of the app's tables; it may
    only read and add rows in the audit log, the pay-views log (main database) and pay records
    (payroll database) — never change, delete or empty them; it may only read the list of
    migrations; it can't create, alter or drop a table in either database (D-207, D-208)."""
    row = record(AuditLog.Action.UPDATE, "Employee", "DEV1", system_actor="test")
    view = record_view(org.hr, What.PAY, employee=org.dev1)
    pay = add_pay(org.hr, org.dev1, "HOURLY", None, Decimal("50"), TODAY, today=TODAY)
    for alias, table, pk in (
        ("default", "audit_auditlog", row.pk),
        ("default", "audit_payview", view.pk),
        ("payroll", "compensation_payrecord", pay.pk),
    ):
        assert ask(alias, f"SELECT count(*) FROM {table} WHERE id = %s", [pk]) == (1,)
        refused(alias, f"UPDATE {table} SET id = id WHERE id = %s", [pk])
        refused(alias, f"DELETE FROM {table} WHERE id = %s", [pk])
        refused(alias, f"TRUNCATE {table}")
    for alias, table in (("default", "timesheets_timeentry"), ("payroll", "payroll_payrollweek")):
        refused(alias, "CREATE TABLE made_up (id integer)")
        refused(alias, f"ALTER TABLE {table} ADD COLUMN made_up integer")
        refused(alias, f"DROP TABLE {table}")
        refused(alias, f"TRUNCATE {table}")
        refused(alias, "DELETE FROM django_migrations WHERE false")
        assert ask(alias, "SELECT count(*) FROM django_migrations")[0] > 0
        assert ask(alias, f"DELETE FROM {table} WHERE false") is None  # rows: allowed
    ask("default", "UPDATE directory_employee SET first_name = first_name WHERE id = %s", [1])
    assert AuditLog.objects.filter(pk=row.pk).exists()  # nothing was changed


@BOTH
def test_the_rights_are_set_after_every_migrate(monkeypatch):
    """T-421: every migrate ends by giving the app login exactly its rights — a right granted by
    hand is taken back — and nobody else may create anything in the schema; migrate refuses to
    run with the app login and names `make migrate`; with one login for both jobs (a setup from
    before Change 17) nothing is changed (D-208)."""
    assert db_logins.append_only_tables("default") == ["audit_auditlog", "audit_payview"]
    assert db_logins.append_only_tables("payroll") == ["compensation_payrecord"]
    app = settings.DATABASE_APP_USERS["default"]
    with owner_rights():
        ask("default", f'GRANT UPDATE, DELETE, TRUNCATE ON audit_auditlog TO "{app}"')
        assert ask("default", "SELECT has_table_privilege(%s, 'audit_auditlog', 'UPDATE')", [app])[
            0
        ]
        call_command("migrate", database="default", verbosity=0)
        for right, expected in (("SELECT", True), ("INSERT", True), ("UPDATE", False),
                                ("DELETE", False), ("TRUNCATE", False)):  # fmt: skip
            query = "SELECT has_table_privilege(%s, 'audit_auditlog', %s)"
            assert ask("default", query, [app, right])[0] is expected, right
        assert not ask("default", "SELECT has_schema_privilege(%s, 'public', 'CREATE')", [app])[0]
        assert not ask("default", "SELECT has_schema_privilege('public', 'public', 'USAGE')")[0]

    as_app = {alias: {"USER": user} for alias, user in settings.DATABASE_APP_USERS.items()}
    as_app = SimpleNamespace(DATABASES=as_app, DATABASE_APP_USERS=settings.DATABASE_APP_USERS)
    monkeypatch.setattr(migrate_command, "settings", as_app)
    with pytest.raises(CommandError, match="owner login.*make migrate"):
        call_command("migrate", database="payroll", verbosity=0)

    one = SimpleNamespace(DATABASE_APP_USERS={"default": "x"}, DATABASE_OWNERS={"default": "x"})
    monkeypatch.setattr(db_logins, "settings", one)
    assert db_logins.set_rights("default") is False


@BOTH
def test_every_test_works_with_the_app_logins_rights():
    """T-422: inside each unit and integration test both connections act as the app login (the
    tests' databases were made by the owners), so a rule that needed more than rows fails its
    test; owner_rights() gives a test the owner's rights for a moment (D-208)."""
    for alias in ("default", "payroll"):
        current, session = ask(alias, "SELECT current_user, session_user")
        assert current == settings.DATABASE_APP_USERS[alias]
        assert session == settings.DATABASE_OWNERS[alias]
        with owner_rights(alias):
            assert ask(alias, "SELECT current_user")[0] == settings.DATABASE_OWNERS[alias]
        assert ask(alias, "SELECT current_user")[0] == settings.DATABASE_APP_USERS[alias]
