"""Match an uploaded file's columns to an import's fields (Change 18, D-210; every kind since
Change 22, D-229).

HR says which column of the file holds which field — or the saved matching and the usual names
propose it — and apply() turns the file's lines into the rows that kind's import reads: dates
read the way the column writes them (asked when the file can't show it), and for the people file
full names split. Each kind has a Spec: its fields with the labels HR sees, the required ones,
the usual headings and its date columns. A file whose every column is known — its field's own
name, or the matching saved last time — needs no matching page (recognised()). Every rule about
the values themselves stays in each kind's own import service.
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

IGNORE = ""
SAMPLES = 3


@dataclass(frozen=True)
class Spec:
    """What matching knows about one kind of file."""

    kind: str
    fields: dict  # field: what HR sees in the list
    required: tuple
    usual: dict  # field: {headings as column_name writes them}, for a first guess
    dates: tuple = ()
    people: bool = False  # the people file: a full name, or first and last; spaces tidied
    needed: str = ""  # what the matching page says is needed


PEOPLE = Spec(
    kind="employees",
    fields={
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
    },
    required=("employee_code", "email", "hire_date"),  # and a name: full, or first + last
    usual={
        "full_name": {"name", "full_name", "employee_name", "fullname", "display_name"},
        "first_name": {"first_name", "firstname", "given_name", "forename", "first"},
        "last_name": {"last_name", "lastname", "surname", "family_name", "last"},
        "employee_code": {
            "employee_code",
            "user_id",
            "userid",
            "employee_id",
            "employee_number",
            "staff_id",
            "emp_id",
            "id",
            "personnel_number",
        },
        "email": {"email", "e_mail", "email_address", "work_email", "mail"},
        "hire_date": {
            "hire_date",
            "working_from",
            "start_date",
            "started",
            "date_of_joining",
            "joined",
            "joining_date",
            "employment_start",
            "start",
        },
        "manager_code": {
            "manager_code",
            "manager_id",
            "manager_user_id",
            "reports_to",
            "manager",
            "line_manager",
            "supervisor_id",
        },
        "team": {"team", "team_name", "group"},
        "department": {"department", "dept", "division"},
        "job_title": {"job_title", "title", "position", "role", "job"},
        "end_date": {
            "end_date",
            "leaving_date",
            "last_working_day",
            "last_day",
            "termination_date",
            "end",
            "exit_date",
            "leave_date",
        },
        "status": {"status", "employment_status", "employee_status", "state"},
        "location": {"location", "work_location", "office", "site", "city"},
        "expected_weekly_hours": {
            "expected_weekly_hours",
            "weekly_hours",
            "hours_per_week",
            "hours",
        },
    },  # fmt: skip
    dates=("hire_date", "end_date"),
    people=True,
    needed="Needed: the user ID, the email, the start date, and the full name — or first and last "
    'name. A full name is split into first and last name ("Last, First" by the comma). HR admin '
    "and payroll roles are never taken from a file: they are set on the employee's page.",
)
SPECS = {
    spec.kind: spec
    for spec in (
        PEOPLE,
        Spec(
            kind="teams",
            fields={"team": "Team", "department": "Department"},
            required=("team", "department"),
            usual={
                "team": {"team", "team_name", "name", "group"},
                "department": {"department", "dept", "division"},
            },
            needed="Needed: the team and its department.",
        ),
        Spec(
            kind="projects",
            fields={
                "name": "Project name",
                "code": "Project code",
                "active": "Active (open)",
                "budget": "Budget (USD)",
                "costs_from": "Costs count from",
                "allowed_tasks": "Allowed tasks (task codes)",
            },
            required=("name",),
            usual={
                "name": {"name", "project", "project_name", "title"},
                "code": {"code", "project_code", "project_id", "project_number"},
                "active": {"active", "open", "is_active"},
                "budget": {"budget", "budget_usd"},
                "costs_from": {"costs_from", "costs_since", "budget_from"},
                "allowed_tasks": {"allowed_tasks", "tasks", "task_codes"},
            },
            dates=("costs_from",),
            needed="Needed: the project's name.",
        ),
        Spec(
            kind="tasks",
            fields={
                "name": "Task name",
                "code": "Task code",
                "description": "Description",
                "standard": "Standard (every new project starts with it)",
                "active": "Active (open)",
            },
            required=("name",),
            usual={
                "name": {"name", "task", "task_name"},
                "code": {"code", "task_code"},
                "description": {"description", "details"},
                "standard": {"standard", "on_every_project"},
                "active": {"active", "open", "is_active"},
            },
            needed="Needed: the task's name.",
        ),
        Spec(
            kind="pay",
            fields={
                "employee_code": "Employee ID",
                "pay_type": "Pay type (SALARIED or HOURLY)",
                "annual_salary": "Annual salary (USD)",
                "hourly_rate": "Hourly rate (USD)",
                "effective_from": "Effective from",
            },
            required=("employee_code", "pay_type", "effective_from"),
            usual={
                "employee_code": {
                    "employee_code",
                    "employee_id",
                    "user_id",
                    "emp_id",
                    "staff_id",
                    "id",
                },
                "pay_type": {"pay_type", "type", "pay_basis"},
                "annual_salary": {"annual_salary", "salary", "yearly_salary"},
                "hourly_rate": {"hourly_rate", "rate", "hourly"},
                "effective_from": {
                    "effective_from",
                    "effective_date",
                    "valid_from",
                    "from",
                    "start_date",
                },
            },  # fmt: skip
            dates=("effective_from",),
            needed="Needed: the employee ID, the pay type and the date it applies from.",
        ),
    )
}


def spec_for(kind):
    return SPECS[kind]


@dataclass
class Applied:
    """The file as the import reads it, or the question that must be answered first."""

    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    ignored: list = field(default_factory=list)  # headings matched to nothing
    question: dict | None = None  # {"field", "heading", "example"}: day or month first?
    names: list = field(default_factory=list)  # [(line, full name, first, last)]
    orders: dict = field(default_factory=dict)  # {field: order used}


def saved_matching(spec):
    return ImportMatching.objects.filter(kind=spec.kind).first()


def _guess(spec, heading, known):
    name = column_name(heading)
    if name in known:
        return known[name], True
    if name in spec.fields:
        return name, True
    return next((f for f, names in spec.usual.items() if name in names), IGNORE), False


def propose(spec, headings, saved=None):
    """[field or IGNORE] for each heading: the saved matching first, then the field's own name,
    then the usual names; each field at most once."""
    known = saved.columns if saved else {}
    chosen, taken = [], set()
    for heading in headings:
        guess, _ = _guess(spec, heading, known)
        if guess in taken:
            guess = IGNORE
        taken.add(guess)
        chosen.append(guess if guess in spec.fields or guess == IGNORE else IGNORE)
    return chosen


def recognised(spec, headings, saved=None):
    """Is every column known — its field's own name, or the saved matching (also a column saved
    as "Ignore") — so that no matching page is needed (D-229)? A guess from the usual names is
    confirmed by HR first."""
    known = saved.columns if saved else {}
    return all(h and _guess(spec, h, known)[1] for h in headings)


def problems(spec, headings, matching):
    """Why this matching can't be used (empty when it can)."""
    errors = []
    used = {}
    for heading, chosen in zip(headings, matching, strict=True):
        if chosen and chosen in used:
            errors.append(
                f'"{spec.fields[chosen]}" is chosen for two columns: "{used[chosen]}" and '
                f'"{heading}".'
            )
        used.setdefault(chosen, heading)
    for needed in spec.required:
        if needed not in used:
            errors.append(f'Choose the column that holds "{spec.fields[needed]}".')
    if spec.people:
        halves = {"first_name", "last_name"} & set(used)
        if "full_name" in used and halves:
            errors.append('Choose either "Full name" or "First name" and "Last name", not both.')
        elif "full_name" not in used and halves != {"first_name", "last_name"}:
            errors.append(
                "Choose the column with the full name, or the two with first and last name."
            )
    return errors


