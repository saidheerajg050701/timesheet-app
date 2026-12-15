"""Load employees into the directory from the rows of a file (Phase 2, B.7; D-203).

Upsert by employee_code, create teams, link managers in a second pass, and write one audit
row per created or changed employee or team. The whole file is validated first; any error
means nothing is imported. Admin uploads run it twice: a dry run for the preview, then the
real import with the admin as actor and the D-89 rules for that admin (D-92).

A column the file doesn't have is left as it is for someone who exists, and gets the usual
start value for someone new. An empty cell empties the value.

Since Change 18 a file never sets the HR admin or payroll role (D-211): those change only on the
employee's Admin page. An end date that has passed ends employment, with the checks of Admin →
Deactivate; a future one is kept and the person stays active until then (D-212).
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee, Team
from apps.directory.services.rules import (
    cycle_members,
    domain_error,
    ending_problems,
    hire_date_problem,
    in_company_domain,
)
from apps.directory.services.team_import import team_problems, upsert_team
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns
from apps.timesheets.services import last_day

REQUIRED = {
    "employee_code": "The employee's ID. Someone with this ID is updated, a new ID is added.",
    "email": "The company address they log in with. Nobody else may have it.",
    "first_name": "",
    "last_name": "",
    "hire_date": "The first working day, like 2024-01-31. Weeks before it aren't expected.",
}
OPTIONAL = {
    "job_title": "Empty for someone new = none yet.",
    "team": "The team's name; empty = no team.",
    "department": "The team's department. Needed only for a team the app doesn't have yet.",
    "manager_code": "The manager's employee_code, in this file or in the app; empty = none.",
    "location": "",
    "end_date": "The last working day, like 2026-06-30. Passed: employment ends now; future: "
    "the person stays active until then; empty = none.",
    "expected_weekly_hours": "0.25 to 80 in quarter hours; empty = 40 for someone new, "
    "unchanged for someone who exists.",
    "status": "Active (or employed, current) or inactive (or terminated, left, leaver, resigned, "
    "retired, former); empty = active.",
}
# What a status cell may say (D-212). HR admin and payroll roles are never read from a file.
STATUS_WORDS = {
    **dict.fromkeys(("active", "employed", "current"), Employee.Status.ACTIVE),
    **dict.fromkeys(
        ("inactive", "terminated", "left", "leaver", "resigned", "retired", "former"),
        Employee.Status.INACTIVE,
    ),
}
COLUMNS = (*REQUIRED, *OPTIONAL)


class EmployeeImportError(ImportRefused):
    pass


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    teams_created: int = 0
    changes: list = field(default_factory=list)  # [(code, "created"|"updated", {f: (old, new)})]
    ending: list = field(default_factory=list)  # [(code, name, end date)]: employment ends now
    leaving: list = field(default_factory=list)  # [(code, name, end date)]: a future end date
    missing: list = field(default_factory=list)  # [(code, name)]: active, not in the file
    uncounted: list = field(default_factory=list)  # [(code, name, days, minutes)] (D-213)


@dataclass
class _Row:
    line: int
    code: str
    email: str
    first_name: str
    last_name: str
    job_title: str
    team: str
    department: str
    manager_code: str
    location: str
    hire_date: date | None
    end_date: date | None
    status: str | None  # what the status cell says; None when empty or not in the file
    expected_minutes: int | None


def import_employees(rows, *, columns, actor=None, system_actor="", dry_run=False):
    """Validate and import rows (dicts keyed by column name). Raises EmployeeImportError.

    `actor` (an admin Employee) adds that admin's rules (D-89); `dry_run` does everything,
    audit rows included, and then rolls it all back — the result is the preview.
    """
    who = {"actor": actor, "system_actor": system_actor}
    given = set(columns)  # a column the file doesn't have changes nothing for who exists
    parsed = _validate(list(rows), columns)
    result = ImportResult()
    with transaction.atomic():
        existing = {e.employee_code: e for e in Employee.objects.select_related("team", "manager")}
        before = {code: employee_snapshot(e) for code, e in existing.items()}
        had_admin = any(
            b["is_admin"] and b["status"] == Employee.Status.ACTIVE for b in before.values()
        )
        employees = {}
        today = timezone.localdate()
        for row in parsed:  # pass 1: people and teams
            employee = existing.get(row.code) or Employee(employee_code=row.code)
            for name in _PLAIN_FIELDS:
                if name in given:
                    setattr(employee, name, getattr(row, name))
            if "job_title" not in given and not employee.pk:
                employee.job_title = ""
            _employment(employee, row, given, today)
            if "team" in given:
                employee.team = _team(row, result, who)
            if row.expected_minutes is not None:
                employee.expected_weekly_minutes = row.expected_minutes
            employee.save()
            employees[row.code] = employee
        for row in parsed if "manager_code" in given else ():
            # pass 2: managers (may be listed after their reports)
            employee = employees[row.code]
            manager = _find_employee(row.manager_code, employees) if row.manager_code else None
            if employee.manager_id != (manager.pk if manager else None):
                employee.manager = manager
                employee.save()
        problems = _rule_errors(parsed, before, employees, actor, had_admin)
        if problems:
            raise EmployeeImportError(problems)
        _leavers(parsed, before, employees, today, result)
        for code, employee in employees.items():  # hours after a new last day (D-213)
            old = before.get(code, {}).get("end_date")
            if code in before and old != (employee.end_date and employee.end_date.isoformat()):
                old_day = date.fromisoformat(old) if old else None
                moved = last_day.moved(
                    employee, old_day, employee.end_date, at=timezone.now(), **who
                )
                if moved and not moved.after["counted"]:
                    name = f"{employee.first_name} {employee.last_name}"
                    days, minutes = len(moved.after["days"]), moved.after["minutes"]
                    result.uncounted.append((code, name, days, minutes))
        for code, employee in employees.items():
            after = employee_snapshot(employee)
            if code not in before:
                record(AuditLog.Action.CREATE, "Employee", code, after=after, **who)
                result.created += 1
                result.changes.append((code, "created", {}))
                continue
            changed = [f for f in after if after[f] != before[code][f]]
            if not changed:
                result.unchanged += 1
                continue
            record(
                AuditLog.Action.UPDATE,
                "Employee",
                code,
                before={f: before[code][f] for f in changed},
                after={f: after[f] for f in changed},
                **who,
            )
            result.updated += 1
            result.changes.append(
                (code, "updated", {f: (before[code][f], after[f]) for f in changed})
            )
        if dry_run:
            transaction.set_rollback(True)
    return result


def _employment(employee, row, given, today):
    """Status and end date from the file (D-212): a passed end date ends employment, a future
    one keeps the person active until then; a status alone decides when there is no end date
    (inactive without one: today). A column the file doesn't have changes nothing."""
    has_end = "end_date" in given
    if has_end and row.end_date:
        employee.status = (
            Employee.Status.INACTIVE if row.end_date <= today else Employee.Status.ACTIVE
        )
        return
    if row.status is None:
        if "status" not in given:
            return
        row.status = Employee.Status.ACTIVE  # an empty status with no end date: active
    if row.status == Employee.Status.INACTIVE:
        if employee.status != row.status or not employee.end_date:
            kept = None if has_end else employee.end_date
            employee.end_date = kept if kept and kept <= today else today
    elif not has_end:
        employee.end_date = None  # active again: no end date, as Admin → Reactivate does
    employee.status = row.status


