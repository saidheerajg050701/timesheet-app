"""Employee pay (D-166, D-167). Since Change 17 it lives in the payroll database, behind the
payroll login (D-207): the person is kept by number, as payroll records do, because there are no
links between the two databases."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class PayHistoryError(Exception):
    """Pay records are history: a saved record is never changed or deleted (D-166)."""


class PayRecordQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PayHistoryError("Pay records are never changed; add a pay change instead.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise PayHistoryError("Pay records are never changed; add a pay change instead.")

    def delete(self):
        raise PayHistoryError("Pay records are never deleted.")


class PayRecord(models.Model):
    """One pay setting from a date on (Change 12, D-166). Admin-only; append-only history: a
    pay change, or a correction for the same date, is a new record. The record in force on a
    day is the one with the latest effective_from up to that day (the newest for a tie) —
    apps/compensation/services/pay.py."""

    class PayType(models.TextChoices):
        SALARIED = "SALARIED", "Salaried"
        HOURLY = "HOURLY", "Hourly"

    # directory.Employee's pk. Not a link: the employee is in the main database (D-207).
    employee_id = models.PositiveIntegerField(db_index=True)
    pay_type = models.CharField(max_length=10, choices=PayType.choices)
    annual_salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    hourly_rate = models.DecimalField(  # USD, exact cents
        max_digits=9, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    effective_from = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by_id = models.PositiveIntegerField(null=True, blank=True)  # the same, or empty
    system_actor = models.CharField(max_length=40, blank=True)  # e.g. "seed_demo"

    objects = PayRecordQuerySet.as_manager()

    class Meta:
        db_table = "compensation_payrecord"  # in the payroll database (D-207)
        ordering = ("employee_id", "effective_from", "pk")
        constraints = [
            models.CheckConstraint(condition=models.Q(hourly_rate__gt=0), name="pay_rate_positive"),
            models.CheckConstraint(
                condition=models.Q(pay_type="SALARIED", annual_salary__gt=0)
                | models.Q(pay_type="HOURLY", annual_salary__isnull=True),
                name="pay_salary_only_when_salaried",
            ),
        ]

    # The people, read from the main database: pay.employee, pay.created_by, and
    # PayRecord(employee=…, created_by=…) as before (D-207).
    employee = property(
        lambda self: _person(self, "employee"), lambda self, e: _keep(self, "employee", e)
    )
    created_by = property(
        lambda self: _person(self, "created_by"), lambda self, e: _keep(self, "created_by", e)
    )

    def __str__(self):  # no amounts: pay never shows up in logs or error pages (D-167)
        return f"Pay of {self.employee.employee_code} from {self.effective_from}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PayHistoryError("Pay records are never changed; add a pay change instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PayHistoryError("Pay records are never deleted.")


def _person(pay, name):
    pk = getattr(pay, f"{name}_id")
    found = pay.__dict__.get(f"_{name}")
    if found is None or found.pk != pk:
        from apps.directory.models import Employee

        found = None if pk is None else Employee.objects.get(pk=pk)
        pay.__dict__[f"_{name}"] = found
    return found


def _keep(pay, name, employee):
    setattr(pay, f"{name}_id", None if employee is None else employee.pk)
    pay.__dict__[f"_{name}"] = employee


class PayUploadFile(models.Model):
    """A pay file uploaded on Admin → Data uploads, kept for UPLOAD_FILES_KEEP_DAYS days with its
    history row (directory.DataUpload, by number: no links between the databases) and then
    removed (Change 22, D-232). In the payroll database, like every amount (D-207)."""

    upload_number = models.PositiveIntegerField(unique=True)  # the DataUpload's id
    data = models.BinaryField()
    created_at = models.DateTimeField()

    def __str__(self):
        return f"Pay file of upload {self.upload_number}"
