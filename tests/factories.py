"""factory_boy factories (B.11)."""

import importlib
from datetime import date, time

import factory
import factory.random
from django.apps import apps as django_apps
from django.conf import settings
from factory.django import DjangoModelFactory

from apps.directory.models import Employee, Team, User
from apps.projects.models import Project, Task
from apps.projects.services.projects import format_code
from apps.timesheets.models import TimeEntry, Timesheet

TEST_PASSWORD = "Test-Password-123!"

factory.random.reseed_random("timesheet-app-tests")  # repeatable Faker values


class _MigrationApps:
    """Today's models under the labels an old migration asks for: Project and Task were
    timesheets models when those migrations were written; they belong to projects now (D-174).
    Lets tests run an old data migration's function against the live models."""

    def get_model(self, app_label, model_name):
        if app_label == "timesheets" and model_name in ("Project", "Task"):
            app_label = "projects"
        return django_apps.get_model(app_label, model_name)


MIGRATION_APPS = _MigrationApps()


def default_tasks():
    """The 9 default tasks of migration timesheets/0007 (Change 10) — made again when a
    transactional (browser) test has emptied the tables."""
    if not Task.objects.exists():
        migration = importlib.import_module("apps.timesheets.migrations.0007_default_tasks")
        migration.add_default_tasks(MIGRATION_APPS, None)
    return Task.objects.all()


def task(code="DEV"):
    default_tasks()
    return Task.objects.get(code=code)


class TeamFactory(DjangoModelFactory):
    class Meta:
        model = Team
        django_get_or_create = ("name",)

    name = factory.Sequence(lambda n: f"Team {n}")
    department = "Technology"


class EmployeeFactory(DjangoModelFactory):
    class Meta:
        model = Employee

    employee_code = factory.Sequence(lambda n: f"EMP-{9000 + n:04d}")
    email = factory.Sequence(lambda n: f"person{n}{settings.COMPANY_EMAIL_DOMAIN}")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    job_title = "Software Engineer"
    team = factory.SubFactory(TeamFactory)
    location = "Dallas"
    hire_date = date(2024, 1, 8)


class UserFactory(DjangoModelFactory):
    """Login account; goes through UserManager.create_user so the password is hashed."""

    class Meta:
        model = User

    employee = factory.SubFactory(EmployeeFactory)
    password = TEST_PASSWORD

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        return cls._get_manager(model_class).create_user(*args, **kwargs)


class ProjectFactory(DjangoModelFactory):
    class Meta:
        model = Project
        skip_postgeneration_save = True  # the tasks hook only sets the many-to-many list

    number = factory.Sequence(lambda n: 900 + n)  # tests choose low numbers: number=2 → I-002
    code = factory.LazyAttribute(lambda o: format_code(o.number))
    name = factory.Sequence(lambda n: f"Project {n}")

    @factory.post_generation
    def tasks(self, create, extracted, **kwargs):
        """All active tasks allowed, as a new project in Admin (D-149), unless given."""
        if create:
            self.tasks.set(
                extracted if extracted is not None else default_tasks().filter(active=True)
            )


class TimesheetFactory(DjangoModelFactory):
    class Meta:
        model = Timesheet

    employee = factory.SubFactory(EmployeeFactory)
    week_start = date(2026, 10, 18)  # a Sunday (D-111)


class TimeEntryFactory(DjangoModelFactory):
    class Meta:
        model = TimeEntry

    timesheet = factory.SubFactory(TimesheetFactory)
    work_date = factory.LazyAttribute(lambda o: o.timesheet.week_start)
    category = TimeEntry.Category.PROJECT
    project = factory.SubFactory(ProjectFactory)
    task = factory.LazyAttribute(  # project work is booked to a task (D-151)
        lambda o: task("DEV") if o.category == TimeEntry.Category.PROJECT else None
    )
    start_time = time(9, 0)
    end_time = time(17, 0)
    minutes = 480
    reason = "Feature development"


def refresh_statistics():
    """After writing a lot of rows inside a test: tell PostgreSQL how big the tables now are.

    PostgreSQL plans each query from table statistics, which it refreshes by itself about once
    a minute in the background. A test writes its rows and reads them back at once, inside one
    transaction, so the statistics may still say "empty table" and one report query can then
    take minutes instead of milliseconds. Nothing to do on SQLite."""
    from django.db import connection

    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE")
