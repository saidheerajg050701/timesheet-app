"""Admin → Import data: teams, employees, projects and pay from CSV and Excel (Change 16, D-203).
Every file here is made up."""

import csv
import io
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings as project_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook

from apps.audit.models import AuditLog
from apps.compensation.models import PayRecord
from apps.directory import import_pages
from apps.directory.import_pages import KINDS
from apps.directory.models import AccountLink, Employee, Team, User
from apps.directory.services import uploads
from apps.directory.services.uploads import LINE, ImportRefused, read_file
from apps.projects.models import Project, Task
from tests.factories import ProjectFactory, TeamFactory, default_tasks
from tests.importing import choose

pytestmark = pytest.mark.django_db

ROOT = Path(project_settings.BASE_DIR)
KNOWN = ("employee_code", "email", "hire_date", "hours", "flag")


def csv_of(header, *lines):
    return ("\n".join([header, *lines]) + "\n").encode()


def excel_of(*rows, other_sheet=False):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if other_sheet:
        book.create_sheet("Notes").append(["not read"])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def refused(name, data):
    with pytest.raises(ImportRefused) as problem:
        read_file(name, data, KNOWN)
    return problem.value.errors


def upload(client, key, data, name="file.csv", matching=None, orders=None):
    """Upload a file; for the employees file also take the proposed column matching (D-210)."""
    page = client.post(KINDS[key].url, {"file": SimpleUploadedFile(name, data)})
    return choose(client, KINDS[key].url, page, matching, orders)


def confirm(client, key, page):
    """Confirm a preview; a file with warnings with "I have checked this" ticked (D-233)."""
    data = {"confirm": "1", "payload": page.context["payload"]}
    if page.context.get("warnings"):
        data["checked"] = "1"
    return client.post(KINDS[key].url, data, follow=True)


def load(client, key, data, name="file.csv"):
    """Upload and confirm; the preview's result."""
    page = upload(client, key, data, name)
    assert "errors" not in page.context, page.context.get("errors")
    confirm(client, key, page)
    return page.context["preview"]


# --- reading a file ---------------------------------------------------------------------------


def test_columns_are_found_by_their_names():
    """T-407: columns in any order, by heading, whatever its capitals, spaces or hyphens; unknown
    ones are left out and named; blank lines are skipped and lines keep their number; a file
    written with ";" is read; a doubled heading, no headings, and a value too many are refused
    with their line (D-203)."""
    table = read_file(
        "x.csv",
        csv_of(
            "Hire-Date,Salary,E-Mail,Employee Code", "2026-01-05,99000,a@x,E1", ",,,", ",,b@x,E2"
        ),
        (*KNOWN, "e_mail"),
    )
    assert table.columns == ["hire_date", "e_mail", "employee_code"]
    assert table.ignored == ["Salary"]
    assert table.rows == [
        {"hire_date": "2026-01-05", "e_mail": "a@x", "employee_code": "E1", LINE: 2},
        {"hire_date": "", "e_mail": "b@x", "employee_code": "E2", LINE: 4},
    ]
    table = read_file("x.csv", "﻿employee_code;email\nE1;a,b\n".encode(), KNOWN)
    assert table.rows[0]["email"] == "a,b"
    assert refused("x.csv", csv_of("email,E-Mail,email", "a,b,c")) == [
        "Column(s) found more than once: email."
    ]
    assert refused("x.csv", b"") == ["The first line must hold the column names."]
    assert refused("x.csv", csv_of("employee_code,email", "E1,a@x", "E2,Smith, Jr")) == [
        "Line 3: more values than columns. Put a value with a comma in quotes."
    ]


