"""Load employees into the directory from the rows of a file (Phase 2, B.7; D-203).

Upsert by employee_code, create teams, link managers in a second pass, and write one audit
row per created or changed employee or team. The whole file is validated first; any error
means nothing is imported. Admin uploads run it twice: a dry run for the preview, then the
real import with the admin as actor and the D-89 rules for that admin (D-92).

A column the file doesn't have is left as it is for someone who exists, and gets the usual
start value for someone new. An empty cell empties the value.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee, Team
from apps.directory.services.rules import cycle_members, domain_error, in_company_domain
from apps.directory.services.team_import import team_problems, upsert_team
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns

REQUIRED = {
    "employee_code": "The employee's ID. Someone with this ID is updated, a new ID is added.",
    "email": "The company address they log in with. Nobody else may have it.",
    "first_name": "",
    "last_name": "",
    "job_title": "",
}
OPTIONAL = {
    "team": "The team's name; empty = no team.",
    "department": "The team's department. Needed only for a team the app doesn't have yet.",
    "manager_code": "The manager's employee_code, in this file or in the app; empty = none.",
    "location": "",
    "hire_date": "Like 2024-01-31. Weeks before it aren't expected.",
    "end_date": "The last working day, like 2026-06-30; empty = none.",
    "expected_weekly_hours": "0.25 to 80 in quarter hours; empty = 40 for someone new, "
    "unchanged for someone who exists.",
    "status": "ACTIVE or INACTIVE; empty = ACTIVE.",
    "is_admin": "true for an HR admin, who sees and changes everything, pay included.",
    "is_payroll": "true for payroll staff.",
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
    is_admin: bool
    is_payroll: bool
    status: str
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
        for row in parsed:  # pass 1: people and teams
            employee = existing.get(row.code) or Employee(employee_code=row.code)
            for name in _PLAIN_FIELDS:
                if name in given:
                    setattr(employee, name, getattr(row, name))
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


def _rule_errors(parsed, before, employees, actor, had_admin):
    """Checks on the imported result, before anything is committed (D-89, D-90)."""
    errors = []
    looping = cycle_members(dict(Employee.objects.values_list("pk", "manager_id")))
    active = Employee.Status.ACTIVE
    for row in parsed:
        employee = employees[row.code]
        old = before.get(row.code)
        manager_code = employee.manager.employee_code if employee.manager else ""
        if employee.pk in looping:
            errors.append(f"Line {row.line}: manager_code {manager_code} makes a reporting loop.")
        if employee.hire_date and employee.end_date and employee.end_date < employee.hire_date:
            errors.append(f"Line {row.line}: end_date is before hire_date.")
        if actor is None:
            continue
        if old is None or row.email != old["email"]:
            if not in_company_domain(row.email):
                errors.append(f"Line {row.line}: {domain_error(row.email)}")
        if manager_code and (old is None or manager_code != old["manager_code"]):
            if employee.manager.status != active:
                errors.append(f"Line {row.line}: manager {manager_code} is inactive.")
        if row.code == actor.employee_code and old is not None:
            if old["is_admin"] and not employee.is_admin:
                errors.append(f"Line {row.line}: you cannot remove your own admin flag.")
            if employee.status != active:
                errors.append(f"Line {row.line}: you cannot deactivate yourself.")
        if old is not None and old["status"] == active and employee.status != active:
            if employee.reports.filter(status=active).exists():
                errors.append(
                    f"Line {row.line}: {row.code} still manages active people; "
                    "reassign their reports first."
                )
    if had_admin and not Employee.objects.filter(is_admin=True, status=active).exists():
        errors.append("The file would leave no active admin; at least one must remain.")
    return errors


def _team(row, result, who):
    if not row.team:
        return None
    team, change, _ = upsert_team(row.team, row.department, who)
    result.teams_created += change == "created"
    return team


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


# The fields that are simply copied from the file (the others need more than that).
_PLAIN_FIELDS = (
    "email", "first_name", "last_name", "job_title", "location", "hire_date", "end_date",
    "status", "is_admin", "is_payroll",
)  # fmt: skip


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
    status = cells.text("status").upper() or Employee.Status.ACTIVE
    if status not in Employee.Status.values:
        cells.refuse(f"status must be ACTIVE or INACTIVE, not {cells.text('status')!r}.")
    row = _Row(
        line=cells.line,
        code=cells.required("employee_code").upper(),
        email=email,
        first_name=cells.required("first_name"),
        last_name=cells.required("last_name"),
        job_title=cells.required("job_title"),
        team=cells.text("team"),
        department=cells.text("department"),
        manager_code=cells.text("manager_code").upper(),
        location=cells.text("location"),
        hire_date=cells.date("hire_date"),
        end_date=cells.date("end_date"),
        is_admin=cells.flag("is_admin"),
        is_payroll=cells.flag("is_payroll"),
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
