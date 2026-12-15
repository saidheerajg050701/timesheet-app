from django.db import models


class EmailLog(models.Model):  # one row per email per recipient (D-175)
    class Kind(models.TextChoices):
        REMINDER = "REMINDER", "Friday reminder"
        SUBMITTED = "SUBMITTED", "Week submitted"
        TEAM_SUBMITTED = "TEAM_SUBMITTED", "Team member submitted"
        RESUBMITTED = "RESUBMITTED", "Edited and resubmitted"
        APPROVED = "APPROVED", "Pay period approved"
        REJECTED = "REJECTED", "Pay period rejected"
        UNLOCKED = "UNLOCKED", "Week unlocked"
        CHANGE_REQUEST = "CHANGE_REQUEST", "Change request raised"
        EDITED = "EDITED", "Edited by the manager"
        INVITATION = "INVITATION", "Invitation to sign up"  # Change 16 (D-198)
        RESET = "RESET", "Password reset link"  # D-199
        LOGIN_LINK = "LOGIN_LINK", "Create your login link"  # Change 19 (D-215)
        HAS_LOGIN = "HAS_LOGIN", "You already have a login"  # D-215
        ROLE_LOGIN = "ROLE_LOGIN", "New login with a role"  # to HR admins (D-216)
        PROJECT_ADDED = "PROJECT_ADDED", "New project added"  # to HR admins (Change 20, D-218)
        TASK_ADDED = "TASK_ADDED", "New task added"  # to HR admins (Change 21, D-224)

    class Status(models.TextChoices):
        QUEUED = "QUEUED"  # the row is written, sending is under way
        SENT = "SENT"
        SKIPPED = "SKIPPED"  # not sent on purpose (error says why)
        FAILED = "FAILED"  # the mail server refused or couldn't be reached (error says why)

    # Each email's fixed identity, e.g. "reminder:EMP-0004:2026-11-01": a second email with the
    # same key is never sent (notifications/services/send.py).
    key = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    recipient = models.EmailField()
    employee = models.ForeignKey(
        "directory.Employee", on_delete=models.PROTECT, related_name="+"
    )  # the recipient
    subject = models.CharField(max_length=200)
    timesheet = models.ForeignKey(
        "timesheets.Timesheet", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    period_start = models.DateField(null=True, blank=True)
    change_request = models.ForeignKey(
        "timesheets.ChangeRequest",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")

    def __str__(self):
        return f"{self.get_kind_display()} to {self.recipient} ({self.status})"