def _leavers(parsed, before, employees, today, result):
    """Who stops working now, who later, and who is active in the app but not in the file."""
    for row in parsed:
        employee = employees[row.code]
        old = before.get(row.code)
        name = f"{employee.first_name} {employee.last_name}"
        was_active = old is not None and old["status"] == Employee.Status.ACTIVE
        if employee.status == Employee.Status.INACTIVE and was_active:
            result.ending.append((row.code, name, employee.end_date))
        elif employee.end_date and employee.end_date > today:
            result.leaving.append((row.code, name, employee.end_date))
    in_file = {row.code for row in parsed}
    result.missing = [
        (code, f"{b['first_name']} {b['last_name']}")
        for code, b in sorted(before.items())
        if code not in in_file and b["status"] == Employee.Status.ACTIVE
    ]


def _rule_errors(parsed, before, employees, actor, had_admin):
    """Checks on the imported result, before anything is committed (D-89, D-90)."""
    errors = []
    looping = cycle_members(dict(Employee.objects.values_list("pk", "manager_id")))
    active = Employee.Status.ACTIVE
    ending = {
        e.pk
        for code, e in employees.items()
        if e.status != active and before.get(code, {}).get("status", active) == active
    }
    for row in parsed:
        employee = employees[row.code]
        old = before.get(row.code)
        manager_code = employee.manager.employee_code if employee.manager else ""
        if employee.pk in looping:
            errors.append(f"Line {row.line}: manager_code {manager_code} makes a reporting loop.")
        if employee.hire_date and employee.end_date and employee.end_date < employee.hire_date:
            errors.append(f"Line {row.line}: end_date is before hire_date.")
        if row.status and row.end_date and (conflict := _status_conflict(row)):
            errors.append(f"Line {row.line}: {conflict}")
        if old is not None and old["hire_date"] != (
            employee.hire_date.isoformat() if employee.hire_date else None
        ):
            if problem := hire_date_problem(employee, employee.hire_date):
                errors.append(f"Line {row.line}: {problem}")
        if employee.pk in ending:
            for problem in ending_problems(actor, employee, employee.end_date, ending):
                errors.append(f"Line {row.line}: {problem}")
        if actor is None:
            continue
        if old is None or row.email != old["email"]:
            if not in_company_domain(row.email):
                errors.append(f"Line {row.line}: {domain_error(row.email)}")
        if manager_code and (old is None or manager_code != old["manager_code"]):
            if employee.manager.status != active:
                errors.append(f"Line {row.line}: manager {manager_code} is inactive.")
    if had_admin and not Employee.objects.filter(is_admin=True, status=active).exists():
        errors.append("The file would leave no active admin; at least one must remain.")
    return errors


