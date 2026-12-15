"""Each email's recipients, subject and plain-text + HTML body, from templates (D-175).

The builders run after the action has committed (send.queue) and read what was saved, mostly
the action's own audit row, which holds the numbers as they were decided. Dates and times are
company time. No pay, rates or costs ever appear in an email.
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.models import AccountLink, Employee
from apps.directory.services.permissions import approvers_for
from apps.notifications.models import EmailLog
from apps.notifications.services.changes import compare, reopening
from apps.notifications.services.send import Email
from apps.timesheets.models import ChangeRequest, PeriodApproval, Timesheet
from apps.timesheets.services.calendar import company_tz, pay_period_for, period_end_for
from apps.timesheets.services.summary import summarize
from apps.timesheets.services.weeks import entries_snapshot

Kind = EmailLog.Kind

# --- formatting -----------------------------------------------------------------------------


def hours(minutes):
    return f"{minutes / 60:.2f} h"


def date_range(first, last):
    if first.year == last.year:
        return f"{first:%a %b %-d} – {last:%a %b %-d, %Y}"
    return f"{first:%a %b %-d, %Y} – {last:%a %b %-d, %Y}"


def week_range(week_start):
    return date_range(week_start, week_start + timedelta(days=6))


def period_range(period_start):
    return date_range(period_start, period_end_for(period_start))


def moment(value):
    """ "Sat Nov 7, 2026, 12:00 PM CST" in company time; audit rows hold ISO text."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return f"{value.astimezone(company_tz()):%a %b %-d, %Y, %-I:%M %p %Z}"


def link(name, *args):
    return settings.SITE_URL.rstrip("/") + reverse(name, args=args)


def full_name(employee):
    return f"{employee.first_name} {employee.last_name}"


# --- rendering ------------------------------------------------------------------------------


def subject_for(kind, c):
    match kind:
        case Kind.REMINDER if c.get("submitted"):
            return f"Your timesheet for {c['week']} is submitted"
        case Kind.REMINDER:
            return f"Reminder: submit your timesheet for {c['week']} by Saturday 12:00 PM"
        case Kind.SUBMITTED:
            return f"Submitted: your timesheet for {c['week']}"
        case Kind.TEAM_SUBMITTED:
            return f"{c['employee_name']} submitted the timesheet for {c['week']}"
        case Kind.RESUBMITTED:
            return f"{c['employee_name']} edited and resubmitted the timesheet for {c['week']}"
        case Kind.APPROVED:
            return f"Approved: your pay period {c['period']}"
        case Kind.REJECTED:
            return f"Changes needed: your pay period {c['period']} was rejected"
        case Kind.UNLOCKED:
            return f"Unlocked: your timesheet for {c['week']} until {c['until']}"
        case Kind.CHANGE_REQUEST:
            return f"{c['employee_name']} asked for a change to the week of {c['week']}"
        case Kind.EDITED:
            return f"{c['editor_name']} edited your timesheet for {c['week']}"
        case Kind.INVITATION:
            return "Your invitation to Timesheets"
        case Kind.RESET:
            return "Reset your Timesheets password"
        case Kind.LOGIN_LINK:
            return "Create your Timesheets login"
        case Kind.HAS_LOGIN:
            return "You already have a Timesheets login"
        case Kind.ROLE_LOGIN:
            return f"New Timesheets login with the {c['roles']} role: {c['person']}"
        case Kind.PROJECT_ADDED:
            return f"New project to review: {c['project']}"
        case Kind.TASK_ADDED:
            if c["allowed"]:
                return f"Task now allowed on {c['project']}: {c['task']}"
            return f"New task to review: {c['task']}"
    raise ValueError(f"Unknown email kind {kind!r}")


def render(kind, context):
    """(subject, text, html) of one email."""
    context = {**context, "kind": kind}
    context["subject"] = subject_for(kind, context)
    name = f"notifications/email/{kind.lower()}"
    return (
        context["subject"],
        render_to_string(f"{name}.txt", context),
        render_to_string(f"{name}.html", context),
    )


def make(kind, key, recipient, context, *, skip="", **related):
    subject, text, html = render(kind, {**context, "first_name": recipient.first_name})
    return Email(kind, key, recipient, subject, text, html, skip=skip, **related)


