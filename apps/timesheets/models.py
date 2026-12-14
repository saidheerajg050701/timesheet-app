from django.db import models
from django.db.models import F, Q

from apps.projects.models import Project, Task  # moved to the projects app (D-174)


class Timesheet(models.Model):  # one per employee per week
    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        SUBMITTED = "SUBMITTED"
        LOCKED = "LOCKED"
        REOPENED = "REOPENED"
        APPROVED = "APPROVED"

    employee = models.ForeignKey(
        "directory.Employee", on_delete=models.PROTECT, related_name="timesheets"
    )
    week_start = models.DateField()  # always a Sunday: weeks run Sunday–Saturday (D-111)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    # to/from APPROVED only via timesheets/services/approvals.py (D-10)
    submitted_at = models.DateTimeField(null=True, blank=True)
    is_late = models.BooleanField(default=False)
    reopen_until = models.DateTimeField(null=True, blank=True)
    manager_note = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["employee", "week_start"], name="one_sheet_per_week")
        ]

    def __str__(self):
        return f"{self.employee.employee_code} week of {self.week_start}"


class TimeEntryQuerySet(models.QuerySet):
    """Hours after a person's last working day stay saved but never count (D-213)."""

    LAST_DAY = "timesheet__employee__end_date"

    def counted(self):
        """The entries that count: on or before the employee's end date, if they have one."""
        return self.filter(
            Q(**{f"{self.LAST_DAY}__isnull": True}) | Q(work_date__lte=F(self.LAST_DAY))
        )

    def after_last_day(self):
        """The entries kept but not counted: after the employee's end date (D-213)."""
        return self.filter(work_date__gt=F(self.LAST_DAY))


class TimeEntry(models.Model):
    class Category(models.TextChoices):  # B.1 row 15
        PROJECT = "PROJECT", "Project work"
        MEETING = "MEETING", "Meetings"
        TRAINING = "TRAINING", "Training"
        OTHER = "OTHER", "Other"
        BREAK = "BREAK", "Break time"  # unpaid; never in hours worked or payroll (D-39)
        PTO = "PTO", "PTO"
        SICK = "SICK", "Sick"
        HOLIDAY = "HOLIDAY", "Holiday"

    WORK = frozenset({Category.PROJECT, Category.MEETING, Category.TRAINING, Category.OTHER})
    TIMED = WORK | {Category.BREAK}  # start and end time required (D-37)
    # Ordering by start time: rows without one (leave) come first — stated outright, because
    # PostgreSQL would put them last unless told (D-188).
    BY_START_TIME = models.F("start_time").asc(nulls_first=True)
    LEAVE = frozenset({Category.PTO, Category.SICK, Category.HOLIDAY})  # hours only (D-40)

    timesheet = models.ForeignKey(Timesheet, on_delete=models.CASCADE, related_name="entries")
    work_date = models.DateField()  # within the week and within hire_date…end_date (D-19)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.PROTECT)
    # PROJECT entries must have an active project; all other categories must have none (D-18)
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.PROTECT, related_name="entries"
    )
    # PROJECT entries saved from Change 10 on have an allowed, active task; entries saved
    # before keep none ("Task not recorded", D-151); other categories never have one.
    category = models.CharField(max_length=10, choices=Category.choices)
    start_time = models.TimeField(null=True, blank=True)  # work and Break rows (D-37)
    end_time = models.TimeField(null=True, blank=True)
    minutes = models.PositiveIntegerField()  # end − start, or leave hours; 15-min steps
    reason = models.CharField(max_length=255, blank=True)  # optional since D-128 (was D-36)

    objects = TimeEntryQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(start_time__isnull=True, end_time__isnull=True)
                | Q(start_time__isnull=False, end_time__isnull=False),
                name="entry_times_paired",
            ),
            models.CheckConstraint(
                condition=Q(start_time__isnull=True) | Q(end_time__gt=F("start_time")),
                name="entry_end_after_start",
            ),
            models.CheckConstraint(
                condition=Q(category="PROJECT") | Q(task__isnull=True),
                name="task_only_for_project_work",
            ),
        ]

    def __str__(self):
        return f"{self.work_date} {self.category} {self.minutes} min"


class PeriodApproval(models.Model):  # one per employee per 2-week period
    class Status(models.TextChoices):
        PENDING = "PENDING"
        APPROVED = "APPROVED"
        REJECTED = "REJECTED"

    employee = models.ForeignKey("directory.Employee", on_delete=models.PROTECT)
    period_start = models.DateField()  # Sunday of week 1 (D-113)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    approver = models.ForeignKey(
        "directory.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="approvals_made",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True)

    class Meta:
        constraints = [  # one decision record per employee and pay period (D-62)
            models.UniqueConstraint(
                fields=["employee", "period_start"], name="one_approval_per_period"
            )
        ]

    def __str__(self):
        return f"{self.employee.employee_code} period of {self.period_start}: {self.status}"


class ChangeRequest(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN"
        REJECTED = "REJECTED"
        UNLOCKED = "UNLOCKED"
        EDITED = "EDITED"

    timesheet = models.ForeignKey(
        Timesheet, on_delete=models.CASCADE, related_name="change_requests"
    )
    requester = models.ForeignKey("directory.Employee", on_delete=models.PROTECT)
    # requester is the manager for an Unlock from the approval page (D-06)
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    reviewer = models.ForeignKey(
        "directory.Employee",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="requests_reviewed",
    )
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [  # at most one OPEN request per week (D-46)
            models.UniqueConstraint(
                fields=["timesheet"], condition=Q(status="OPEN"), name="one_open_request_per_week"
            )
        ]

    def __str__(self):
        return f"Change request #{self.pk} ({self.status})"
