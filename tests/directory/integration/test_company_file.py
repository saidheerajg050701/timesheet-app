"""The company's own employee file, imported as it is (Change 18, D-210 – D-212). Every file here
is made up: data/import-examples/company-employees.csv and variations of it."""

from datetime import date
from io import StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.directory.import_pages import KINDS
from apps.directory.models import Employee, ImportMatching, User
from apps.directory.services import directory_admin
from tests.importing import choose
from tests.importing import confirm as confirm_at
from tests.importing import rematch as change_matching

pytestmark = pytest.mark.django_db

URL = KINDS["employees"].url
EXAMPLE = "admin:directory_employee_import_template"
HEAD = "Name,User ID,E-mail,Working from,Reports to"


@pytest.fixture(autouse=True)
def company_domain(settings):
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"


def example(client, extension):
    return client.get(reverse(EXAMPLE, args=["company-employees", extension])).content


def send(client, data, name="people.csv"):
    """Upload a file: the match page — or, once every column is known, the preview (D-229)."""
    return client.post(URL, {"file": SimpleUploadedFile(name, data)})


def confirm(client, page):
    return confirm_at(client, URL, page)  # ticks "I have checked this" when it warns (D-233)


def csv(*lines):
    return ("\n".join([HEAD, *lines]) + "\n").encode()


def test_the_company_file_is_matched_saved_and_offered_again(admin_employee, login_as):
    """T-432: the example file with the company's own column names: each column is proposed its
    field from the usual names, a column nobody needs is ignored and named, dates that can mean
    two days are asked about once (day first), the preview shows how each full name was split
    and who leaves later; the confirmed matching is saved, audited and offered for the next
    file, where HR can change it (here: ignore the office); importing the same file again
    changes nothing (D-210, D-212)."""
    client = login_as(admin_employee)
    match = send(client, example(client, "csv"), "company.csv")
    proposed = {c["heading"]: c["chosen"] for c in match.context["columns"]}
    assert proposed == {
        "Name": "full_name", "User ID": "employee_code", "E-mail": "email",
        "Working from": "hire_date", "Reports to": "manager_code", "Dept": "department",
        "Team name": "team", "Title": "job_title", "Office": "location",
        "Leaving date": "end_date", "Employment status": "status", "Shoe size": "",
    }  # fmt: skip
    assert "Grace Example" in match.content.decode()  # first values, to choose by
    asked = choose(client, URL, match)
    question = asked.context["question"]
    assert (question["heading"], question["example"]) == ("Working from", "01/02/2019")
    assert not Employee.objects.exclude(pk=admin_employee.pk).exists()
    preview = choose(client, URL, asked, orders={"hire_date": "DMY"})
    result = preview.context["preview"]
    assert (result.created, result.updated) == (6, 0) and preview.context["ignored"] == [
        "Shoe size"
    ]
    names = {line: (first, last) for line, _, first, last in preview.context["names"]}
    assert names[3] == ("Henry", "van Sample") and names[4] == ("Ivy", "Placeholder")
    assert names[5] == ("Jack", "Madeup Jr.")
    assert result.leaving == [("CX-212", "Jack Madeup Jr.", date(2027, 6, 30))]
    html = preview.content.decode()
    assert "Working from → Start date (working from)" in html and "day first" in html
    confirm(client, preview)

    grace = Employee.objects.get(employee_code="CX-200")
    assert (grace.email, grace.hire_date) == ("grace.example@yourcompany.com", date(2019, 2, 1))
    jack = Employee.objects.get(employee_code="CX-212")
    assert (jack.email, jack.status, jack.end_date) == (
        "jack.madeup@yourcompany.com", "ACTIVE", date(2027, 6, 30),
    )  # fmt: skip
    leo = Employee.objects.get(employee_code="CX-190")
    assert (leo.status, leo.end_date, leo.manager.employee_code) == (
        "INACTIVE", date(2025, 3, 31), "CX-210",
    )  # fmt: skip
    assert jack.team.name == "Example Plant" and jack.team.department == "Production"
    saved = ImportMatching.objects.get(kind="employees")
    assert saved.columns["working_from"] == "hire_date" and saved.columns["shoe_size"] == ""
    assert (
        saved.orders == {"hire_date": "DMY", "end_date": "DMY"} and saved.saved_by == admin_employee
    )
    row = AuditLog.objects.get(entity_type="ImportMatching")
    assert (row.action, row.actor, row.entity_id) == ("CREATE", admin_employee, "employees")

    same = choose(client, URL, send(client, example(client, "csv"), "company.csv"))
    columns = {f"column-{i}": c for i, c in enumerate(same.context["chosen"])}
    rematch = client.post(URL, {"sheet": same.context["sheet"], "rematch": "1", **columns})
    assert [c["chosen"] for c in rematch.context["columns"]] == same.context["chosen"]
    confirm(client, same)  # the same matching again: saved as it was, no new audit row
    assert AuditLog.objects.filter(entity_type="ImportMatching").count() == 1
    expired = client.post(URL, {"sheet": "not-signed", "column-0": "full_name"})
    assert expired.status_code == 302 and expired.url == URL

    again = send(client, example(client, "csv"), "company.csv")  # every column known now
    assert "preview" in again.context and "columns" not in again.context  # no match page
    assert again.context["chosen_orders"] == {"hire_date": "DMY", "end_date": "DMY"}  # used
    preview = choose(client, URL, change_matching(client, URL, again), matching={"Office": ""})
    result = preview.context["preview"]
    assert result.changes == [] and preview.context["absent"][0] == "location"
    confirm(client, preview)
    assert ImportMatching.objects.get().columns["office"] == ""
    assert AuditLog.objects.filter(entity_type="ImportMatching", action="UPDATE").count() == 1