def changes_context(before, after):
    changes = compare(before, after)
    as_text = [
        [{"label": c.label, "before": hours(c.before), "after": hours(c.after)} for c in part]
        for part in (changes.days, changes.rows)
    ]
    return {"days": as_text[0], "rows": as_text[1], "unchanged": changes.unchanged}


# --- the builders, one per event (called after commit by send.queue) --------------------------


def submitted_emails(audit_pk, resubmitted):
    """SUBMITTED to the employee; TEAM_SUBMITTED, or RESUBMITTED after an unlock or a
    rejection, to their approver(s)."""
    row = AuditLog.objects.get(pk=audit_pk)
    sheet = Timesheet.objects.select_related("employee__manager").get(pk=row.entity_id)
    employee, after = sheet.employee, row.after
    period_start = pay_period_for(sheet.week_start, settings.PAY_PERIOD_ANCHOR)[0]
    facts = {
        "week": week_range(sheet.week_start),
        "worked": hours(after["worked_minutes"]),
        "leave": hours(after["leave_minutes"]),
        "total": hours(after["worked_minutes"] + after["leave_minutes"]),
        "late": after["is_late"],
        "submitted_at": moment(after["submitted_at"]),
    }
    own = {**facts, "resubmitted": resubmitted, "link": link("timesheet_week", sheet.week_start)}
    emails = [make(Kind.SUBMITTED, f"submitted:{row.pk}", employee, own, timesheet=sheet)]
    team = {
        **facts,
        "employee_name": full_name(employee),
        "link": link("approval_detail", period_start, employee.employee_code),
    }
    kind = Kind.TEAM_SUBMITTED
    if resubmitted:
        kind = Kind.RESUBMITTED
        team |= resubmission_context(sheet)
    for approver in approvers_for(employee):
        key = f"{kind.lower()}:{row.pk}:{approver.employee_code}"
        emails.append(make(kind, key, approver, team, timesheet=sheet))
    return emails


def resubmission_context(sheet):
    """What changed since the week was reopened, and the request or rejection it answers."""
    now_rows = entries_snapshot(sheet.entries.select_related("project", "task"))
    reopened = reopening(sheet)
    then = reopened.entries_then if reopened and reopened.entries_then is not None else now_rows
    context = changes_context(then, now_rows)
    if reopened is not None:
        context["answers"] = {
            "by_rejection": reopened.by_rejection,
            "who": full_name(reopened.who) if reopened.who else "",
            "reason": reopened.reason,
            "note": reopened.note,
        }
    return context


def approved_emails(audit_pk):
    """APPROVED to the employee: both weeks, the total, who approved and when (D-141: a locked
    week approved without the employee's submission says so)."""
    row = AuditLog.objects.select_related("actor").get(pk=audit_pk)
    approval = PeriodApproval.objects.select_related("employee").get(pk=row.entity_id)
    employee, after = approval.employee, row.after
    decided = after.get("weeks", {})
    not_submitted = set(after.get("not_submitted_by_employee", []))
    starts = pay_period_for(approval.period_start, settings.PAY_PERIOD_ANCHOR)[1:]
    sheets = {
        s.week_start: s
        for s in Timesheet.objects.filter(
            employee=employee, week_start__in=starts
        ).prefetch_related("entries")
    }
    weeks = []
    for start in starts:
        sheet = sheets.get(start)
        if sheet is None or start.isoformat() not in decided:  # not a required week (D-56)
            continue
        summary = summarize(list(sheet.entries.all()), employee, start)
        weeks.append(
            {
                "range": week_range(start),
                "worked": hours(summary.worked),
                "leave": hours(summary.leave),
                "total": hours(summary.worked + summary.leave),
                "not_submitted": start.isoformat() in not_submitted,
            }
        )
    context = {
        "period": period_range(approval.period_start),
        "weeks": weeks,
        "worked": hours(after["worked_minutes"]),
        "leave": hours(after["leave_minutes"]),
        "total": hours(after["worked_minutes"] + after["leave_minutes"]),
        "approver_name": full_name(row.actor),
        "approved_at": moment(row.created_at),
        "link": link("timesheets"),
    }
    key = f"approved:{row.pk}"
    return [
        make(Kind.APPROVED, key, employee, context, period_start=approval.period_start),
    ]