def _team(row, result, who):
    if not row.team:
        return None
    team, change, _ = upsert_team(row.team, row.department, who)
    result.teams_created += change == "created"
    return team


def current_rows():
    """Everyone — also those who left, so nobody shows as missing — in this file's columns: what
    Admin → Data uploads → Download current data gives (Change 22, D-231). Uploaded again
    unchanged, it changes nothing. Never a role (D-211)."""
    words = {Employee.Status.ACTIVE: "active", Employee.Status.INACTIVE: "inactive"}
    employees = Employee.objects.select_related("team", "manager").order_by("employee_code", "pk")
    return [
        {
            "employee_code": e.employee_code,
            "email": e.email,
            "first_name": e.first_name,
            "last_name": e.last_name,
            "hire_date": e.hire_date,
            "job_title": e.job_title,
            "team": e.team.name if e.team else "",
            "department": e.team.department if e.team else "",
            "manager_code": e.manager.employee_code if e.manager else "",
            "location": e.location,
            "end_date": e.end_date,
            "expected_weekly_hours": Decimal(e.expected_weekly_minutes) / 60,
            "status": words[e.status],
        }
        for e in employees
    ]


def _find_employee(code, employees):
    return employees.get(code) or Employee.objects.get(employee_code=code)


def employee_snapshot(employee):
    return {
        "email": employee.email,
        "first_name": employee.first_name,
        "last_name": employee.last_name,
        "job_title": employee.job_title,
        "team": employee.team.name if employee.team else "",
        "manager_code": employee.manager.employee_code if employee.manager else "",
        "location": employee.location,
        "hire_date": employee.hire_date.isoformat() if employee.hire_date else None,
        "end_date": employee.end_date.isoformat() if employee.end_date else None,
        "status": employee.status,
        "is_admin": employee.is_admin,
        "is_payroll": employee.is_payroll,
        "expected_weekly_minutes": employee.expected_weekly_minutes,
    }


# --- validation -------------------------------------------------------------------------


# The fields that are simply copied from the file (the others need more than that). Never a
# role: is_admin and is_payroll change only in the app (D-211).
_PLAIN_FIELDS = (
    "email", "first_name", "last_name", "job_title", "location", "hire_date", "end_date",
)  # fmt: skip


