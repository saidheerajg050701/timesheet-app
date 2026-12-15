"""Projects and their tasks (D-148–D-154, D-168, D-217–D-227). Moved from timesheets in
Refactor R2 (D-174): the tables keep their names (timesheets_project, timesheets_task,
timesheets_project_tasks), so no row moved."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper

CODE_PENDING = "Code pending"  # a project or task without the company's code yet (D-220, D-226)
DESCRIPTION_LENGTH = 500


def _normalized(name):
    """The code is stored as codes.normalize leaves it: capitals, no spaces, never "" (D-217)."""
    return models.CheckConstraint(
        condition=Q(code__isnull=True)
        | (Q(code=Upper("code")) & ~Q(code="") & ~Q(code__contains=" ")),
        name=name,
    )


class Task(models.Model):
    """What project work was spent on, e.g. DEV Development (Change 10, D-148). Never deleted
    (deactivate instead). The code is the company's (Change 21, D-223): typed by HR or by the
    employee who adds the task from a week grid (D-224), checked and normalized only by
    apps/projects/services/codes.py; HR may correct it. Empty = "Code pending" (D-226)."""

    code = models.CharField(max_length=10, unique=True, null=True, blank=True)
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True, max_length=DESCRIPTION_LENGTH)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    # The standard task list: every new project starts with these (D-149, D-223)
    standard = models.BooleanField(
        default=True, help_text="Every new project starts with the standard tasks."
    )
    # Added by an employee from a week grid, on that project (D-224); empty for HR's Admin
    added_by = models.ForeignKey(
        "directory.Employee",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="tasks_added",
    )
    added_at = models.DateTimeField(null=True, blank=True)
    added_on = models.ForeignKey(
        "Project", null=True, blank=True, on_delete=models.PROTECT, related_name="tasks_added_here"
    )
    # HR's review (D-225): Mark reviewed; a merge sends every entry to merged_into
    reviewed_by = models.ForeignKey(
        "directory.Employee", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="merged_from"
    )

    # Lists: by sort order, then code (Code pending after the coded ones), then name (D-223)
    BY_ORDER = ("sort_order", F("code").asc(nulls_last=True), "name", "pk")

    class Meta:
        db_table = "timesheets_task"  # the table it always had (D-174)
        ordering = ("sort_order", F("code").asc(nulls_last=True), "name", "pk")  # Task.BY_ORDER
        constraints = [_normalized("task_code_normalized")]

    def __str__(self):
        return f"{self.code} {self.name}" if self.code else f"{self.name} ({CODE_PENDING})"

    @property
    def code_label(self):
        """The code, or "Code pending" — never a made-up code (D-226)."""
        return self.code or CODE_PENDING

    @property
    def sort_key(self):
        """Task.BY_ORDER in Python."""
        return (self.sort_order, self.code is None, self.code or "", self.name, self.pk or 0)

    @property
    def reference(self):
        """How a message or a column heading names it: "DEV", or "Data migration (Code
        pending)"."""
        return self.code or str(self)


class Project(models.Model):
    """A project with the company's own code, e.g. I-4711 (Change 20, D-217): typed by HR or
    by the employee who adds it, checked and normalized only by
    apps/projects/services/codes.py. Empty = "Code pending" (D-220)."""

    # Capitals, no spaces; unique, compared without case and spaces (codes.normalize)
    code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, max_length=DESCRIPTION_LENGTH)
    active = models.BooleanField(default=True)
    # The tasks project work on this project may be booked to (D-149)
    tasks = models.ManyToManyField(Task, blank=True, related_name="projects")
    # Change 12 (D-168): optional budget in USD, compared with the labour cost of approved
    # project hours since costs_from (all time when empty)
    budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text='USD. Leave empty for "No budget set".',
    )
    costs_from = models.DateField(
        null=True,
        blank=True,
        help_text="Costs count from this date (empty: all time).",
    )
    # Added by an employee from a week grid (D-218); empty for HR's Admin and file imports
    added_by = models.ForeignKey(
        "directory.Employee",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="projects_added",
    )
    added_at = models.DateTimeField(null=True, blank=True)
    # HR's review (D-219): Mark reviewed; a merge sends every entry to merged_into
    reviewed_by = models.ForeignKey(
        "directory.Employee", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    merged_into = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="merged_from"
    )

    # Lists, search, reports: by code as text, Code pending last by name (D-217)
    BY_CODE = (F("code").asc(nulls_last=True), "name", "pk")

    class Meta:
        db_table = "timesheets_project"  # the table it always had (D-174)
        ordering = (F("code").asc(nulls_last=True), "name", "pk")  # Project.BY_CODE
        constraints = [_normalized("project_code_normalized")]

    def __str__(self):
        return f"{self.code} {self.name}" if self.code else f"{self.name} ({CODE_PENDING})"

    @property
    def code_label(self):
        """The code, or "Code pending" — never a made-up code (D-220)."""
        return self.code or CODE_PENDING

    @property
    def sort_key(self):
        """Project.BY_CODE in Python: by code, Code pending last by name."""
        return (self.code is None, self.code or "", self.name, self.pk or 0)

    @property
    def reference(self):
        """How a message names it: "I-4711", or "Website relaunch (Code pending)"."""
        return self.code or str(self)