def rejected_emails(audit_pk):
    """REJECTED to the employee: the comment and how long each week is open to fix it."""
    row = AuditLog.objects.select_related("actor").get(pk=audit_pk)
    approval = PeriodApproval.objects.select_related("employee").get(pk=row.entity_id)
    reopened = sorted((row.after or {}).get("reopen_until", {}).items())
    weeks = [
        {"range": week_range(datetime.fromisoformat(week).date()), "until": moment(until)}
        for week, until in reopened
    ]
    first_week = datetime.fromisoformat(reopened[0][0]).date() if reopened else None
    context = {
        "period": period_range(approval.period_start),
        "approver_name": full_name(row.actor),
        "comment": row.after.get("comment", ""),
        "weeks": weeks,
        "link": link("timesheet_week", first_week) if first_week else link("timesheets"),
    }
    key = f"rejected:{row.pk}"
    return [
        make(Kind.REJECTED, key, approval.employee, context, period_start=approval.period_start)
    ]


def unlocked_emails(audit_pk):
    """UNLOCKED to the employee: open until when, and the manager's note."""
    row = AuditLog.objects.select_related("actor", "change_request").get(pk=audit_pk)
    sheet = Timesheet.objects.select_related("employee").get(pk=row.entity_id)
    request = row.change_request
    own_request = request is not None and request.requester_id == sheet.employee_id
    context = {
        "week": week_range(sheet.week_start),
        "until": moment(row.after["reopen_until"]),
        "manager_name": full_name(row.actor),
        "note": request.resolution if request else "",
        "request_reason": request.reason if own_request else "",
        "link": link("timesheet_week", sheet.week_start),
    }
    return [
        make(
            Kind.UNLOCKED,
            f"unlocked:{row.pk}",
            sheet.employee,
            context,
            timesheet=sheet,
            change_request=request,
        )
    ]


def change_request_emails(request_pk):
    """CHANGE_REQUEST to the approver(s): who asked, for which week, and why."""
    request = ChangeRequest.objects.select_related("timesheet__employee__manager").get(
        pk=request_pk
    )
    sheet = request.timesheet
    employee = sheet.employee
    context = {
        "employee_name": full_name(employee),
        "week": week_range(sheet.week_start),
        "reason": request.reason,
        "raised_at": moment(request.created_at),
        "link": link("request_detail", request.pk),
    }
    return [
        make(
            Kind.CHANGE_REQUEST,
            f"change_request:{request.pk}:{approver.employee_code}",
            approver,
            context,
            timesheet=sheet,
            change_request=request,
        )
        for approver in approvers_for(employee)
    ]


def edited_emails(audit_pk):
    """EDITED to the employee: their approver changed the week (Edit directly on a change
    request, or the edit from Approvals, D-140) — hours before → after."""
    row = AuditLog.objects.select_related("actor", "change_request").get(pk=audit_pk)
    sheet = Timesheet.objects.select_related("employee").get(pk=row.entity_id)
    request = row.change_request
    context = {
        "editor_name": full_name(row.actor),
        "week": week_range(sheet.week_start),
        "from_approvals": (row.after or {}).get("via") == "approvals",
        "request_reason": request.reason if request else "",
        "note": request.resolution if request else "",
        "link": link("timesheet_week", sheet.week_start),
        **changes_context(row.before.get("entries", []), row.after.get("entries", [])),
    }
    return [
        make(
            Kind.EDITED,
            f"edited:{row.pk}",
            sheet.employee,
            context,
            timesheet=sheet,
            change_request=request,
        )
    ]


# --- one-time links (Change 16, D-197): no role, no pay, and the link only here ---------------


def _link_email(kind, link_pk, address, token):
    link_row = AccountLink.objects.select_related("employee").get(pk=link_pk)
    context = {
        "link": link(address, token),
        "address": link_row.email,
        "until": moment(link_row.expires_at),
    }
    return [make(kind, f"account-link:{link_row.pk}", link_row.employee, context)]


def invitation_emails(link_pk, token):
    return _link_email(Kind.INVITATION, link_pk, "signup_link", token)


