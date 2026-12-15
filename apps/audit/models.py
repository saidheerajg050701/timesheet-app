from django.db import models
from django.db.models import Q
from django.utils import timezone


class AuditLog(models.Model):
    class Action(models.TextChoices):  # full list (D-22)
        CREATE = "CREATE"
        UPDATE = "UPDATE"
        DELETE = "DELETE"
        SUBMIT = "SUBMIT"
        APPROVE = "APPROVE"
        REJECT = "REJECT"
        UNLOCK = "UNLOCK"
        PUBLISH = "PUBLISH"
        SUPERSEDE = "SUPERSEDE"
        EXPORT = "EXPORT"
        PAY = "PAY"
        SYNC = "SYNC"
        NOTIFY = "NOTIFY"  # a reminder run (Change 13, D-175)
        IMPORT = "IMPORT"  # a file of real data (Change 16, Part C)

    actor = models.ForeignKey("directory.Employee", null=True, blank=True, on_delete=models.PROTECT)
    system_actor = models.CharField(max_length=40, blank=True)  # e.g. "seed_demo" (D-14)
    entity_type = models.CharField(max_length=40)
    # A primary key, an ISO date, an email (≤ 254) or a team name (≤ 100): wide enough for all of
    # them, because PostgreSQL refuses a longer value (D-188).
    entity_id = models.CharField(max_length=254)
    action = models.CharField(max_length=20, choices=Action.choices)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    # PROTECT: a row is never changed after it is written, not even to empty this link (D-208).
    change_request = models.ForeignKey(
        "timesheets.ChangeRequest", null=True, blank=True, on_delete=models.PROTECT
    )
    # Set when the row is written: by the clock, or by `at` for history (log.build). Never
    # changed afterwards — the app's database login may only add audit rows (D-208).
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(  # exactly one of actor / system_actor (D-14)
                condition=(Q(actor__isnull=False) & Q(system_actor=""))
                | (Q(actor__isnull=True) & ~Q(system_actor="")),
                name="audit_exactly_one_actor",
            )
        ]

    def __str__(self):
        who = self.actor.employee_code if self.actor_id else self.system_actor
        return f"{self.action} {self.entity_type} {self.entity_id} by {who}"


class AppendOnlyError(Exception):
    """A record of who viewed pay is never changed or deleted (Change 16, D-202)."""


class PayViewQuerySet(models.QuerySet):
    def _refuse(self, *args, **kwargs):
        raise AppendOnlyError("Records of who viewed pay are never changed or deleted.")

    update = bulk_update = delete = _refuse


class PayView(models.Model):
    """Who looked at pay, costs or payroll hours, when, and whose (Change 16, D-202). One row per
    page opened or file downloaded, never an amount; written only by
    apps/audit/services/pay_views.py, read only by HR admins (Admin → Pay views)."""

    class What(models.TextChoices):
        EMPLOYEE = "EMPLOYEE", "Employee page (shows the current pay)"
        PAY = "PAY", "Pay history of an employee"
        AUDIT = "AUDIT", "Audit row of a pay change"
        PAY_EXPORT = "PAY_EXPORT", "Pay CSV export (everyone)"
        PAY_IMPORT = "PAY_IMPORT", "Pay import preview"
        BUDGET = "BUDGET", "Project budget"
        BUDGET_XLSX = "BUDGET_XLSX", "Project budget – Excel"
        BUDGET_CSV = "BUDGET_CSV", "Project budget – CSV"
        REGISTER = "REGISTER", "Payroll register"
        REGISTER_CSV = "REGISTER_CSV", "Payroll register – CSV"
        DETAIL_CSV = "DETAIL_CSV", "Payroll register – detail CSV"
        REGISTERS_CSV = "REGISTERS_CSV", "All payroll registers – CSV"
        BATCH_CSV = "BATCH_CSV", "Payroll export batch – CSV"
        PENDING_CSV = "PENDING_CSV", "Payroll pending approvals – CSV"
        RECORDS = "RECORDS", "Payroll week records in the Admin"
        PAY_XLSX = "PAY_XLSX", "Pay – Excel download (everyone)"  # Data uploads (D-231)
        PAY_UPLOAD_FILE = "PAY_UPLOAD", "A kept pay upload file"  # upload history (D-232)

    viewed_at = models.DateTimeField(db_index=True)
    viewer = models.ForeignKey("directory.Employee", on_delete=models.PROTECT, related_name="+")
    what = models.CharField(max_length=20, choices=What.choices)
    # The scope: one employee, or a description of the people; projects; dates; other filters.
    employee = models.ForeignKey(
        "directory.Employee", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    people = models.CharField(max_length=200, blank=True)  # e.g. "Everyone"
    projects = models.TextField(blank=True)  # codes (Code pending: the name); empty = all
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)

    objects = PayViewQuerySet.as_manager()

    class Meta:
        ordering = ("-viewed_at", "-pk")

    def __str__(self):
        return f"{self.viewer.employee_code}: {self.get_what_display()}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Records of who viewed pay are never changed or deleted.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Records of who viewed pay are never changed or deleted.")