def test_excel_files_are_read_like_csv(monkeypatch):
    """T-408: an Excel file gives the same rows: dates, whole and broken numbers, yes/no cells and
    text; only its first sheet is read, and the preview says so; Excel errors are named with
    their line; an old, broken, password-protected or far too large file is refused plainly
    (D-203)."""
    data = excel_of(
        ["Employee Code", "Hire date", "Hours", "Flag", "Colour"],
        ["0042", date(2026, 1, 5), 37.5, True, "red"],
        [],
        [7001, datetime(2026, 2, 1), 40.0, False, None],
        other_sheet=True,
    )
    table = read_file("people.xlsx", data, KNOWN)
    assert table.rows == [
        {"employee_code": "0042", "hire_date": "2026-01-05", "hours": "37.5", "flag": "true",
         LINE: 2},
        {"employee_code": "7001", "hire_date": "2026-02-01", "hours": "40", "flag": "false",
         LINE: 4},
    ]  # fmt: skip
    assert table.ignored == ["Colour"] and "Only the first sheet" in table.notes[0]
    assert read_file("people.xlsx", excel_of(["email"], ["a"]), KNOWN).notes == []
    broken = excel_of(["employee_code", "hours"], ["E1", "#N/A"])
    assert refused("people.xlsx", broken) == ["Line 2: hours holds the Excel error #N/A."]
    assert "password-protected" in refused("old.xls", b"\xd0\xcf\x11\xe0rest")[0]
    assert "password-protected" in refused("secret.xlsx.csv", b"\xd0\xcf\x11\xe0rest")[0]
    assert refused("people.xlsx", b"PK\x03\x04 nonsense") == [
        "The Excel file can't be read. Save it as .xlsx again."
    ]
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.writestr("xl/workbook.xml", b"0" * (uploads.MAX_UNPACKED + 1))
    assert refused("people.xlsx", bomb.getvalue()) == ["The Excel file is too large when unpacked."]
    monkeypatch.setattr(uploads, "MAX_ROWS", 2)
    assert "more than 2 lines" in refused("x.csv", csv_of("email", "a", "b", "c"))[0]


# --- the four files -----------------------------------------------------------------------------


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_the_templates_fill_an_empty_app(admin_employee, login_as, extension):
    """T-409: the four template files, downloaded as CSV or Excel and imported in their order, fill
    an app that holds nothing but its first admin; importing all of them again changes
    nothing and adds nothing (D-203)."""
    default_tasks()
    client = login_as(admin_employee)
    url = "admin:directory_employee_import_template"
    files = {
        key: client.get(reverse(url, args=[key, extension])).content
        for key in ("teams", "employees", "projects", "pay")
    }
    stored = (Team, Employee, Project, PayRecord, AuditLog)
    for key, data in files.items():
        before = [model.objects.count() for model in stored]
        page = upload(client, key, data, f"{key}.{extension}")
        assert page.context["preview"].changes, page.context.get("errors")
        assert [model.objects.count() for model in stored] == before, key  # only a preview
        confirm(client, key, page)
    assert Team.objects.filter(name__startswith="Example").count() == 3
    assert Employee.objects.count() == 6 + 1
    dan = Employee.objects.get(employee_code="EX-112")
    assert dan.manager.employee_code == "EX-110" and dan.expected_weekly_minutes == 1800
    assert dan.team.department == "Production" and dan.hire_date == date(2023, 6, 1)
    assert not Employee.objects.get(employee_code="EX-120").is_payroll  # never from a file
    assert Employee.objects.get(employee_code="EX-090").status == "INACTIVE"
    website = Project.objects.get(code="I-7001")  # the company's codes, as given (D-221)
    assert (website.name, website.budget) == ("Example Website", Decimal("25000.00"))
    assert {t.code for t in website.tasks.all()} == {"PLN", "DES", "DEV", "TST"}
    assert not Project.objects.get(code="I-3900").active
    assert Project.objects.get(name="Example Internal Work").code is None  # Code pending
    assert PayRecord.objects.count() == 6
    ex120 = Employee.objects.get(employee_code="EX-120")
    assert PayRecord.objects.get(employee_id=ex120.pk).hourly_rate == Decimal("30.00")

    before = AuditLog.objects.exclude(action="IMPORT").count()
    for key, data in files.items():
        result = upload(client, key, data, f"{key}.{extension}").context["preview"]
        assert result.changes == [] and result.unchanged > 0, key
    assert AuditLog.objects.exclude(action="IMPORT").count() == before
    assert client.get(reverse(url, args=["pay", "exe"])).status_code == 404
    assert client.get(reverse(url, args=["secrets", "csv"])).status_code == 404


