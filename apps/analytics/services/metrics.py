"""Personal dashboard metrics (FR-5, D-74–D-80).

Everything here reuses an existing rule instead of re-implementing it:
calendar.week_state (status, deadline, missed — D-34, D-75), summary.summarize (Hours worked,
Break never counted — D-41), calendar expected minutes (prorated, D-19) and payroll
split_hours (overtime — D-64), so the dashboard always agrees with the timesheet pages and
with payroll. load() runs a fixed number of queries whatever the range; the rest is pure.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from apps.payroll.services.hours import HoursSplit, split_hours
from apps.projects.models import CODE_PENDING, Project, Task
from apps.projects.services.tasks import TASK_NOT_RECORDED, charge_code
from apps.timesheets.models import PeriodApproval, TimeEntry, Timesheet
from apps.timesheets.services.calendar import (
    OUTSIDE_EMPLOYMENT,
    WeekState,
    active_weekdays,
    company_tz,
    current_period,
    employed_on,
    period_start_for,
    week_start_for,
    week_state,
)
from apps.timesheets.services.summary import WeekSummary, summarize
from apps.timesheets.services.validation import CATEGORY_LABELS

RANGES = (4, 12, 26)
DEFAULT_RANGE = 12
SUBMITTED_STATUSES = (Timesheet.Status.SUBMITTED, Timesheet.Status.APPROVED)


def range_weeks(value):
    """?weeks= → 4, 12 or 26; anything else → 12 (D-74)."""
    try:
        weeks = int(value)
    except (TypeError, ValueError):
        return DEFAULT_RANGE
    return weeks if weeks in RANGES else DEFAULT_RANGE


def week_starts(now, weeks):
    """The last `weeks` week starts (Sundays), oldest first, ending with the current week (D-74)."""
    current = week_start_for(now.astimezone(company_tz()).date())
    return [current - timedelta(weeks=i) for i in reversed(range(weeks))]


@dataclass
class WeekRow:
    employee: object
    week_start: date
    state: WeekState
    summary: WeekSummary
    entries: list
    split: HoursSplit | None  # only for SUBMITTED / APPROVED weeks (D-76)

    @property
    def sheet(self):
        return self.state.timesheet


def week_rows(employee, starts, sheets, now):
    """One row per week the person was employed in (D-19); weeks fully outside are left out."""
    rows = []
    for start in starts:
        sheet = sheets.get(start)
        state = week_state(employee, start, sheet, now)
        if state.status == OUTSIDE_EMPLOYMENT:
            continue
        entries = sheet.loaded_entries if sheet else []
        summary = summarize(entries, employee, start)
        submitted = sheet is not None and sheet.status in SUBMITTED_STATUSES
        split = split_hours(entries, summary.expected) if submitted else None
        rows.append(WeekRow(employee, start, state, summary, entries, split))
    return rows


def outcome(row, now):
    """ "on_time", "late", "missed", or None when the week doesn't count (yet) (D-75).

    A week counts once its deadline has passed and the person was employed on a weekday of
    it (D-19). Missed = never submitted (the same rule as the /timesheets/ badge); otherwise
    the first submission decides (is_late, D-52).
    """
    if row.state.is_missed:
        return "missed"
    if now < row.state.deadline or active_weekdays(row.employee, row.week_start) == 0:
        return None
    if row.sheet is None or row.sheet.submitted_at is None:
        return None
    return "late" if row.sheet.is_late else "on_time"


@dataclass
class Punctuality:
    on_time: int = 0
    late: int = 0
    missed: int = 0

    @property
    def counted(self):
        return self.on_time + self.late + self.missed

    @property
    def rate(self):
        """On-time share as a whole percent, or None when no week counts yet."""
        return round(100 * self.on_time / self.counted) if self.counted else None


def punctuality(rows, now):
    result = Punctuality()
    for row in rows:
        kind = outcome(row, now)
        if kind:
            setattr(result, kind, getattr(result, kind) + 1)
    return result


def hours_by_project(rows):
    """[(code, name, minutes)], largest first — Project work rows only. Each project is its
    own line, also two without a code yet ("Code pending", D-220)."""
    totals = {}
    for e in _project_entries(rows):
        project, minutes = totals.get(e.project.pk, (e.project, 0))
        totals[e.project.pk] = (project, minutes + e.minutes)
    ordered = sorted(totals.values(), key=lambda t: (-t[1], t[0].sort_key))
    return [(project.code_label, project.name, minutes) for project, minutes in ordered]


def _project_entries(rows):
    for row in rows:
        for e in row.entries:
            if e.category == TimeEntry.Category.PROJECT and e.project is not None:
                yield e


def _task_order(task):
    """Tasks in their admin order (Task.sort_key); "Task not recorded" (history, D-151) always
    last."""
    return (1,) if task is None else (0, *task.sort_key)


def hours_by_task(rows):
    """[(code, name, minutes)] of Project work, largest first (D-153); one line per task (by
    its id: two Code pending tasks stay two lines, code "Code pending", D-226). Entries saved
    before tasks existed are one line of their own: ("", "Task not recorded", minutes), last."""
    totals = {}
    for e in _project_entries(rows):
        totals[e.task] = totals.get(e.task, 0) + e.minutes
    ordered = sorted(totals.items(), key=lambda t: (t[0] is None, -t[1], _task_order(t[0])))
    return [
        (task.code_label, task.name, minutes) if task else ("", TASK_NOT_RECORDED, minutes)
        for task, minutes in ordered
    ]


def hours_by_charge_code(rows):
    """[(charge code, project name, task name, minutes)] of Project work, by code then task
    order (D-153, D-217). History without a task: (project code, name, "Task not recorded", m)."""
    totals = {}
    for e in _project_entries(rows):
        key = (e.project, e.task)
        totals[key] = totals.get(key, 0) + e.minutes
    ordered = sorted(totals.items(), key=lambda t: (t[0][0].sort_key, _task_order(t[0][1])))
    return [
        (charge_code(project, task), project.name, task.name if task else TASK_NOT_RECORDED, m)
        for (project, task), m in ordered
    ]


def task_chart(tasks):
    """Chart values for hours_by_task(); the "Task not recorded" bar is drawn muted. A bar is
    named by the task's code, or "Data migration (Code pending)" (D-226)."""
    return [
        {
            "label": f"{name} ({CODE_PENDING})" if code == CODE_PENDING else code or name,
            "hours": round(m / 60, 2),
            "unrecorded": not code,
        }
        for code, name, m in tasks
    ]


