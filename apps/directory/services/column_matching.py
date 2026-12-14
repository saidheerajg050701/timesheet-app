"""Match a company's own employee file to the import's fields (Change 18, D-210).

HR says which column of the file holds which field — or the saved matching and the usual names
propose it — and apply() turns the file's lines into the rows importer.import_employees reads:
full names split, dates read the way the column writes them. Every rule about the values
themselves (required, duplicates, managers, domain, leavers …) stays in the importer.
"""

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import ImportMatching
from apps.directory.services.file_values import (
    ORDERS,
    NotADate,
    column_order,
    needs_order,
    split_name,
    to_date,
)
from apps.directory.services.uploads import LINE, ImportRefused, column_name

KIND = "employees"
IGNORE = ""
FIELDS = {  # field: what HR sees in the list
    "full_name": "Full name",
    "first_name": "First name",
    "last_name": "Last name",
    "employee_code": "User ID (employee code)",
    "email": "Email",
    "hire_date": "Start date (working from)",
    "manager_code": "Manager's user ID",
    "team": "Team",
    "department": "Department",
    "job_title": "Job title",
    "end_date": "End date (last working day)",
    "status": "Status",
    "location": "Work location",
    "expected_weekly_hours": "Weekly hours",
}
REQUIRED = ("employee_code", "email", "hire_date")  # and a name: full, or first + last
DATES = ("hire_date", "end_date")
# Usual headings, as column_name() writes them, for a first guess.
USUAL = {
    "full_name": {"name", "full_name", "employee_name", "fullname", "display_name"},
    "first_name": {"first_name", "firstname", "given_name", "forename", "first"},
    "last_name": {"last_name", "lastname", "surname", "family_name", "last"},
    "employee_code": {
        "employee_code", "user_id", "userid", "employee_id", "employee_number", "staff_id",
        "emp_id", "id", "personnel_number",
    },
    "email": {"email", "e_mail", "email_address", "work_email", "mail"},
    "hire_date": {
        "hire_date", "working_from", "start_date", "started", "date_of_joining", "joined",
        "joining_date", "employment_start", "start",
    },
    "manager_code": {
        "manager_code", "manager_id", "manager_user_id", "reports_to", "manager", "line_manager",
        "supervisor_id",
    },
    "team": {"team", "team_name", "group"},
    "department": {"department", "dept", "division"},
    "job_title": {"job_title", "title", "position", "role", "job"},
    "end_date": {
        "end_date", "leaving_date", "last_working_day", "last_day", "termination_date",
        "end", "exit_date", "leave_date",
    },
    "status": {"status", "employment_status", "employee_status", "state"},
    "location": {"location", "work_location", "office", "site", "city"},
    "expected_weekly_hours": {"expected_weekly_hours", "weekly_hours", "hours_per_week", "hours"},
}  # fmt: skip
SAMPLES = 3


@dataclass
class Applied:
    """The file as the importer reads it, or the question that must be answered first."""

    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    ignored: list = field(default_factory=list)  # headings matched to nothing
    question: dict | None = None  # {"field", "heading", "example"}: day or month first?
    names: list = field(default_factory=list)  # [(line, full name, first, last)]
    orders: dict = field(default_factory=dict)  # {field: order used}


def saved_matching():
    return ImportMatching.objects.filter(kind=KIND).first()


def propose(headings, saved=None):
    """[field or IGNORE] for each heading: the saved matching first, then the usual names;
    each field at most once."""
    known = saved.columns if saved else {}
    chosen, taken = [], set()
    for heading in headings:
        name = column_name(heading)
        guess = known.get(name)
        if guess is None:
            guess = next((f for f, names in USUAL.items() if name in names), IGNORE)
        if guess in taken:
            guess = IGNORE
        taken.add(guess)
        chosen.append(guess if guess in FIELDS or guess == IGNORE else IGNORE)
    return chosen


