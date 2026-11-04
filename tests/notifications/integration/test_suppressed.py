"""Building or repairing data never emails anyone (D-175)."""

from datetime import date, timedelta
from io import StringIO

import pytest
from django.core.management import call_command

from apps.notifications.models import EmailLog
from apps.notifications.services.switch import suppressed
from apps.timesheets.services.approvals import approve_period

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

CSV = (
    "employee_code,email,first_name,last_name,job_title,team,department,manager_code,location,"
    "hire_date,is_admin,is_payroll,status\n"
    "EMP-0100,new.person@yourcompany.com,New,Person,Engineer,Platform,Technology,,Dallas,"
    "2026-01-05,false,false,ACTIVE\n"
)


def test_data_commands_send_nothing(
    demo_password, fixed_now, mail_on, tmp_path, django_capture_on_commit_callbacks
):
    """T-289: with notifications on, seed_demo (which approves through the real approvals
    service), import_employees, sync_payroll and build_registers send and log no email; neither
    does an action inside suppressed() (D-175)."""
    path = tmp_path / "employees.csv"
    path.write_text(CSV)
    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_demo", stdout=StringIO())
        call_command("import_employees", str(path), stdout=StringIO(), stderr=StringIO())
        call_command("sync_payroll", stdout=StringIO())
        call_command("build_registers", stdout=StringIO())
    assert mail_on == [] and not EmailLog.objects.exists()


def test_suppressed_blocks_an_action_email(
    org, make_week, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-290: an approval inside suppressed() queues no email; the same approval outside it
    does (D-175)."""
    period = date(2026, 9, 27)
    for person in (org.dev1, org.dev2):
        make_week(person, period)
        make_week(person, period + timedelta(weeks=1))
    with django_capture_on_commit_callbacks(execute=True):
        with suppressed():
            approve_period(org.manager, org.dev1, period, now=fixed_now)
        approve_period(org.manager, org.dev2, period, now=fixed_now)
    assert [m.to for m in mail_on] == [["dev2@yourcompany.com"]]