def password_reset_emails(link_pk, token):
    return _link_email(Kind.RESET, link_pk, "reset_link", token)


def login_link_emails(link_pk, token):
    """The link to create a login, to the address that asked (D-215)."""
    return _link_email(Kind.LOGIN_LINK, link_pk, "signup_link", token)


def has_login_emails(employee_pk, at):
    """Someone with a login asked to create one: they hear they have one, and how to get back in
    (D-215). No secret in it: "Forgot your password?" sends its own link."""
    employee = Employee.objects.get(pk=employee_pk)
    context = {"link": link("forgot_password"), "address": employee.email}
    return [make(Kind.HAS_LOGIN, f"has-login:{employee.employee_code}:{at}", employee, context)]


def project_added_emails(audit_pk):
    """Someone added a project from a week grid (D-218): every other active HR admin with a
    login hears of it — who, the code or "Code pending", the name and description. Never pay."""
    from apps.projects.models import CODE_PENDING, Project

    row = AuditLog.objects.get(pk=audit_pk)
    project = Project.objects.select_related("added_by").get(pk=row.after["id"])
    hr = (
        Employee.objects.filter(is_admin=True, status=Employee.Status.ACTIVE, account__isnull=False)
        .exclude(pk=project.added_by_id)  # who added it knows
        .order_by("employee_code")
    )
    context = {
        "project": row.after["name"],
        "code": row.after["code"] or CODE_PENDING,
        "description": row.after["description"],
        "person": full_name(project.added_by),
        "person_code": project.added_by.employee_code,
        "where": row.after["where"],
        "when": moment(row.created_at),
        "link": link("admin:projects_project_review"),
    }
    return [
        make(Kind.PROJECT_ADDED, f"project-added:{row.pk}:{admin.employee_code}", admin, context)
        for admin in hr
    ]


def task_added_emails(audit_pk):
    """Someone added a task from a week grid, or allowed an existing task on their project
    (D-224): every other active HR admin with a login hears of it — who, the project, the code or
    "Code pending", the name and description. Never pay."""
    from apps.projects.models import CODE_PENDING, Project, Task

    row = AuditLog.objects.get(pk=audit_pk)
    allowed = row.entity_type == "Project"  # an existing task allowed on the project
    task = Task.objects.get(pk=row.after["task_id"] if allowed else row.after["id"])
    project = Project.objects.get(pk=row.after["project_id"])
    person = row.actor
    hr = (
        Employee.objects.filter(is_admin=True, status=Employee.Status.ACTIVE, account__isnull=False)
        .exclude(pk=person.pk)  # who added it knows
        .order_by("employee_code")
    )
    context = {
        "allowed": allowed,
        "task": task.name if allowed else row.after["name"],
        "code": (task.code if allowed else row.after["code"]) or CODE_PENDING,
        "description": "" if allowed else row.after["description"],
        "project": str(project),
        "person": full_name(person),
        "person_code": person.employee_code,
        "where": row.after["where"],
        "when": moment(row.created_at),
        "link": link("admin:projects_task_changelist" if allowed else "admin:projects_task_review"),
    }
    return [
        make(Kind.TASK_ADDED, f"task-added:{row.pk}:{admin.employee_code}", admin, context)
        for admin in hr
    ]


def role_login_emails(audit_pk):
    """A login with the HR admin or payroll role was created: every other active HR admin with a
    login hears of it (D-216). Who and which role — never pay."""
    row = AuditLog.objects.get(pk=audit_pk)
    person = Employee.objects.get(email=row.entity_id)
    hr = (
        Employee.objects.filter(is_admin=True, status=Employee.Status.ACTIVE, account__isnull=False)
        .exclude(pk=person.pk)
        .order_by("employee_code")
    )
    context = {
        "person": full_name(person),
        "code": person.employee_code,
        "roles": " and ".join(row.after["roles"]),
        "via": row.after["via"],
        "when": moment(row.created_at),
        "link": link("admin:directory_employee_change", person.pk),
    }
    return [
        make(
            Kind.ROLE_LOGIN,
            f"role-login:{person.employee_code}:{row.pk}:{admin.employee_code}",
            admin,
            context,
        )  # fmt: skip
        for admin in hr
    ]