@dataclass
class Categories:
    rows: list = field(default_factory=list)  # [(label, minutes)] work + leave, fixed order
    break_minutes: int = 0  # shown apart: unpaid, never in a total (D-39, D-77)

    @property
    def total(self):
        return sum(minutes for _, minutes in self.rows)


def hours_by_category(rows):
    minutes = dict.fromkeys(CATEGORY_LABELS, 0)
    for row in rows:
        for e in row.entries:
            minutes[e.category] += e.minutes
    result = Categories(break_minutes=minutes.pop(TimeEntry.Category.BREAK))
    result.rows = [(CATEGORY_LABELS[c], m) for c, m in minutes.items() if m]
    return result


@dataclass
class Overtime:
    minutes: int = 0
    weeks: int = 0  # weeks with any overtime


def overtime(rows):
    """Overtime of SUBMITTED / APPROVED weeks, by the payroll rule (D-64, D-76)."""
    result = Overtime()
    for row in rows:
        if row.split and row.split.overtime:
            result.minutes += row.split.overtime
            result.weeks += 1
    return result


@dataclass
class PeriodOutcome:
    period_start: date
    status: str  # APPROVED / REJECTED / PENDING / IN_PROGRESS
    approval: PeriodApproval | None


def approval_outcomes(employee, starts, approvals, now):
    """Each pay period overlapping the range with employment; current one "in progress" (D-78)."""
    current = current_period(now)
    outcomes = []
    for period in sorted({period_start_for(start) for start in starts}):
        if not any(employed_on(employee, period + timedelta(days=i)) for i in range(14)):
            continue
        approval = approvals.get(period)
        if period == current:
            status = "IN_PROGRESS"
        else:
            status = approval.status if approval else PeriodApproval.Status.PENDING
        outcomes.append(PeriodOutcome(period, status, approval))
    return outcomes


@dataclass
class CurrentWeek:
    state: WeekState
    summary: WeekSummary
    open_until: datetime | None  # what the countdown counts to; None when closed


def current_week(employee, sheet, now):
    start = week_start_for(now.astimezone(company_tz()).date())
    state = week_state(employee, start, sheet, now)
    open_until = None
    if state.editable:
        reopened = sheet is not None and sheet.status == Timesheet.Status.REOPENED
        open_until = sheet.reopen_until if reopened else state.deadline
    entries = sheet.loaded_entries if sheet else []
    return CurrentWeek(state, summarize(entries, employee, start), open_until)


