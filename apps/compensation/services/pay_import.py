"""The admin-only Pay file (Change 12, D-167; D-203): export every pay record, import new ones.

Checked like the employee import (D-92): the whole file is read first; any problem is listed
with its line number and nothing is imported; otherwise the admin sees a summary before
confirming. Importing only ever ADDS pay records (history is never changed): a row identical
to an existing record is "unchanged", a row for a date that already has different pay is a
correction (the newer record wins, D-166). Each added record is audited like a pay change.
Messages never repeat an amount (D-167).
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date

from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.compensation.models import PayRecord
from apps.compensation.services.pay import (
    build_pay,
    check_pay,
    current_pay,
    money,
    records_of,
    save_audit,
)
from apps.directory.models import Employee
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns
from apps.payroll.services.export import safe_cell
from apps.payroll.services.locks import both_databases, roll_back_both

REQUIRED = {
    "employee_code": "The employee's ID; they must be in the app already.",
    "pay_type": "SALARIED or HOURLY.",
    "effective_from": "The first day this pay applies, like 2026-10-01; not before the hire date.",
}
OPTIONAL = {
    "annual_salary": "In USD, like 85000. Needed for SALARIED, empty for HOURLY.",
    "hourly_rate": "In USD, like 41.25. Needed for HOURLY; for SALARIED empty = salary ÷ 2,080.",
}
PAY_COLUMNS = ("employee_code", "pay_type", "annual_salary", "hourly_rate", "effective_from")


class PayImportError(ImportRefused):
    pass


@dataclass
class PayImportResult:
    added: int = 0
    corrections: int = 0
    unchanged: int = 0
    changes: list = field(default_factory=list)  # [(employee code, effective from, kind)]


def export_pay(actor):
    """Every pay record (the whole history) as CSV in the import's columns; formula-safe;
    audited as EXPORT. Admins only — the view checks can_manage_pay."""
    codes = dict(Employee.objects.values_list("pk", "employee_code"))  # main database (D-207)
    records = sorted(
        PayRecord.objects.all(),
        key=lambda pay: (codes[pay.employee_id], pay.effective_from, pay.pk),
    )
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(PAY_COLUMNS)
    count = 0
    for pay in records:
        writer.writerow(
            [
                safe_cell(codes[pay.employee_id]),
                pay.pay_type,
                pay.annual_salary if pay.annual_salary is not None else "",
                pay.hourly_rate,
                pay.effective_from.isoformat(),
            ]
        )
        count += 1
    record(AuditLog.Action.EXPORT, "Pay", "all", actor=actor, after={"rows": count})
    return out.getvalue()


def current_rows():
    """One line per person and date — the pay that stands there after any correction — in this
    file's columns: what Admin → Data uploads → Download current data gives (Change 22, D-231).
    The full history (export_pay) can hold a correction next to the record it corrects, and this
    file refuses two lines for one person and date; uploaded again unchanged, this one changes
    nothing. Admins with pay access only — the view checks it and records the view (D-202)."""
    codes = dict(Employee.objects.values_list("pk", "employee_code"))  # main database (D-207)
    standing = {}
    for pay in PayRecord.objects.order_by("pk"):  # the newest record of a date wins (D-166)
        standing[pay.employee_id, pay.effective_from] = pay
    return [
        {
            "employee_code": codes[pay.employee_id],
            "pay_type": pay.pay_type,
            "annual_salary": pay.annual_salary,
            "hourly_rate": pay.hourly_rate,
            "effective_from": pay.effective_from,
        }
        for pay in sorted(standing.values(), key=lambda p: (codes[p.employee_id], p.effective_from))
    ]


def _same(pay, existing):
    return (pay.pay_type, pay.annual_salary, pay.hourly_rate) == (
        existing.pay_type,
        existing.annual_salary,
        existing.hourly_rate,
    )


def import_pay(rows, *, columns, actor, dry_run=False):
    """Check every row, then add the new pay records (all or nothing). `dry_run` gives the
    preview: everything is done, audit rows included, and rolled back. Raises PayImportError."""
    if missing := missing_columns(REQUIRED, columns):
        raise PayImportError(missing)
    employees = {e.employee_code: e for e in Employee.objects.all()}
    errors, parsed, seen = [], [], {}
    for index, raw in enumerate(rows):
        cells = Cells(raw, index, errors)
        line, code = cells.line, cells.text("employee_code").upper()
        employee = employees.get(code)
        problems = []
        if employee is None:
            problems.append(f"unknown employee_code {code or '(empty)'}")
        pay_type = cells.text("pay_type").upper()
        amounts = {}
        for name in ("annual_salary", "hourly_rate"):
            try:
                amounts[name] = money(raw.get(name))
            except ValueError:
                problems.append(f"{name} is not an amount")
                amounts[name] = None
        try:
            effective = date.fromisoformat((raw.get("effective_from") or "").strip())
        except ValueError:
            problems.append("effective_from must look like 2026-10-01")
            effective = None
        if employee is not None and not problems:
            for messages in check_pay(
                employee, pay_type, amounts["annual_salary"], amounts["hourly_rate"], effective
            ).values():
                problems.extend(m[:1].lower() + m[1:].rstrip(".") for m in messages)
        if not problems and (code, effective) in seen:
            problems.append(
                f"{code} already has a row for {effective} on line {seen[code, effective]}"
            )
        if problems:
            errors.extend(f"Line {line}: {p}." for p in problems)
            continue
        seen[code, effective] = line
        parsed.append(
            build_pay(
                employee, pay_type, amounts["annual_salary"], amounts["hourly_rate"], effective
            )
        )
    if errors:
        raise PayImportError(errors)
    result = PayImportResult()
    today = timezone.localdate()
    with both_databases():  # pay records and their audit rows, or neither (D-207)
        for pay in parsed:
            same_day = list(records_of(pay.employee).filter(effective_from=pay.effective_from))
            if same_day and _same(pay, same_day[-1]):
                result.unchanged += 1
                continue
            kind = "correction" if same_day else "added"
            before = current_pay(pay.employee, today)
            pay.created_by = actor
            pay.save()
            save_audit(actor, pay.employee, before, pay)
            result.added += 1
            result.corrections += kind == "correction"
            result.changes.append((pay.employee.employee_code, pay.effective_from, kind))
        if dry_run:
            roll_back_both()
    return result