def test_teams_file(org, login_as):
    """T-410: teams are added and their department updated, audited; the same name in other
    capitals, a repeated name, a missing department and a name too long are line errors — the
    same rule the employees file uses (D-203)."""
    TeamFactory(name="Support", department="Operations")
    client, teams = login_as(org.hr), Team.objects.count()
    result = load(
        client,
        "teams",
        csv_of("department,team", "IT,Support", "Sales,Field", "Technology,Platform"),
    )
    assert (result.created, result.updated, result.unchanged) == (1, 1, 1)
    assert ("Support", "updated", {"department": ("Operations", "IT")}) in result.changes
    rows = AuditLog.objects.filter(entity_type="Team").values_list("action", "entity_id", "actor")
    assert set(rows) == {("UPDATE", "Support", org.hr.pk), ("CREATE", "Field", org.hr.pk)}
    page = upload(client, "teams", csv_of(
        "team,department", "SUPPORT,IT", "New,", f"{'x' * 101},IT", "Field,Sales",
        "Field,Sales"))  # fmt: skip
    assert page.context["errors"] == [
        "Line 3: department is required.",
        "Line 4: team is longer than 100 characters.",
        'Line 6: team "Field" repeats line 5.',
    ]
    page = upload(client, "teams", csv_of("team,department", "SUPPORT,IT"))
    assert page.context["errors"] == ['Line 2: team "SUPPORT" is written "Support" elsewhere.']
    assert upload(client, "teams", csv_of("team", "A")).context["errors"] == [
        'Choose the column that holds "Department".'  # the matching page (D-229)
    ]
    assert Team.objects.count() == teams + 1


def test_employees_file_with_only_some_columns(org, login_as):
    """T-411: only the ID, email, names and start date are required (job title too since Change
    18 is optional, D-210); a column the file doesn't have changes nothing for who exists and
    starts as usual for who is new; expected hours come in quarter hours; a new team needs a
    department, a known one doesn't; one team can't get two departments (D-203)."""
    client = login_as(org.hr)
    head = "employee_code,email,first_name,last_name,job_title,hire_date"
    dev1 = "DEV1,dev1@yourcompany.com,John,Kim,Staff Engineer,2024-01-08"
    new = "N1,new@yourcompany.com,Nia,New,Analyst,2026-10-01"
    Employee.objects.filter(pk=org.dev1.pk).update(location="Dallas", expected_weekly_minutes=1800)
    page = upload(client, "employees", csv_of(head, dev1, new))
    assert page.context["absent"][:3] == ["team", "department", "manager_code"]
    assert page.context["preview"].changes[0] == (
        "DEV1", "updated", {"job_title": ("Software Engineer", "Staff Engineer")},
    )  # fmt: skip
    confirm(client, "employees", page)
    org.dev1.refresh_from_db()
    assert (org.dev1.location, org.dev1.manager, org.dev1.team.name) == (
        "Dallas",
        org.manager,
        "Platform",
    )
    added = Employee.objects.get(employee_code="N1")
    assert (added.status, added.manager, added.expected_weekly_minutes) == ("ACTIVE", None, 2400)
    assert not added.is_admin and not added.is_payroll
    org.hr.refresh_from_db()
    assert org.hr.is_admin

    more = f"{head},team,department,expected_weekly_hours"
    result = load(client, "employees", csv_of(more, f"{dev1},Platform,,32.25", f"{new},,,"))
    assert result.changes == [("DEV1", "updated", {"expected_weekly_minutes": (1800, 1935)})]
    errors = upload(client, "employees", csv_of(
        more, f"{dev1},Platform,,12.1", f"{new},,,many",
    )).context["errors"]  # fmt: skip
    assert errors == [
        "Line 2: expected_weekly_hours must be 0.25 to 80 in quarter hours, not '12.1'.",
        "Line 3: expected_weekly_hours must be 0.25 to 80 in quarter hours, not 'many'.",
    ]
    errors = upload(client, "employees", csv_of(
        more, f"{dev1},Brand New,,", f"{new},platform,,",
        "N2,n2@yourcompany.com,A,B,C,2026-10-01,Field,Sales,",
        "N3,n3@yourcompany.com,A,B,C,2026-10-01,Field,Support,",
    )).context["errors"]  # fmt: skip
    assert errors == [
        'Line 3: team "platform" is written "Platform" elsewhere.',
        'Line 5: team "Field" has department "Support", but "Sales" on line 4.',
        'Line 2: department is required when team is set, because "Brand New" is new.',
    ]