def test_the_excel_file_needs_no_question(admin_employee, login_as):
    """T-433: the same example as an Excel file, whose dates are real date cells: no question, the
    same six people; a matching that can't be used is refused before the preview: a needed
    field without a column, one field on two columns, full name together with first name
    (D-210)."""
    client = login_as(admin_employee)
    match = send(client, example(client, "xlsx"), "company.xlsx")
    preview = choose(client, URL, match)
    assert "question" not in preview.context, preview.context.get("errors")
    assert preview.context["preview"].created == 6
    confirm(client, preview)
    assert Employee.objects.get(employee_code="CX-211").hire_date == date(2022, 3, 2)

    for matching, problem in (
        ({"User ID": ""}, 'Choose the column that holds "User ID (employee code)".'),
        ({"Office": "job_title"}, '"Job title" is chosen for two columns: "Title" and "Office".'),
        ({"Office": "first_name"}, 'Choose either "Full name" or "First name" and "Last name"'),
        ({"Name": ""}, "Choose the column with the full name, or the two with first and last"),
    ):
        offered = change_matching(client, URL, send(client, example(client, "xlsx"), "c.xlsx"))
        page = choose(client, URL, offered, matching)
        assert any(problem in error for error in page.context["errors"]), page.context["errors"]
        assert "preview" not in page.context


def test_the_values_are_checked_line_by_line(org, login_as):
    """T-434: spaces are trimmed and emails lower-cased; a one-word name, an impossible date,
    dates written both ways, an address of another domain, a repeated ID or email and an
    unknown manager are each refused with their line, and nothing is imported (D-210)."""
    client = login_as(org.hr)
    people = Employee.objects.count()
    page = choose(client, URL, send(client, csv(",CX-9,nine@yourcompany.com,2024-01-08,")))
    assert page.context["errors"] == [
        "Line 2: first_name is required.",
        "Line 2: last_name is required.",
    ]
    page = choose(client, URL, send(client, csv(
        "Cher,CX-1,cher@yourcompany.com,2024-01-08,",
        "Ann Lee,CX-2,ann@yourcompany.com,31/02/2024,",
        "Bo Wu,CX-3,bo@gmail.com,2024-01-08,NOBODY",
        "Cy Do,CX-2,ANN@yourcompany.com,2024-01-08,",
    )))  # fmt: skip
    assert page.context["errors"] == [
        'Line 2: "Cher" needs a first and a last name.',
        'Line 3: Start date (working from) "31/02/2024" is not a date.',
    ]
    page = choose(client, URL, send(client, csv(
        "Ann Lee,CX-2,ann@yourcompany.com,13/01/2024,", "Bo Wu,CX-3,bo@yourcompany.com,01/13/2024,",
    )))  # fmt: skip
    assert page.context["errors"] == [
        '"Working from" writes its dates both day first and month first; use one way.'
    ]
    page = choose(client, URL, send(client, csv(
        "  Ann   Lee ,cx-2, Ann@YourCompany.com ,2024-01-08,",
        "Bo Wu,CX-3,bo@gmail.com,2024-01-08,NOBODY",
        "Cy Do,CX-2,ann@yourcompany.com,2024-01-08,",
    )))  # fmt: skip
    errors = page.context["errors"]
    assert "Line 3: manager_code NOBODY does not exist." in errors
    assert "Line 4: employee_code CX-2 repeats line 2." in errors
    assert "Line 4: email ann@yourcompany.com repeats line 2." in errors
    assert Employee.objects.count() == people
    page = choose(
        client, URL, send(client, csv("  Ann   Lee ,cx-2, Ann@YourCompany.com ,2024-01-08,"))
    )
    confirm(client, page)
    ann = Employee.objects.get(employee_code="CX-2")
    assert (ann.first_name, ann.last_name, ann.email) == ("Ann", "Lee", "ann@yourcompany.com")


