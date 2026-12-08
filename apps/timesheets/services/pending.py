"""Who still has to approve, per manager (Change 9, D-143): the "Pending approvals by manager"
page for payroll and HR. Read only; built on the same rows and rule as Approvals
(company_period_rows, decision_blockers in approvals.py). Split from approvals.py (D-173)."""

from dataclasses import dataclass, field
from datetime import date

from django.db.models import Min

from apps.directory.models import Employee
from apps.timesheets.models import PeriodApproval, Timesheet
from apps.timesheets.services.approvals import (
    approvable_employees,
    company_period_rows,
    must_be_approved,
)
from apps.timesheets.services.calendar import (
    approval_deadline_for,
    company_tz,
    period_ended,
    period_start_for,
    recent_periods,
)
from apps.timesheets.services.changes import open_request_count


def person_state(row):
    """Where a not-yet-approved person stands, in words, for payroll and HR."""
    required = [w for w in row.weeks if w.required]
    if any(w.open_request for w in row.weeks):
        return "Change request open"
    reopened = [w for w in required if w.state.status == Timesheet.Status.REOPENED]
    if reopened:
        until = min(w.sheet.reopen_until for w in reopened).astimezone(company_tz())
        return f"Reopened until {until:%a %b %-d, %-I:%M %p}"
    if any(w.state.status == Timesheet.Status.LOCKED for w in required):
        return "Locked – not submitted"
    if any(w.state.status in (Timesheet.Status.DRAFT, "NOT_STARTED") for w in required):
        return "Not submitted yet"
    return "Submitted"


@dataclass
class ManagerGroup:
    """One approver's part of the period: everyone they must approve, and who is still open."""

    approver: Employee | None  # None: staff with no manager, approved by an admin (D-11)
    pending: list = field(default_factory=list)  # [(PeriodRow, state)], by name
    total: int = 0

    @property
    def label(self):
        if self.approver is None:
            return "HR / admins"
        return f"{self.approver.first_name} {self.approver.last_name}"

    @property
    def team(self):
        team = self.approver.team if self.approver else None
        return team.name if team else ""

    @property
    def done(self):
        return not self.pending


@dataclass
class PendingReport:
    period_start: date
    deadline: object
    overdue: bool  # the approval deadline has passed: pending people are Overdue (D-133)
    groups: list  # ManagerGroup, by approver name

    @property
    def open_groups(self):
        return [g for g in self.groups if not g.done]

    @property
    def required(self):
        return sum(g.total for g in self.groups)

    @property
    def approved(self):
        return self.required - sum(len(g.pending) for g in self.groups)

    @property
    def managers_done(self):
        return sum(g.done for g in self.groups)


def pending_by_manager(period_start, now):
    """Who still has people to approve in the period — the same rows and rule as Approvals
    (company_period_rows, decision_blockers). Read only (D-143)."""
    groups = {}
    for row in company_period_rows(period_start, now):
        manager = row.employee.manager
        group = groups.setdefault(row.employee.manager_id, ManagerGroup(manager))
        group.total += 1
        if row.status != PeriodApproval.Status.APPROVED:
            group.pending.append((row, person_state(row)))
    deadline = approval_deadline_for(period_start)
    ordered = sorted(groups.values(), key=lambda g: (g.approver is None, g.label))
    return PendingReport(period_start, deadline, now >= deadline, ordered)


@dataclass
class Waiting:
    """What is waiting for one approver: the Dashboard's "Waiting for you" tile (D-177)."""

    approvals: int  # people not approved yet, counted once per finished pay period
    periods: int  # in how many pay periods
    oldest: date | None  # the oldest pay period with someone waiting
    requests: int  # open change requests to handle


def first_known_period():
    """The oldest pay period the app has a timesheet or an approval for, or None: periods from
    before the app was in use are never "waiting" (as payroll lists periods, D-138)."""
    known = [
        Timesheet.objects.aggregate(first=Min("week_start"))["first"],
        PeriodApproval.objects.aggregate(first=Min("period_start"))["first"],
    ]
    known = [period_start_for(day) for day in known if day]
    return min(known, default=None)


def waiting_for(viewer, now):
    """People `viewer` approves who are not approved yet in a finished pay period — every
    period of the list the Approvals page offers (calendar.recent_periods) whose last day has
    passed, from the first period the app has data for — and the open change requests in
    their inbox. The same people as the Approvals
    page: approvals.approvable_employees and approvals.must_be_approved."""
    first = first_known_period()
    finished = [p for p in recent_periods(now) if period_ended(p, now) and first and p >= first]
    people = list(approvable_employees(viewer))
    approved = set(
        PeriodApproval.objects.filter(
            employee__in=people,
            period_start__in=finished,
            status=PeriodApproval.Status.APPROVED,
        ).values_list("employee_id", "period_start")
    )
    count, periods = 0, []
    for period in finished:
        open_people = [
            e for e in must_be_approved(people, period) if (e.pk, period) not in approved
        ]
        if open_people:
            count += len(open_people)
            periods.append(period)
    return Waiting(count, len(periods), min(periods, default=None), open_request_count(viewer))
