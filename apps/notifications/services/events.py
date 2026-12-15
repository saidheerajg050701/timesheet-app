"""The email hooks the timesheet services call, inside their transaction (D-175).

Each one only queues its emails (send.queue): they are built and sent after the action has
committed, never while it can still roll back. The audit row the action has just written is
the email's source and its once-only identity.
"""

from apps.notifications.services import messages
from apps.notifications.services.send import queue


def week_submitted(audit_row, *, resubmitted):
    """weeks.save_week submitted a week; `resubmitted`: it had been unlocked or rejected."""
    queue(messages.submitted_emails, audit_row.pk, resubmitted)


def period_approved(audit_row):
    """approvals.approve_period: one approval, bulk approve, HR for the CEO."""
    queue(messages.approved_emails, audit_row.pk)


def period_rejected(audit_row):
    queue(messages.rejected_emails, audit_row.pk)


def week_unlocked(audit_row):
    """approvals.unlock_week: Unlock on a change request or on the approvals page."""
    queue(messages.unlocked_emails, audit_row.pk)


def change_request_raised(request):
    queue(messages.change_request_emails, request.pk)


def week_edited(audit_row):
    """changes.edit_directly or changes.edit_for_approval changed the employee's week."""
    queue(messages.edited_emails, audit_row.pk)


def invitation_sent(link, token):
    """directory/services/invitations.invite. The token is only passed on in memory: it is in
    the email and nowhere else (D-197)."""
    queue(messages.invitation_emails, link.pk, token)


def password_reset_requested(link, token):
    """directory/services/password_reset.request_reset (D-199)."""
    queue(messages.password_reset_emails, link.pk, token)


def login_link_sent(link, token):
    """directory/services/self_signup.request_login: the link to create a login (D-215)."""
    queue(messages.login_link_emails, link.pk, token)


def already_has_login(employee, at):
    """self_signup.request_login for someone who has a login: they hear so (D-215)."""
    queue(messages.has_login_emails, employee.pk, at.isoformat())


def role_login_created(audit_row):
    """signup.create_account made a login with the HR admin or payroll role (D-216)."""
    queue(messages.role_login_emails, audit_row.pk)


def project_added(audit_row):
    """projects/services/added_projects.add_project: someone added a project from a week grid
    (D-218); the HR admins hear of it to review it."""
    queue(messages.project_added_emails, audit_row.pk)


def task_added(audit_row):
    """projects/services/added_tasks.add_task / use_task: someone added a task from a week grid,
    or allowed an existing task on their project (D-224); the HR admins hear of it."""
    queue(messages.task_added_emails, audit_row.pk)