def test_roles_never_come_from_a_file(org, login_as, tmp_path):
    """T-435: a file's admin or payroll columns are ignored and named, on the page and from the
    terminal: nobody gets or loses a role by a file; roles change on the employee's Admin page,
    audited; only HR admins may import, and pay also needs pay access — one rule,
    permissions.can_import (D-211)."""
    client = login_as(org.hr)
    head = "employee_code,email,first_name,last_name,hire_date,is_admin,is_payroll"
    data = (
        f"{head}\nDEV1,dev1@yourcompany.com,John,Kim,2024-01-08,true,true\n"
        "HR,hr@yourcompany.com,Hana,Ross,2024-01-08,false,false\n"
    )
    page = choose(client, URL, send(client, data.encode()))
    assert page.context["ignored"] == ["is_admin", "is_payroll"]
    confirm(client, page)
    path = tmp_path / "roles.csv"
    path.write_text(data)
    call_command("import_employees", str(path), stdout=(out := StringIO()))
    assert "Columns ignored: is_admin, is_payroll" in out.getvalue()
    org.dev1.refresh_from_db(), org.hr.refresh_from_db()
    assert not org.dev1.is_admin and not org.dev1.is_payroll and org.hr.is_admin

    org.dev1.is_payroll = True
    directory_admin.save_employee(org.hr, org.dev1)  # the Admin page's own save
    row = AuditLog.objects.filter(entity_id="DEV1", action="UPDATE").latest("pk")
    assert row.actor == org.hr and row.after == {"is_payroll": True}

    for person in (org.dev1, org.payroll, org.manager):
        assert login_as(person).get(URL).status_code in (302, 403)
    from apps.directory.services.permissions import can_import

    assert can_import(org.hr, "employees") and can_import(org.hr, "pay")
    assert not can_import(org.payroll, "employees") and not can_import(org.payroll, "pay")


def test_the_first_admin_is_made_by_createsuperuser(monkeypatch):
    """T-436: in an app without an active HR admin, createsuperuser makes an active employee the
    first admin, audited with system actor createsuperuser; once there is an admin it refuses
    anyone who isn't one (D-211)."""
    from tests.factories import EmployeeFactory

    first = EmployeeFactory(employee_code="E-1", is_admin=False)
    other = EmployeeFactory(employee_code="E-2", is_admin=False)
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "Long-Enough-Pass-1")
    call_command("createsuperuser", "--noinput", "--employee-code", "E-1", stdout=StringIO())
    first.refresh_from_db()
    assert first.is_admin and User.objects.get().employee == first
    row = AuditLog.objects.get(entity_id="E-1")
    assert (row.system_actor, row.before, row.after) == (
        "createsuperuser", {"is_admin": False}, {"is_admin": True},
    )  # fmt: skip
    from django.core.management.base import CommandError

    with pytest.raises(CommandError, match="is not an HR admin"):
        call_command("createsuperuser", "--noinput", "--employee-code", "E-2", stdout=StringIO())
    other.refresh_from_db()
    assert not other.is_admin


