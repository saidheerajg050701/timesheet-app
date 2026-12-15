"""Every email filled with made-up demo names, for the admin's Preview page (D-175).

Nothing is read from or written to the database, and nothing is sent.
"""

from datetime import date, datetime, time, timedelta

from apps.notifications.models import EmailLog
from apps.notifications.services import messages
from apps.timesheets.services.calendar import company_tz, deadline_for

Kind = EmailLog.Kind
WEEK = date(2026, 11, 1)  # a Sunday
PERIOD = date(2026, 10, 18)


def _at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=company_tz())


def _changes():
    return messages.changes_context(
        [
            {
                "work_date": "2026-11-03",
                "category": "PROJECT",
                "project": "I-001",
                "task": "DEV",
                "minutes": 480,
            },
            {
                "work_date": "2026-11-04",
                "category": "MEETING",
                "project": None,
                "task": None,
                "minutes": 60,
            },
        ],
        [
            {
                "work_date": "2026-11-03",
                "category": "PROJECT",
                "project": "I-001",
                "task": "DEV",
                "minutes": 510,
            },
            {
                "work_date": "2026-11-04",
                "category": "MEETING",
                "project": None,
                "task": None,
                "minutes": 30,
            },
        ],
    )


def sample_context(kind):
    week, period = messages.week_range(WEEK), messages.period_range(PERIOD)
    link = "http://127.0.0.1:8000/timesheets/2026-11-01/"
    facts = {
        "week": week,
        "worked": "38.50 h",
        "leave": "8.00 h",
        "total": "46.50 h",
        "late": False,
        "submitted_at": messages.moment(_at(WEEK + timedelta(days=5), 16, 30)),
        "link": link,
    }
    match kind:
        case Kind.REMINDER:
            return {
                "week": week,
                "deadline": messages.moment(deadline_for(WEEK, company_tz())),
                "status": "Draft",
                "submitted": False,
                "entered": "24.00 h",
                "expected": "40.00 h",
                "link": link,
            }
        case Kind.SUBMITTED:
            return {**facts, "resubmitted": False}
        case Kind.TEAM_SUBMITTED:
            return {**facts, "employee_name": "Sara Ng"}
        case Kind.RESUBMITTED:
            answers = {
                "by_rejection": False,
                "who": "Priya Shah",
                "reason": "I forgot the training on Tuesday.",
                "note": "Go ahead and add it.",
            }
            return {**facts, **_changes(), "employee_name": "Sara Ng", "answers": answers}
        case Kind.APPROVED:
            weeks = [
                {
                    "range": messages.week_range(PERIOD),
                    "worked": "40.00 h",
                    "leave": "0.00 h",
                    "total": "40.00 h",
                    "not_submitted": False,
                },
                {
                    "range": messages.week_range(PERIOD + timedelta(weeks=1)),
                    "worked": "32.00 h",
                    "leave": "8.00 h",
                    "total": "40.00 h",
                    "not_submitted": True,
                },
            ]
            return {
                "period": period,
                "weeks": weeks,
                "worked": "72.00 h",
                "leave": "8.00 h",
                "total": "80.00 h",
                "approver_name": "Priya Shah",
                "approved_at": messages.moment(_at(PERIOD + timedelta(days=16), 10)),
                "link": link,
            }
        case Kind.REJECTED:
            until = messages.moment(_at(WEEK + timedelta(days=6), 12))
            return {
                "period": period,
                "approver_name": "Priya Shah",
                "comment": "Tuesday is missing the client meeting.",
                "weeks": [{"range": messages.week_range(PERIOD), "until": until}],
                "link": link,
            }
        case Kind.UNLOCKED:
            return {
                "week": week,
                "until": messages.moment(_at(WEEK + timedelta(days=6), 12)),
                "manager_name": "Priya Shah",
                "note": "Add the training and submit again.",
                "request_reason": "I forgot the training on Tuesday.",
                "link": link,
            }
        case Kind.CHANGE_REQUEST:
            return {
                "employee_name": "Sara Ng",
                "week": week,
                "reason": "I forgot the training on Tuesday.",
                "raised_at": messages.moment(_at(WEEK + timedelta(days=8), 9, 15)),
                "link": "http://127.0.0.1:8000/approvals/requests/1/",
            }
        case Kind.EDITED:
            return {
                **_changes(),
                "editor_name": "Priya Shah",
                "week": week,
                "from_approvals": False,
                "request_reason": "I forgot the training on Tuesday.",
                "note": "Added it for you.",
                "link": link,
            }
        case Kind.INVITATION:
            return {
                "link": "http://127.0.0.1:8000/signup/an-example-not-a-real-link/",
                "address": "dev2@yourcompany.com",
                "until": messages.moment(_at(WEEK + timedelta(days=7), 9)),
            }
        case Kind.RESET:
            return {
                "link": "http://127.0.0.1:8000/password/new/an-example-not-a-real-link/",
                "address": "dev2@yourcompany.com",
                "until": messages.moment(_at(WEEK, 10)),
            }
        case Kind.LOGIN_LINK:  # Change 19 (D-215)
            return {
                "link": "http://127.0.0.1:8000/signup/an-example-not-a-real-link/",
                "address": "dev2@yourcompany.com",
                "until": messages.moment(_at(WEEK, 10)),
            }
        case Kind.HAS_LOGIN:
            return {
                "link": "http://127.0.0.1:8000/password/forgot/",
                "address": "dev2@yourcompany.com",
            }
        case Kind.ROLE_LOGIN:  # D-216
            return {
                "person": "Omar Diaz",
                "code": "FINANCE",
                "roles": "Payroll",
                "via": "login link",
                "when": messages.moment(_at(WEEK, 10)),
                "link": "http://127.0.0.1:8000/admin/directory/employee/1/change/",
            }
        case Kind.PROJECT_ADDED:  # D-218
            return {
                "project": "Warehouse audit",
                "code": "I-7781",
                "description": "Yearly stock count for the Dallas warehouse.",
                "person": "John Kim",
                "person_code": "DEV1",
                "where": "own week",
                "when": messages.moment(_at(WEEK, 10)),
                "link": "http://127.0.0.1:8000/admin/projects/project/review/",
            }
        case Kind.TASK_ADDED:  # D-224
            return {
                "allowed": False,
                "task": "Data migration",
                "code": "Code pending",
                "description": "Moving the old customer records into the new system.",
                "project": "I-7781 Warehouse audit",
                "person": "John Kim",
                "person_code": "DEV1",
                "where": "own week",
                "when": messages.moment(_at(WEEK, 10)),
                "link": "http://127.0.0.1:8000/admin/projects/task/review/",
            }
    raise ValueError(f"Unknown email kind {kind!r}")


def preview(kind):
    """(subject, text, html) of the email, as "Sara" would get it."""
    return messages.render(kind, {**sample_context(kind), "first_name": "Sara"})