def problems(headings, matching):
    """Why this matching can't be used (empty when it can)."""
    errors = []
    used = {}
    for heading, chosen in zip(headings, matching, strict=True):
        if chosen and chosen in used:
            errors.append(
                f'"{FIELDS[chosen]}" is chosen for two columns: "{used[chosen]}" and "{heading}".'
            )
        used.setdefault(chosen, heading)
    for needed in REQUIRED:
        if needed not in used:
            errors.append(f'Choose the column that holds "{FIELDS[needed]}".')
    halves = {"first_name", "last_name"} & set(used)
    if "full_name" in used and halves:
        errors.append('Choose either "Full name" or "First name" and "Last name", not both.')
    elif "full_name" not in used and halves != {"first_name", "last_name"}:
        errors.append("Choose the column with the full name, or the two with first and last name.")
    return errors


def apply(sheet, matching, orders=None):
    """The rows importer.import_employees reads, from a file and a usable matching. `orders`
    ({field: DAY_FIRST|MONTH_FIRST}) says how dates are written where the file can't show it.
    Raises ImportRefused with every line's problem."""
    orders = dict(orders or {})
    result = Applied()
    where = {chosen: index for index, chosen in enumerate(matching) if chosen}
    result.ignored = [
        h for h, chosen in zip(sheet.headings, matching, strict=True) if h and not chosen
    ]
    errors = []
    for name in DATES:
        if name not in where:
            continue
        values = [cells[where[name]] for _, cells in sheet.rows if cells[where[name]].strip()]
        found, conflict = column_order(values)
        heading = sheet.headings[where[name]]
        if conflict:
            errors.append(
                f'"{heading}" writes its dates both day first and month first; use one way.'
            )
        elif found:
            orders[name] = found
        elif example := needs_order(values):
            if orders.get(name) not in ORDERS:
                result.question = {"field": name, "heading": heading, "example": example}
                return result
    if errors:
        raise ImportRefused(errors)
    result.orders = {name: orders[name] for name in DATES if name in where and name in orders}
    columns = [c for c in where if c != "full_name"]
    if "full_name" in where:
        columns += ["first_name", "last_name"]
    result.columns = columns
    for line, cells in sheet.rows:
        row = {LINE: line}
        for name, index in where.items():
            value = " ".join(cells[index].split())
            if name == "full_name":
                if not value:
                    continue  # the importer says first_name and last_name are required
                try:
                    row["first_name"], row["last_name"] = split_name(value)
                    result.names.append((line, value, row["first_name"], row["last_name"]))
                except ValueError:
                    errors.append(f'Line {line}: "{value}" needs a first and a last name.')
            elif name in DATES and value:
                try:
                    row[name] = to_date(value, orders.get(name)).isoformat()
                except NotADate:
                    errors.append(f'Line {line}: {FIELDS[name]} "{value}" is not a date.')
            else:
                row[name] = value
        result.rows.append({**{c: "" for c in columns}, **row})
    if errors:
        raise ImportRefused(errors)
    return result


def save(actor, headings, matching, orders):
    """Remember this matching for the next file, audited (only when it changed)."""
    columns = {column_name(h): chosen for h, chosen in zip(headings, matching, strict=True) if h}
    with transaction.atomic():
        saved = ImportMatching.objects.select_for_update().filter(kind=KIND).first()
        before = {"columns": saved.columns, "orders": saved.orders} if saved else None
        after = {"columns": {**(saved.columns if saved else {}), **columns}, "orders": orders}
        if saved and before == after:
            return saved
        saved = saved or ImportMatching(kind=KIND)
        saved.columns, saved.orders = after["columns"], after["orders"]
        saved.saved_by, saved.saved_at = actor, timezone.now()
        saved.save()
        action = AuditLog.Action.UPDATE if before else AuditLog.Action.CREATE
        record(action, "ImportMatching", KIND, actor=actor, before=before, after=after)
    return saved