def apply(spec, sheet, matching, orders=None):
    """The rows the kind's import reads, from a file and a usable matching. `orders`
    ({field: DAY_FIRST|MONTH_FIRST}) says how dates are written where the file can't show it.
    Raises ImportRefused with every line's problem."""
    orders = dict(orders or {})
    result = Applied()
    where = {chosen: index for index, chosen in enumerate(matching) if chosen}
    result.ignored = [
        h for h, chosen in zip(sheet.headings, matching, strict=True) if h and not chosen
    ]
    errors = []
    for name in spec.dates:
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
    result.orders = {name: orders[name] for name in spec.dates if name in where and name in orders}
    columns = [c for c in where if c != "full_name"]
    if "full_name" in where:
        columns += ["first_name", "last_name"]
    result.columns = columns
    for line, cells in sheet.rows:
        row = {LINE: line}
        for name, index in where.items():
            value = " ".join(cells[index].split()) if spec.people else cells[index].strip()
            if name == "full_name":
                if not value:
                    continue  # the importer says first_name and last_name are required
                try:
                    row["first_name"], row["last_name"] = split_name(value)
                    result.names.append((line, value, row["first_name"], row["last_name"]))
                except ValueError:
                    errors.append(f'Line {line}: "{value}" needs a first and a last name.')
            elif name in spec.dates and value:
                try:
                    row[name] = to_date(value, orders.get(name)).isoformat()
                except NotADate:
                    errors.append(f'Line {line}: {spec.fields[name]} "{value}" is not a date.')
            else:
                row[name] = value
        result.rows.append({**{c: "" for c in columns}, **row})
    if errors:
        raise ImportRefused(errors)
    return result


def save(actor, kind, headings, matching, orders):
    """Remember this matching for the kind's next file, audited (only when it changed)."""
    columns = {column_name(h): chosen for h, chosen in zip(headings, matching, strict=True) if h}
    with transaction.atomic():
        saved = ImportMatching.objects.select_for_update().filter(kind=kind).first()
        before = {"columns": saved.columns, "orders": saved.orders} if saved else None
        after = {"columns": {**(saved.columns if saved else {}), **columns}, "orders": orders}
        if saved and before == after:
            return saved
        saved = saved or ImportMatching(kind=kind)
        saved.columns, saved.orders = after["columns"], after["orders"]
        saved.saved_by, saved.saved_at = actor, timezone.now()
        saved.save()
        action = AuditLog.Action.UPDATE if before else AuditLog.Action.CREATE
        record(action, "ImportMatching", kind, actor=actor, before=before, after=after)
    return saved