def _status_conflict(row):
    """A status that says the opposite of the end date, or None."""
    passed = row.end_date <= timezone.localdate()
    if passed and row.status == Employee.Status.ACTIVE:
        return f"status says active, but end_date {row.end_date} has passed."
    if not passed and row.status == Employee.Status.INACTIVE:
        return f"status says the person left, but end_date {row.end_date} is still to come."
    return None


def _validate(rows, columns):
    if errors := missing_columns(REQUIRED, columns):
        raise EmployeeImportError(errors)
    errors, parsed = [], []
    for index, raw in enumerate(rows):
        row_errors = []
        row = _parse(Cells(raw, index, row_errors))
        errors.extend(row_errors)
        if not row_errors:
            parsed.append(row)
    if not errors:
        errors.extend(_cross_check(parsed))
    if errors:
        raise EmployeeImportError(errors)
    return parsed


def _expected_minutes(cells):
    """37.5 → 2250: the rule of the employee page (D-87). None when the cell is empty."""
    value = cells.text("expected_weekly_hours")
    if not value:
        return None
    try:
        minutes = Decimal(value) * 60
    except InvalidOperation:
        minutes = Decimal("NaN")
    if not minutes.is_finite() or not 15 <= minutes <= 80 * 60 or minutes % 15:
        cells.refuse(f"expected_weekly_hours must be 0.25 to 80 in quarter hours, not {value!r}.")
        return None
    return int(minutes)


def _parse(cells):
    email = cells.required("email").lower()
    if email:
        try:
            validate_email(email)
        except ValidationError:
            cells.refuse(f"{email!r} is not a valid email address.")
    word = cells.text("status").lower()
    status = STATUS_WORDS.get(word)  # None for an empty cell: it says nothing
    if word and status is None:
        others = ", ".join(sorted(set(STATUS_WORDS) - {"active", "inactive"}))
        cells.refuse(
            f"status must be active or inactive (or {others}), not {cells.text('status')!r}."
        )
    row = _Row(
        line=cells.line,
        code=cells.required("employee_code").upper(),
        email=email,
        first_name=cells.required("first_name"),
        last_name=cells.required("last_name"),
        job_title=cells.text("job_title"),
        team=cells.text("team"),
        department=cells.text("department"),
        manager_code=cells.text("manager_code").upper(),
        location=cells.text("location"),
        hire_date=cells.date("hire_date") if cells.required("hire_date") else None,
        end_date=cells.date("end_date"),
        status=status,
        expected_minutes=_expected_minutes(cells),
    )
    for name in ("email", "first_name", "last_name", "job_title", "location"):
        cells.limit(name, getattr(row, name), Employee, name)
    cells.limit("employee_code", row.code, Employee, "employee_code")
    cells.limit("team", row.team, Team, "name")
    cells.limit("department", row.department, Team, "department")
    if row.manager_code and row.manager_code == row.code:
        cells.refuse("an employee cannot be their own manager.")
    return row


def _cross_check(parsed):
    errors = team_problems([(row.line, row.team, row.department) for row in parsed])
    first_line_for_code, first_line_for_email = {}, {}
    for row in parsed:
        if row.code in first_line_for_code:
            errors.append(
                f"Line {row.line}: employee_code {row.code} repeats line "
                f"{first_line_for_code[row.code]}."
            )
        first_line_for_code.setdefault(row.code, row.line)
        if row.email in first_line_for_email:
            errors.append(
                f"Line {row.line}: email {row.email} repeats line "
                f"{first_line_for_email[row.email]}."
            )
        first_line_for_email.setdefault(row.email, row.line)

    owners = dict(
        Employee.objects.filter(email__in=first_line_for_email).values_list(
            "email", "employee_code"
        )
    )
    known = set(
        Employee.objects.filter(
            employee_code__in={r.manager_code for r in parsed if r.manager_code}
        ).values_list("employee_code", flat=True)
    )
    for row in parsed:
        owner = owners.get(row.email)
        if owner and owner != row.code:
            errors.append(f"Line {row.line}: email {row.email} already belongs to {owner}.")
        if row.manager_code and row.manager_code not in first_line_for_code:
            if row.manager_code not in known:
                errors.append(f"Line {row.line}: manager_code {row.manager_code} does not exist.")
    return errors
