"""The Friday reminder (D-175): who gets it, and sending it once per person per week.

Everyone ACTIVE with a login account who must submit the current week — employed on at least
one weekday of it, the same rule as a missed week (D-75) — and hasn't submitted it yet (Not
started, Draft or Reopened). With REMINDER_AUDIENCE=all, everyone who must submit it. Only
before the week's Saturday 12:00 deadline. The schedule (launchd, `--scheduled`) sends from
Friday REMINDER_TIME until that deadline, so a Mac that was asleep at 9:00 catches up and one
that wakes on Monday doesn't remind anyone about the new week.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Exists, OuterRef

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee, User
from apps.notifications.models import EmailLog
from apps.notifications.services import messages
from apps.notifications.services.safety import recipient_problem
from apps.notifications.services.send import ALREADY_SENT, FAILED, SENT, SKIPPED, deliver
from apps.notifications.services.switch import enabled
from apps.timesheets.models import Timesheet
from apps.timesheets.services.calendar import (
    NOT_STARTED,
    active_weekdays,
    company_tz,
    deadline_for,
    week_start_for,
    week_state,
)
from apps.timesheets.services.summary import summarize
from apps.timesheets.services.weeks import STATUS_LABELS

REMINDABLE = (NOT_STARTED, Timesheet.Status.DRAFT, Timesheet.Status.REOPENED)
FRIDAY = 5  # days after the week's Sunday
WOULD_SEND = "would send"


def current_week(now):
    return week_start_for(now.astimezone(company_tz()).date())


def window(week_start):
    """(Friday REMINDER_TIME, Saturday 12:00 deadline) of the week, company time."""
    friday = week_start + timedelta(days=FRIDAY)
    opens = datetime.combine(friday, settings.REMINDER_TIME, tzinfo=company_tz())
    return opens, deadline_for(week_start, company_tz())


def in_window(now):
    opens, closes = window(current_week(now))
    return opens <= now < closes


@dataclass
class Candidate:
    employee: Employee
    state: object  # calendar.WeekState
    entered: int  # minutes worked + leave so far (Break never counts)
    has_account: bool
    outcome: str = ""

    @property
    def status_label(self):
        return STATUS_LABELS[self.state.status]

    @property
    def entered_hours(self):
        return messages.hours(self.entered)


def candidates(now, audience=None):
    """The people who get this week's reminder, by name."""
    audience = audience or settings.REMINDER_AUDIENCE
    week = current_week(now)
    if now >= deadline_for(week, company_tz()):
        return []
    people = (
        Employee.objects.filter(status=Employee.Status.ACTIVE)
        .annotate(has_account=Exists(User.objects.filter(employee=OuterRef("pk"))))
        .order_by("last_name", "first_name", "pk")
    )
    sheets = {
        s.employee_id: s
        for s in Timesheet.objects.filter(week_start=week).prefetch_related("entries")
    }
    found = []
    for person in people:
        if active_weekdays(person, week) == 0:  # not employed on a weekday of this week
            continue
        sheet = sheets.get(person.pk)
        state = week_state(person, week, sheet, now)
        if audience != "all" and state.status not in REMINDABLE:
            continue
        summary = summarize(list(sheet.entries.all()) if sheet else [], person, week)
        found.append(Candidate(person, state, summary.worked + summary.leave, person.has_account))
    return found


def reminder_email(candidate):
    person, state = candidate.employee, candidate.state
    context = {
        "week": messages.week_range(state.week_start),
        "deadline": messages.moment(state.deadline),
        "status": candidate.status_label,
        "submitted": state.status not in REMINDABLE,
        "entered": messages.hours(candidate.entered),
        "expected": messages.hours(state.expected_minutes),
        "link": messages.link("timesheet_week", state.week_start),
    }
    return messages.make(
        EmailLog.Kind.REMINDER,
        reminder_key(person, state.week_start),
        person,
        context,
        skip="" if candidate.has_account else "No login account.",
        timesheet=state.timesheet,
    )


def reminder_key(person, week_start):
    return f"reminder:{person.employee_code}:{week_start.isoformat()}"


@dataclass
class ReminderRun:
    week_start: object
    audience: str
    dry_run: bool
    people: list = field(default_factory=list)  # Candidates, each with its outcome
    off: bool = False  # NOTIFICATIONS_ENABLED is False: nothing was sent
    outside_window: bool = False  # --scheduled before Friday REMINDER_TIME or after the deadline

    def count(self, outcome):
        return sum(1 for c in self.people if c.outcome == outcome)


def send_reminders(now, *, dry_run=False, scheduled=False, actor=None, system_actor=""):
    """Remind this week's people; the same rules from the command and the admin button.

    A dry run sends and records nothing; it shows what would happen. A real run writes one
    audit row with the counts (actor = the admin, or system_actor "notifications").
    """
    audience = settings.REMINDER_AUDIENCE
    run = ReminderRun(current_week(now), audience, dry_run)
    if scheduled and not in_window(now):
        run.outside_window = True
        return run
    run.people = candidates(now, audience)
    if dry_run:
        done = set(
            EmailLog.objects.filter(
                key__in=[reminder_key(c.employee, run.week_start) for c in run.people]
            )
            .exclude(status=EmailLog.Status.FAILED)
            .values_list("key", flat=True)
        )
        for c in run.people:
            if reminder_key(c.employee, run.week_start) in done:
                c.outcome = ALREADY_SENT
            else:
                problem = not c.has_account or recipient_problem(c.employee)
                c.outcome = SKIPPED if problem else WOULD_SEND
        return run
    if not enabled():
        run.off = True
        return run
    for c in run.people:
        c.outcome = deliver(reminder_email(c))
    record(
        AuditLog.Action.NOTIFY,
        "EmailReminders",
        run.week_start.isoformat(),
        actor=actor,
        system_actor=system_actor,
        after={
            "week_start": run.week_start,
            "audience": audience,
            "sent": run.count(SENT),
            "skipped": run.count(SKIPPED),
            "failed": run.count(FAILED),
            "already_sent": run.count(ALREADY_SENT),
        },
    )
    return run