def test_leavers_and_people_missing_from_the_file(org, login_as, fixed_now):
    """T-437: a passed end date or a status like "terminated" ends employment now, with Admin →
    Deactivate's checks (reports to reassign, not yourself); without an end date the last day is
    today; a future end date keeps the person active and lists them as leaving; a status that
    contradicts the end date, or an unknown one, is a line error; active people who aren't in
    the file are listed and left alone (D-212)."""
    client = login_as(org.hr)
    head = "User ID,E-mail,First name,Last name,Working from,Leaving date,Status"

    def file(*lines):
        return ("\n".join([head, *lines]) + "\n").encode()

    dev1 = "DEV1,dev1@yourcompany.com,John,Kim,2024-01-08"
    dev2 = "DEV2,dev2@yourcompany.com,Sara,Ng,2024-01-08"
    mgr = "MANAGER,manager@yourcompany.com,Priya,Shah,2020-01-06"
    page = choose(client, URL, send(client, file(f"{mgr},2026-10-16,")))
    assert any("still manages 2 active people" in e for e in page.context["errors"])
    from tests.factories import TimeEntryFactory, TimesheetFactory

    sheet = TimesheetFactory(employee=org.dev1, week_start=date(2026, 10, 4))
    TimeEntryFactory(timesheet=sheet, work_date=date(2026, 10, 5))
    Employee.objects.filter(pk=org.ops1.pk).update(status="INACTIVE", end_date=date(2026, 9, 30))
    page = choose(client, URL, send(client, file(
        "DEV1,dev1@yourcompany.com,John,Kim,2026-10-06,,",  # after John's first hours
        "DEV2,dev2@yourcompany.com,Sara,Ng,2026-10-06,2026-10-01,",
        "N1,n1@yourcompany.com,Nia,New,2026-10-01,,",
    )))  # fmt: skip
    errors = page.context["errors"]
    assert "Line 2: This employee has time entries from Oct 5, 2026." in errors
    assert "Line 3: end_date is before hire_date." in errors
    with_manager = (
        file("N1,n1@yourcompany.com,Nia,New,2026-10-01,,")
        .replace(b"Status\n", b"Status,Reports to\n")
        .replace(b"2026-10-01,,\n", b"2026-10-01,,,OPS1\n")
    )
    page = choose(client, URL, send(client, with_manager))
    assert page.context["errors"] == ["Line 2: manager OPS1 is inactive."]
    admins = file(
        "CEO,ceo@yourcompany.com,Asha,Rao,2018-01-08,2026-10-16,",
        "HR,hr@yourcompany.com,Hana,Ross,2018-01-08,2026-10-16,",
    )
    errors = choose(client, URL, send(client, admins)).context["errors"]
    assert "The file would leave no active admin; at least one must remain." in errors
    page = choose(client, URL, send(client, file(
        f"{dev1},2026-10-16,active", f"{dev2},2027-01-31,terminated", f"{mgr},,on leave",
    )))  # fmt: skip
    assert page.context["errors"] == [
        "Line 4: status must be active or inactive (or current, employed, former, leaver, left, "
        "resigned, retired, terminated), not 'on leave'."
    ]
    page = choose(
        client,
        URL,
        send(client, file(f"{dev1},2026-10-16,active", f"{dev2},2027-01-31,terminated")),
    )
    assert page.context["errors"] == [
        "Line 2: status says active, but end_date 2026-10-16 has passed.",
        "Line 3: status says the person left, but end_date 2027-01-31 is still to come.",
    ]
    page = choose(client, URL, send(client, file(f"{dev1},2026-10-16,", f"{dev2},,Resigned",
                                                  f"{mgr},2027-01-31,")))  # fmt: skip
    result = page.context["preview"]
    today = timezone.localdate()
    assert result.ending == [
        ("DEV1", "John Kim", date(2026, 10, 16)), ("DEV2", "Sara Ng", today),
    ]  # fmt: skip
    assert result.leaving == [("MANAGER", "Priya Shah", date(2027, 1, 31))]
    missing = {code for code, _ in result.missing}
    assert "CEO" in missing and "HR" in missing and "DEV1" not in missing
    confirm(client, page)
    org.dev1.refresh_from_db(), org.dev2.refresh_from_db(), org.manager.refresh_from_db()
    assert (org.dev1.status, org.dev1.end_date) == ("INACTIVE", date(2026, 10, 16))
    assert (org.dev2.status, org.dev2.end_date) == ("INACTIVE", today)
    assert (org.manager.status, org.manager.end_date) == ("ACTIVE", date(2027, 1, 31))
    assert Employee.objects.get(pk=org.ceo.pk).status == "ACTIVE"  # missing: left alone
    import_row = AuditLog.objects.get(action="IMPORT")
    assert (import_row.after["ending"], import_row.after["leaving"]) == (2, 1)