def test_projects_file(org, login_as):
    """T-412: the code column is the company's code, taken as given (capitals and spaces don't
    matter): an existing code updates that project (also its name), a new code adds the project
    with it or gives it to the one Code pending project of that name; a line without a code
    finds the project by its name or adds one with Code pending; a new code must fit the format,
    a code is never twice in a file; budget, dates and tasks are checked; a missing column
    changes nothing, empty tasks mean the standard tasks for a new project (D-227); audited
    like the Admin's own pages (D-203, D-221)."""
    default_tasks()
    Task.objects.filter(code="SEC").update(active=False)
    portal = ProjectFactory(code="I-001", name="Customer Portal")
    ProjectFactory(code="I-002", name="Twin")
    ProjectFactory(code="I-003", name="twin")
    audit = ProjectFactory(code=None, name="Warehouse Audit")  # added by an employee (D-218)
    client = login_as(org.hr)
    result = load(client, "projects", csv_of(
        "name,code,budget,costs_from,allowed_tasks",
        'CUSTOMER portal,i-001,"$1,500.50",2026-01-01,DEV; tst',
        "Fresh Start,,,,",
        "Brand New, i 4711 ,,,",
        "warehouse audit,I-8800,,,",
    ))  # fmt: skip
    assert (result.created, result.updated) == (2, 2)
    portal.refresh_from_db()
    assert (portal.code, portal.name, portal.budget) == (
        "I-001",
        "CUSTOMER portal",
        Decimal("1500.50"),
    )
    assert {t.code for t in portal.tasks.all()} == {"DEV", "TST"} and portal.active
    fresh = Project.objects.get(name="Fresh Start")
    assert fresh.code is None and fresh.budget is None and fresh.active  # Code pending
    assert fresh.tasks.count() == Task.objects.filter(active=True).count() == 8
    assert Project.objects.get(name="Brand New").code == "I4711"  # as given, normalized
    audit.refresh_from_db()
    assert (audit.code, audit.name) == ("I-8800", "warehouse audit")  # it got its code
    audited = AuditLog.objects.filter(entity_type="Project", actor=org.hr)
    assert {(r.action, r.entity_id) for r in audited} >= {
        ("UPDATE", "I-001"),
        ("CREATE", f"pending #{fresh.pk}"),
        ("CREATE", "I4711"),
        ("UPDATE", f"pending #{audit.pk}"),
    }

    renamed = load(client, "projects", csv_of("code,name", "i4711,Brand Newer"))
    assert renamed.changes == [
        ("I4711 Brand Newer", "updated", {"name": ("Brand New", "Brand Newer")})
    ]
    again = upload(client, "projects", csv_of("name,allowed_tasks", "fresh start,"))
    assert again.context["preview"].changes == [
        ("fresh start (Code pending)", "updated", {"name": ("Fresh Start", "fresh start")})
    ]
    assert Project.objects.count() == 6
    errors = upload(client, "projects", csv_of(
        "name,code,active,budget,costs_from,allowed_tasks",
        "Unknown,P-099,,,,", "Twin,,,,,", "Brand Newer,I-001,,,,", ",,maybe,-5,,XXX SEC",
        "One,,,12x,,", "One,,,,,", f"{'n' * 121},,,,,", "Two,I-9000,,,,", "Three,i-9000,,,,",
        "Customer Portal 2,I-0000000000000000000001,,,,",
    )).context["errors"]  # fmt: skip
    assert errors == [
        'Line 2: "P-099" is not a project code. A code starts with I, then letters, digits or '
        "dashes, at most 20 characters (e.g. I-4711).",
        'Line 3: I-002 and I-003 are both called "Twin": add the code column to say which.',
        'Line 4: the name "Brand Newer" already belongs to I4711.',
        "Line 5: name is required.",
        "Line 5: active must be true or false, not 'maybe'.",
        "Line 5: budget is not an amount like 25000.00.",
        "Line 5: task XXX does not exist.",
        "Line 5: task SEC is no longer active.",
        "Line 6: budget is not an amount like 25000.00.",
        'Line 7: project "One" repeats line 6.',
        "Line 8: name is longer than 120 characters.",
        'Line 10: project "Three" repeats line 9.',
        'Line 11: "I-0000000000000000000001" is too long: a project code has at most 20 '
        "characters.",
    ]
    assert Project.objects.count() == 6


