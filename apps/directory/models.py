from django.contrib.auth.models import AbstractUser
from django.db import models, transaction

from apps.directory.managers import UserManager
from apps.directory.services.accounts import sync_account


class Team(models.Model):
    name = models.CharField(max_length=100, unique=True)
    department = models.CharField(max_length=100)

    def __str__(self):
        return self.name


class Employee(models.Model):  # the company employee directory
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        INACTIVE = "INACTIVE"

    employee_code = models.CharField(max_length=20, unique=True)  # Employee ID, e.g. EMP-0004
    email = models.EmailField(unique=True)  # stored lower-case; source of truth (D-20)
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    job_title = models.CharField(max_length=100, blank=True)  # may be empty from a file (D-210)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.SET_NULL)
    manager = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="reports"
    )
    location = models.CharField(max_length=100, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)  # set on deactivation (D-19)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    expected_weekly_minutes = models.PositiveIntegerField(default=2400)  # 40 h
    is_admin = models.BooleanField(default=False)
    is_payroll = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.employee_code} {self.first_name} {self.last_name}"

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        # The linked User follows the directory on every save (D-13, D-20). Both writes
        # share one transaction, so an email clash rolls back the Employee change too.
        with transaction.atomic():
            super().save(*args, **kwargs)
            sync_account(self)


class ImportMatching(models.Model):
    """Which column of a company's file holds which field, as HR last confirmed it for one kind
    of import (Change 18, D-210). Offered again for the next file; HR can change it."""

    kind = models.CharField(max_length=20, unique=True)  # e.g. "employees"
    columns = models.JSONField(default=dict)  # {heading, as uploads.column_name writes it: field}
    orders = models.JSONField(default=dict)  # {date field: "DMY" or "MDY"} where a file can't tell
    saved_by = models.ForeignKey(
        Employee, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    saved_at = models.DateTimeField()

    def __str__(self):
        return f"Column matching for {self.kind}"


class DataUpload(models.Model):
    """One file uploaded on Admin → Data uploads (Change 22, D-232): who, when, what it did. The
    file itself is kept for UPLOAD_FILES_KEEP_DAYS days, then removed (services/upload_history.py);
    a pay file is kept in the payroll database instead (compensation.PayUploadFile, D-207). Never
    an amount: the counts and the result in words only."""

    class Status(models.TextChoices):
        CHECKED = "CHECKED", "Checked, not imported"
        IMPORTED = "IMPORTED", "Imported"
        REFUSED = "REFUSED", "Refused"

    kind = models.CharField(max_length=20)  # an import_pages.KINDS key, e.g. "employees"
    file_name = models.CharField(max_length=200)
    uploaded_by = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="+")
    uploaded_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CHECKED)
    added = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    unchanged = models.PositiveIntegerField(default=0)
    ended = models.PositiveIntegerField(default=0)  # employment ended; projects or tasks closed
    refused = models.PositiveIntegerField(default=0)  # lines with a problem
    summary = models.CharField(max_length=300, blank=True)  # the result in words, no amount
    warnings = models.JSONField(default=list)  # shown before confirming (D-233), no amount
    checked = models.BooleanField(default=False)  # "I have checked this" was ticked
    file = models.BinaryField(null=True, blank=True)  # empty for pay: in the payroll database
    file_size = models.PositiveIntegerField(default=0)
    file_removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-uploaded_at", "-pk")

    def __str__(self):
        return f"{self.kind} upload {self.file_name} at {self.uploaded_at:%Y-%m-%d %H:%M}"


class User(AbstractUser):  # login account — exists before the first migrate (D-02)
    username = None
    email = models.EmailField(unique=True)  # always mirrors employee.email (D-20)
    employee = models.OneToOneField(Employee, on_delete=models.PROTECT, related_name="account")
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    # Set by an HR password reset; every page sends the person to Profile until they pick a
    # new password (D-91).
    must_change_password = models.BooleanField(default=False)
    objects = UserManager()
    # The inherited "password" field stores only the Argon2 hash, e.g. "argon2$argon2id$v=19$..."

    def __str__(self):
        return self.email


class AccountLink(models.Model):
    """A one-time link sent by email: an invitation to sign up, a password reset (Change 16,
    D-197), or the link an employee asks for to create their own login (Change 19, D-215). Only
    the SHA-256 of its secret is stored; apps/directory/services/links.py is the only code that
    makes, checks, uses and ends one."""

    class Kind(models.TextChoices):
        INVITATION = "INVITATION", "Invitation"
        RESET = "RESET", "Password reset"
        LOGIN = "LOGIN", "Create your login"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="account_links")
    email = models.EmailField()  # the address it was sent to; another address ends the link
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(  # the HR admin; empty for links people ask for themselves
        Employee, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # At most one of these is ever set; none of them = the link is open.
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    expired_at = models.DateTimeField(null=True, blank=True)  # recorded, = expires_at

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(
                fields=("kind", "employee"),
                condition=models.Q(
                    used_at__isnull=True, revoked_at__isnull=True, expired_at__isnull=True
                ),
                name="one_open_link_per_person_and_kind",
            )
        ]

    def __str__(self):
        return f"{self.get_kind_display()} for {self.employee.employee_code}"


class InvitationManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(kind=AccountLink.Kind.INVITATION)


class Invitation(AccountLink):
    """The invitations among the links: Admin → Invitations."""

    objects = InvitationManager()

    class Meta:
        proxy = True


class ResetRequest(models.Model):
    """One request for a link by email — "Forgot your password?" (D-199) or "Create your login"
    (D-215), counted together — kept for a day to count them. The address typed is stored as a
    keyed hash only, whether or not anyone has it."""

    address_hash = models.CharField(max_length=64, db_index=True)
    network = models.CharField(max_length=45, db_index=True)
    created_at = models.DateTimeField(db_index=True)

    def __str__(self):
        return f"Reset request at {self.created_at:%Y-%m-%d %H:%M}"