@dataclass
class Dashboard:
    employee: object
    now: datetime
    weeks: int
    starts: list
    rows: list
    current: CurrentWeek
    punctuality: Punctuality
    projects: list
    tasks: list
    charge_codes: list
    categories: Categories
    overtime: Overtime
    periods: list

    @property
    def worked(self):
        return sum(row.summary.worked for row in self.rows)

    @property
    def expected(self):
        return sum(row.summary.expected for row in self.rows)

    @property
    def outcome_counts(self):
        counts = {"APPROVED": 0, "REJECTED": 0, "PENDING": 0}
        for p in self.periods:
            if p.status in counts:
                counts[p.status] += 1
        return counts

    @property
    def is_empty(self):
        return not any(row.entries for row in self.rows)

    @property
    def chart_data(self):
        """Plain values for json_script (D-80)."""
        return {
            "weeks": [
                {
                    "label": row.week_start.strftime("%b %-d"),
                    "worked": round(row.summary.worked / 60, 2),
                    "expected": round(row.summary.expected / 60, 2),
                }
                for row in self.rows
            ],
            "projects": [
                {"label": code, "hours": round(m / 60, 2)} for code, _, m in self.projects
            ],
            "tasks": task_chart(self.tasks),
            "categories": [
                {"label": label, "hours": round(m / 60, 2)} for label, m in self.categories.rows
            ],
        }


@dataclass(frozen=True, slots=True)
class EntryFacts:
    """The parts of a TimeEntry the metrics read (summarize, split_hours, by project/task)."""

    FIELDS = ("work_date", "category", "start_time", "end_time", "minutes")

    project: object  # Project or None
    task: object  # Task or None (other categories, and project work saved before tasks)
    work_date: date
    category: str
    start_time: object
    end_time: object
    minutes: int


TASK_FIELDS = ("task_id", "task__code", "task__name", "task__sort_order")


def load_many(employees, starts):
    """Four database reads, whatever the range or the number of people (D-80, D-86):
    the weeks, their entries (with their task, D-153), the projects and the approvals.

    Each loaded Timesheet carries its entries as `sheet.loaded_entries`: a list of read-only
    EntryFacts sharing one Project (and Task) object per project (task) — far cheaper than
    model instances and a per-sheet prefetch for a large team (D-86).

    Returns ({employee id: {week_start: Timesheet}}, {employee id: {period: PeriodApproval}}).
    """
    ids = [e.pk for e in employees]
    sheets, approvals, by_id = {}, {}, {}
    for sheet in Timesheet.objects.filter(employee_id__in=ids, week_start__in=starts):
        sheet.loaded_entries = []
        sheets.setdefault(sheet.employee_id, {})[sheet.week_start] = sheet
        by_id[sheet.pk] = sheet
    if by_id:
        projects = Project.objects.in_bulk()
        tasks = {None: None}
        entries = (
            TimeEntry.objects.counted()  # never hours after the last working day (D-213)
            .filter(timesheet__employee_id__in=ids, timesheet__week_start__in=starts)
            .order_by("pk")
            .values_list("timesheet_id", "project_id", *TASK_FIELDS, *EntryFacts.FIELDS)
        )
        for sheet_id, project_id, task_id, code, name, order, *facts in entries:
            if task_id not in tasks:  # the fields the metrics read, joined into this query
                tasks[task_id] = Task(pk=task_id, code=code, name=name, sort_order=order)
            facts = EntryFacts(projects.get(project_id), tasks[task_id], *facts)
            by_id[sheet_id].loaded_entries.append(facts)
    periods = {period_start_for(start) for start in starts}
    decisions = PeriodApproval.objects.filter(
        employee_id__in=ids, period_start__in=periods
    ).select_related("approver")
    for approval in decisions:
        approvals.setdefault(approval.employee_id, {})[approval.period_start] = approval
    return sheets, approvals


def load(employee, starts):
    sheets, approvals = load_many([employee], starts)
    return sheets.get(employee.pk, {}), approvals.get(employee.pk, {})


def dashboard_for(employee, weeks, now):
    """Everything the dashboard parts show, for one employee (D-79)."""
    starts = week_starts(now, weeks)
    sheets, approvals = load(employee, starts)
    rows = week_rows(employee, starts, sheets, now)
    return Dashboard(
        employee=employee,
        now=now,
        weeks=weeks,
        starts=starts,
        rows=rows,
        current=current_week(employee, sheets.get(starts[-1]), now),
        punctuality=punctuality(rows, now),
        projects=hours_by_project(rows),
        tasks=hours_by_task(rows),
        charge_codes=hours_by_charge_code(rows),
        categories=hours_by_category(rows),
        overtime=overtime(rows),
        periods=approval_outcomes(employee, starts, approvals, now),
    )