def test_an_import_is_checked_then_all_or_nothing(
    org, login_as, mail_on, django_capture_on_commit_callbacks
):
    """T-413: HR admins only; a preview changes nothing; confirming imports the whole file, with
    one audit row naming file and counts, no email and no login account; a file with one bad
    line, or whose ground changed since the preview, imports nothing; a preview can't be
    altered or confirmed as another kind of import (D-203)."""
    head = "employee_code,email,first_name,last_name,job_title,hire_date"
    good = csv_of(
        head,
        "N1,n1@yourcompany.com,Nia,New,Analyst,2026-10-01",
        "N2,n2@yourcompany.com,Ned,New,Analyst,2026-10-01",
    )
    hub = reverse("admin:directory_employee_import_data")
    template = reverse("admin:directory_employee_import_template", args=["pay", "csv"])
    for person in (org.dev1, org.manager, org.payroll):
        client = login_as(person)
        for url in (hub, template, *(kind.url for kind in KINDS.values())):
            assert client.get(url).status_code == 403
            assert client.post(url, {"file": SimpleUploadedFile("x.csv", good)}).status_code == 403
    client = login_as(org.hr)
    people, rows, accounts = (
        Employee.objects.count(),
        AuditLog.objects.count(),
        User.objects.count(),
    )
    bad = csv_of(
        head,
        "N1,n1@yourcompany.com,Nia,New,Analyst,2026-10-01",
        "N2,n2@gmail.com,Ned,New,Analyst,2026-10-01",
    )
    page = upload(client, "employees", bad)
    assert len(page.context["errors"]) == 1 and "payload" not in page.context
    page = upload(client, "employees", good, "November people.csv")
    assert (Employee.objects.count(), AuditLog.objects.count()) == (people, rows)

    other = client.post(KINDS["teams"].url, {"confirm": "1", "payload": page.context["payload"]})
    assert other.status_code == 302 and other.url == KINDS["teams"].url
    taken = Employee.objects.create(employee_code="Z9", email="n2@yourcompany.com", first_name="Z",
                                    last_name="Z", job_title="Z")  # fmt: skip
    stale = confirm(client, "employees", page)
    assert "email n2@yourcompany.com already belongs to Z9" in stale.content.decode()
    assert Employee.objects.count() == people + 1 and AuditLog.objects.count() == rows
    taken.delete()
    with django_capture_on_commit_callbacks(execute=True):
        done = confirm(client, "employees", page)
    assert "Imported: 2 created" in done.content.decode()
    row = AuditLog.objects.get(action="IMPORT")
    assert (row.actor, row.entity_id) == (org.hr, "employees")
    assert row.after == {
        "file": "November people.csv", "lines": 2, "created": 2, "updated": 0, "unchanged": 0,
        "teams_created": 0, "ending": 0, "leaving": 0, "missing": people,
    }  # fmt: skip
    assert mail_on == [] and User.objects.count() == accounts and not AccountLink.objects.exists()


