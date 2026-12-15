"""Pay lives in the payroll database (Change 17, D-207): no link across the databases, no amount
in the main database, pay and its audit row together or not at all."""

import importlib
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core.management.base import CommandError
from django.db import connections, models
from django.urls import reverse

from apps.audit.models import AuditLog, PayView
from apps.compensation.models import PayRecord
from apps.compensation.services import pay as pay_service
from apps.compensation.services.pay import add_pay, audit_amounts, current_pay
from apps.compensation.services.pay_import import OPTIONAL, REQUIRED, import_pay
from apps.directory.services import data_import
from apps.directory.services.uploads import read_csv

BOTH = pytest.mark.django_db(databases=["default", "payroll"])
TODAY = date(2026, 10, 21)
SALARY, RATE = Decimal("104000"), Decimal("61.25")


@BOTH
def test_pay_is_in_the_payroll_database_and_nowhere_else(org):
    """T-423: pay records are written to and read from the payroll database only; a record keeps
    its people by number — no link across the databases — and still offers pay.employee and
    pay.created_by; the audit rows of a pay change in the main database hold the pay record
    numbers and never an amount (D-207)."""
    first = add_pay(org.hr, org.dev1, "SALARIED", SALARY, None, date(2024, 2, 1), today=TODAY)
    add_pay(org.hr, org.dev1, "HOURLY", None, RATE, date(2026, 1, 4), today=TODAY)
    assert first._state.db == "payroll"
    field = PayRecord._meta.get_field("employee_id")
    assert isinstance(field, models.PositiveIntegerField) and field.remote_field is None
    assert not any(f.is_relation for f in PayRecord._meta.get_fields())
    assert (first.employee, first.created_by) == (org.dev1, org.hr)
    assert PayRecord(employee=org.dev2).employee_id == org.dev2.pk
    assert current_pay(org.dev1, TODAY).hourly_rate == RATE

    main_tables = connections["default"].introspection.table_names()
    assert "directory_payrecord" not in main_tables and "compensation_payrecord" not in main_tables
    rows = AuditLog.objects.filter(entity_type="Pay").order_by("pk")
    assert [row.after["pay_record"] for row in rows] == list(
        PayRecord.objects.order_by("pk").values_list("pk", flat=True)
    )
    assert rows[1].before == {"pay_record": first.pk}
    stored = str(list(AuditLog.objects.values("before", "after")))
    for amount in ("104000", "50.00", "61.25"):
        assert amount not in stored, amount


@BOTH
def test_a_pay_change_and_its_audit_row_happen_together(org, monkeypatch):
    """T-424: a pay change whose audit row can't be written leaves no pay record; the Pay
    import's preview leaves nothing in either database; an import whose last step fails leaves
    no pay record and no audit row (D-207)."""

    def no_audit(*args, **kwargs):
        raise RuntimeError("the audit row could not be written")

    monkeypatch.setattr(pay_service, "save_audit", no_audit)
    with pytest.raises(RuntimeError):
        add_pay(org.hr, org.dev1, "HOURLY", None, RATE, TODAY, today=TODAY)
    assert not PayRecord.objects.exists() and not AuditLog.objects.exists()
    monkeypatch.undo()

    text = "employee_code,pay_type,hourly_rate,effective_from\nDEV1,HOURLY,50,2026-01-04\n"
    table = read_csv(text, [*REQUIRED, *OPTIONAL])
    upload = data_import.Upload("pay.csv", table.columns, table.rows)
    preview, warnings = data_import.check("pay", import_pay, upload, actor=org.hr)
    assert preview.added == 1 and warnings == []
    assert not PayRecord.objects.exists() and not AuditLog.objects.exists()

    monkeypatch.setattr(data_import, "record", no_audit)
    with pytest.raises(RuntimeError):
        data_import.confirm("pay", import_pay, upload, actor=org.hr)
    assert not PayRecord.objects.exists() and not AuditLog.objects.exists()


@BOTH
def test_the_audit_page_shows_the_amounts_from_the_payroll_database(org, login_as):
    """T-425: Admin → Audit log shows a pay change with its amounts as before, read from the
    payroll database, and records the view (D-202); a row from before Change 17, with the
    amounts in it, is shown and recorded the same (D-207)."""
    add_pay(org.hr, org.dev1, "SALARIED", SALARY, None, date(2024, 2, 1), today=TODAY)
    row = AuditLog.objects.get(entity_type="Pay")
    assert audit_amounts(row.after) == {
        "pay_type": "SALARIED",
        "annual_salary": "104000.00",
        "hourly_rate": "50.00",
        "effective_from": "2024-02-01",
        "correction": False,
    }
    client = login_as(org.hr)
    page = client.get(reverse("admin:audit_auditlog_change", args=[row.pk])).content.decode()
    assert "104000.00" in page and "50.00" in page
    old = AuditLog.objects.create(
        action="CREATE", entity_type="Pay", entity_id="DEV2", system_actor="before",
        after={"pay_type": "HOURLY", "annual_salary": None, "hourly_rate": "41.00",
               "effective_from": "2025-01-05"},
    )  # fmt: skip
    page = client.get(reverse("admin:audit_auditlog_change", args=[old.pk])).content.decode()
    assert "41.00" in page
    assert PayView.objects.filter(what=PayView.What.AUDIT).count() == 2


def test_the_old_pay_table_is_removed_only_when_empty():
    """T-426: the migration that takes pay out of the main database refuses while the old table
    holds pay (nothing is copied, nothing thrown away) and says what to do; an empty old table
    is removed; without it there is nothing to do (D-207)."""
    name = "apps.directory.migrations.0006_pay_leaves_the_main_database"
    migration = importlib.import_module(name)
    removed = []

    def run(tables, count):
        old = SimpleNamespace(
            objects=SimpleNamespace(using=lambda alias: SimpleNamespace(count=lambda: count))
        )
        apps = SimpleNamespace(get_model=lambda *name: old)
        connection = SimpleNamespace(
            alias="default", introspection=SimpleNamespace(table_names=lambda: tables)
        )
        editor = SimpleNamespace(connection=connection, delete_model=removed.append)
        migration.drop_old_pay_table(apps, editor)

    with pytest.raises(CommandError, match="still holds 3 pay record.*start over"):
        run(["directory_payrecord"], 3)
    assert removed == []
    run(["directory_payrecord"], 0)
    assert len(removed) == 1
    run(["directory_employee"], 0)
    assert len(removed) == 1