def test_the_import_pages_say_what_they_do(org, login_as):
    """T-414: the first page lists the files in order with what the app holds and the templates;
    each page names every column, needed or not; the preview names ignored columns and
    missing ones; an ignored column's values go nowhere; next to the demo company a warning
    appears (D-203). Since Change 22 the first page is Admin → Data uploads, with a card per
    file, tasks too; the old Import data address leads there (D-228)."""
    client = login_as(org.hr)
    listing = client.get(reverse("admin:directory_employee_changelist")).content.decode()
    hub = reverse("admin:data_uploads")
    assert f'href="{hub}" id="import-data"' in listing
    assert client.get(reverse("admin:directory_employee_import_data")).url == hub
    html = client.get(hub).content.decode()
    keys = ("teams", "employees", "projects", "tasks", "pay")
    places = [html.index(f'id="card-{key}"') for key in keys]
    assert places == sorted(places) and "demo-warning" not in html
    for key, kind in KINDS.items():
        page = client.get(reverse("admin:directory_employee_import_kind", args=[key]), follow=True)
        table = page.content.decode().split('id="import-columns"')[1].split("</table>")[0]
        needed = re.findall(r"<code>(\w+)</code></td><td>(?:<strong>)?(required|optional)", table)
        assert needed == [(c, "required") for c in kind.required] + [
            (c, "optional") for c in kind.optional
        ]
    assert client.get(reverse("admin:data_upload", args=["x"])).status_code == 404

    page = upload(client, "employees", csv_of(
        "employee_code,email,first_name,last_name,job_title,hire_date,Annual Salary,manger_code",
        "N1,n1@yourcompany.com,Nia,New,Analyst,2026-10-01,87654,EX",
    ))  # fmt: skip
    html = page.content.decode()
    assert "Annual Salary, manger_code" in html.split('id="ignored-columns"')[1][:200]
    assert "manager_code" in html.split('id="absent-columns"')[1][:200]
    data = import_pages.signing.loads(page.context["payload"], salt="import-employees")
    assert "87654" not in html and "87654" not in str(data)

    AuditLog.objects.create(action="CREATE", entity_type="DemoData", entity_id="seed_demo",
                            system_actor="seed_demo")  # fmt: skip
    for url in (hub, KINDS["pay"].url):
        assert 'id="demo-warning"' in client.get(url).content.decode()


def test_the_runbook_lists_exactly_the_columns():
    """T-415: docs/runbooks/real-data-import.md has one table per file with exactly the columns the
    import knows, each marked required or optional as the import has it, and the templates
    have exactly those columns with nothing but made-up rows (D-203)."""
    text = (ROOT / "docs/runbooks/real-data-import.md").read_text()
    for key, kind in KINDS.items():
        section = text.split(f"<!-- columns: {key} -->")[1].split("<!-- end -->")[0]
        found = re.findall(r"^\| `(\w+)` \| \**(required|optional)\** \|", section, re.M)
        assert dict(found) == {
            **dict.fromkeys(kind.required, "required"),
            **dict.fromkeys(kind.optional, "optional"),
        }, key
        with (ROOT / f"data/import-templates/{key}.csv").open(newline="") as file:
            header, *rows = csv.reader(file)
        assert sorted(header) == sorted(kind.columns) and rows
        assert all(len(row) == len(header) for row in rows)
    people = (ROOT / "data/import-templates/employees.csv").read_text().splitlines()[1:]
    assert all(line.startswith("EX-") and "@yourcompany.com" in line for line in people)
