"""Admin → Data uploads (Change 22, D-228–D-234): one page for every kind of file, column matching
for every kind, the tasks file, Download current data and its round trip, the upload history and
the warnings before confirming. Every file here is made up."""

import hashlib
import io
import json
from io import StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse

from apps.compensation.models import PayRecord
from apps.directory.import_pages import KINDS
from apps.directory.models import Employee, Team
from apps.directory.services.uploads import read_file
from apps.projects.models import Project, Task
from apps.timesheets.models import TimeEntry
from tests.importing import confirm

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])
UPLOADS = reverse("admin:data_uploads")


def kind_url(key):
    return reverse("admin:data_upload", args=[key])


def send(client, key, data, name):
    return client.post(kind_url(key), {"file": SimpleUploadedFile(name, data)})


def fingerprint():
    """Everything an upload may change, as one hash per table."""

    def h(rows):
        return hashlib.sha256(json.dumps(rows, default=str, sort_keys=True).encode()).hexdigest()

    projects = [
        {**p, "tasks": sorted(Project.objects.get(pk=p["id"]).tasks.values_list("pk", flat=True))}
        for p in Project.objects.order_by("pk").values()
    ]
    return {
        "employees": h(list(Employee.objects.order_by("pk").values())),
        "teams": h(list(Team.objects.order_by("pk").values())),
        "projects": h(projects),
        "tasks": h(list(Task.objects.order_by("pk").values())),
        "pay": h(list(PayRecord.objects.order_by("pk").values())),
        "entries": h(list(TimeEntry.objects.order_by("pk").values())),
    }


def test_every_kind_goes_round_trip(demo_password, fixed_now, login_as):
    """T-484: on the demo company — leavers, managers, Code pending projects and tasks, pay
    corrections — every kind's Download current data, uploaded back unchanged, goes straight to
    the check (every column known), would change nothing, warns about nothing, and confirming
    it changes nothing; each import's own dry run (the command line's preview) of that file, with
    a new line added, changes nothing either (D-231, D-203)."""
    call_command("seed_demo", stdout=StringIO())
    hr = Employee.objects.filter(is_admin=True, status="ACTIVE").order_by("pk").first()
    client = login_as(hr)
    before = fingerprint()
    for key, kind in KINDS.items():
        download = client.get(reverse("admin:data_download", args=[key]))
        assert download.status_code == 200, key
        page = send(client, key, download.content, f"{key}.xlsx")
        assert "preview" in page.context, (
            key,
            page.context.get("errors"),
            "columns" in page.context,
        )
        result = page.context["preview"]
        assert not result.changes and page.context["warnings"] == [], (key, result.changes[:3])
        assert getattr(result, "created", 0) == getattr(result, "added", 0) == 0, key
        assert not getattr(result, "missing", []), key  # leavers are in the file too
        confirm(client, kind.url, page)
        table = read_file(f"{key}.xlsx", download.content, kind.columns)
        extra = {"teams": {"team": "Dry", "department": "Run"}}.get(key)
        rows = [*table.rows, {**dict.fromkeys(table.columns, ""), **extra}] if extra else table.rows
        kind.run(rows, columns=table.columns, actor=hr, dry_run=True)
    assert fingerprint() == before


def csv_of(*lines):
    return ("\n".join(lines) + "\n").encode()


def test_one_page_for_every_kind(org, login_as, monkeypatch):
    """T-481: Admin → Data uploads has a card per kind in the order they build on each other —
    Teams, People, Projects, Tasks, Pay — each with its last upload (when, who, result), its
    saved column matching, Upload, Download current data and the empty templates; the latest
    uploads and the guide are linked; the Admin header and the Employees list link it; the old
    import addresses open the new pages and a form posted to an old address is still handled;
    a kind someone may not upload (permissions.can_import) has no card and its pages are 403;
    only HR admins get in (D-228)."""
    client = login_as(org.hr)
    page = client.get(UPLOADS).content.decode()
    keys = ["teams", "employees", "projects", "tasks", "pay"]
    places = [page.index(f'id="card-{key}"') for key in keys]
    assert places == sorted(places) and page.count("No upload yet.") == 5
    for key in keys:
        assert f'href="{reverse("admin:data_download", args=[key])}"' in page
        assert f'href="{kind_url(key)}" id="upload-{key}"' in page
    assert 'id="guide-link"' in page and 'id="history-link"' in page and 'id="no-uploads"' in page
    assert 'id="data-uploads-link"' in client.get(reverse("admin:index")).content.decode()

    loaded = send(client, "teams", csv_of("team,department", "Quality,Operations"), "teams.csv")
    confirm(client, kind_url("teams"), loaded)
    card = client.get(UPLOADS).content.decode().split('id="card-teams"')[1].split("</section>")[0]
    assert "Last upload:" in card and "by Hana Reed — Imported. Teams imported: 1 created" in card
    assert "Column matching saved" in card

    old = {
        reverse("admin:directory_employee_import_data"): UPLOADS,
        reverse("admin:directory_employee_import"): kind_url("employees"),
        reverse("admin:directory_employee_import_kind", args=["projects"]): kind_url("projects"),
        reverse("admin:directory_employee_pay_import"): kind_url("pay"),
    }
    for address, now in old.items():
        assert client.get(address).url == now, address
    posted = client.post(
        reverse("admin:directory_employee_import_kind", args=["teams"]),
        {"file": SimpleUploadedFile("t.csv", csv_of("team,department", "Audit,Finance"))},
    )
    assert "preview" in posted.context  # a page still open on an old address works

    from apps.directory.services import permissions

    real = permissions.can_import
    monkeypatch.setattr(
        "apps.directory.upload_pages.can_import", lambda e, k: k != "pay" and real(e, k)
    )
    monkeypatch.setattr(
        "apps.directory.import_pages.can_import", lambda e, k: k != "pay" and real(e, k)
    )
    without_pay = client.get(UPLOADS).content.decode()
    assert 'id="card-pay"' not in without_pay and 'id="card-tasks"' in without_pay
    assert client.get(kind_url("pay")).status_code == 403
    assert client.get(reverse("admin:data_download", args=["pay"])).status_code == 403
    monkeypatch.undo()
    for person in (org.dev1, org.manager, org.payroll):
        assert login_as(person).get(UPLOADS).status_code == 403
        assert (
            login_as(person).get(reverse("admin:data_download", args=["teams"])).status_code == 403
        )


def test_column_matching_for_every_kind(org, login_as):
    """T-482: every kind's file may keep the company's column names: the usual names are a first
    guess on the matching page, HR confirms, the matching is saved for that kind (audited) and a
    file with the same columns then goes straight to the check, where "Change column matching"
    opens the page again; a file whose every column is a field's own name needs no page, one
    unknown column brings it; dates in the projects and pay files may be written as the company
    writes them, and the app asks day or month first only when the file can't show it (D-229)."""
    client = login_as(org.hr)
    company = csv_of("Project,Project Code,Open,Budget USD,Shoe size",
                     "Warehouse Audit,I-7781,yes,1000,42")  # fmt: skip
    match = send(client, "projects", company, "projects.csv")
    assert [c["chosen"] for c in match.context["columns"]] == ["name", "code", "active",
                                                              "budget", ""]  # fmt: skip
    assert match.context["needed"] == "Needed: the project's name."
    data = {"sheet": match.context["sheet"]}
    data.update({f"column-{c['index']}": c["chosen"] for c in match.context["columns"]})
    preview = client.post(kind_url("projects"), data)
    assert preview.context["preview"].created == 1 and preview.context["ignored"] == ["Shoe size"]
    confirm(client, kind_url("projects"), preview)
    assert Project.objects.get(code="I-7781").budget == 1000
    from apps.audit.models import AuditLog
    from apps.directory.models import ImportMatching

    saved = ImportMatching.objects.get(kind="projects")
    assert saved.columns == {"project": "name", "project_code": "code", "open": "active",
                             "budget_usd": "budget", "shoe_size": ""}  # fmt: skip
    assert AuditLog.objects.get(entity_type="ImportMatching").entity_id == "projects"
    again = send(client, "projects", company, "projects.csv")
    assert "preview" in again.context and "columns" not in again.context  # no page this time
    offered = client.post(kind_url("projects"), {
        "sheet": again.context["sheet"], "rematch": "1",
        **{f"column-{i}": c for i, c in enumerate(again.context["chosen"])},
    })  # fmt: skip
    assert [c["chosen"] for c in offered.context["columns"]] == again.context["chosen"]

    exact = send(client, "tasks", csv_of("name,code", "Data migration,DM"), "t.csv")
    assert "preview" in exact.context  # every column a field's own name
    unknown = send(client, "tasks", csv_of("name,code,colour", "Data migration,DM,red"), "t.csv")
    assert "columns" in unknown.context  # one unknown column: the page

    dates = csv_of("employee_code,pay_type,hourly_rate,effective_from", "DEV1,HOURLY,40,01/10/2026")
    question = send(client, "pay", dates, "pay.csv")
    assert question.context["question"]["example"] == "01/10/2026"
    answered = client.post(kind_url("pay"), {
        "sheet": question.context["sheet"], "order-effective_from": "DMY",
        **{f"column-{c['index']}": c["chosen"] for c in question.context["columns"]},
    })  # fmt: skip
    confirm(client, kind_url("pay"), answered)
    assert PayRecord.objects.get().effective_from.isoformat() == "2026-10-01"
    clear = csv_of("employee_code,pay_type,hourly_rate,effective_from", "DEV2,HOURLY,40,31/10/2026")
    assert "preview" in send(client, "pay", clear, "pay.csv").context  # 31: the day comes first


def test_the_tasks_file(org, login_as):
    """T-483: the tasks file has the rules of the projects file and Change 21: the template adds
    its tasks (a new one is standard and active unless the file says no; one without a code is
    Code pending; last in the lists), audited like Admin → Tasks; a code updates its task
    whatever its capitals and spaces; a line without a code finds the task by its name; a new
    code goes to the one Code pending task of that name; an empty flag leaves an existing task as
    it is; a merged task is never found; refused, nothing changed: a code that doesn't fit the
    format, a code or name twice, a name of a task with another code, two Code pending tasks of
    one name, too long, a flag that isn't true or false, no name (D-230, D-223)."""
    from apps.audit.models import AuditLog
    from apps.directory.import_pages import template_rows

    client = login_as(org.hr)
    template = csv_of(*(",".join(row) for row in template_rows("tasks")))
    confirm(client, kind_url("tasks"), send(client, "tasks", template, "tasks.csv"))
    dm, pending = Task.objects.get(code="DM"), Task.objects.get(name="Example Site visit")
    assert (dm.standard, dm.active) == (False, True)
    assert dm.description == "Moving old records into a new system"
    assert pending.code is None and not Task.objects.get(code="OLDREP").active
    assert Task.objects.get(code="CR").standard and list(Task.objects.all())[-1].code == "OLDREP"
    assert AuditLog.objects.filter(entity_type="Task", action="CREATE").count() == 4
    assert AuditLog.objects.filter(entity_type="Task", entity_id=f"pending #{pending.pk}").exists()

    merged = Task.objects.create(name="Merged one", active=False, merged_into=dm)
    changes = csv_of(
        "name,code,description,standard,active",
        "Data migration,  d m ,Renamed,,",  # by code, capitals and spaces don't count
        "Example Site visit,SV,,,",  # a new code goes to the Code pending task of that name
        "Example Code review,,,false,",  # no code: found by name; the flag changes it
        "Merged one,,,,",  # never found: a new task
    )
    confirm(client, kind_url("tasks"), send(client, "tasks", changes, "t.csv"))
    dm.refresh_from_db(), pending.refresh_from_db()
    assert (dm.name, dm.description, dm.standard, dm.active) == ("Data migration", "Renamed",
                                                                 False, True)  # fmt: skip
    assert pending.code == "SV" and not Task.objects.get(code="CR").standard
    added = Task.objects.filter(name="Merged one").exclude(pk=merged.pk).get()
    assert added.code is None and added.standard and added.active  # empty flags: true when new

    Task.objects.create(name="Twin")
    Task.objects.create(name="Twin")
    count = Task.objects.count()
    bad = send(client, "tasks", csv_of(
        "name,code,description,standard",
        "Something,D-1,,", "One,X1,,", "Two,x 1,,", "Data migration,DEV,,", "Twin,TW,,",
        f"{'n' * 81},,,", f"Long,,{'d' * 501},", "Flag,,,maybe", ",,No name,",
        "Data migration,NEWC,,",
    ), "t.csv")  # fmt: skip
    assert bad.context["errors"] == [
        'Line 2: "D-1" is not a task code. A code has 2 to 10 letters or digits (e.g. DEV).',
        'Line 4: task "Two" repeats line 3.',
        'Line 5: the name "Data migration" already belongs to DM.',
        'Line 6: 2 tasks called "Twin" have no code yet: set it in Admin → Projects → Tasks → '
        "Tasks to review.",
        "Line 7: name is longer than 80 characters.",
        "Line 8: description is longer than 500 characters.",
        "Line 9: standard must be true or false, not 'maybe'.",
        "Line 10: name is required.",
        'Line 11: the name "Data migration" already belongs to DM.',
        'Line 11: task "Data migration" repeats line 5.',
    ]
    assert Task.objects.count() == count
    from apps.directory.services.uploads import ImportRefused
    from apps.projects.services.task_import import import_tasks

    with pytest.raises(ImportRefused) as missing:
        import_tasks([], columns=["code"], actor=org.hr)
    assert missing.value.errors == ["Missing column(s): name"]


def workbook_rows(response):
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(response.content)).active
    return [[cell for cell in row] for row in sheet.iter_rows()]


def test_download_current_data(org, project, login_as, monkeypatch):
    """T-485: Download current data gives each kind's Excel file in exactly the columns its
    upload reads: dates as date cells, amounts and hours as numbers, codes as text (0042 keeps
    its zeros), true/false as words, formula-safe — and uploaded back, the guard is gone again;
    who may download is who may upload; a pay download needs pay access and is recorded in Pay
    views before the file is sent; every download is audited (D-231, D-202)."""
    from datetime import date
    from decimal import Decimal

    from apps.audit.models import AuditLog, PayView
    from apps.compensation.services.pay import add_pay

    org.dev1.employee_code = "0042"
    org.dev1.end_date = date(2027, 1, 31)
    org.dev1.save()
    Team.objects.create(name="=SUM(A1)", department="Tricky")
    add_pay(org.hr, org.dev2, "SALARIED", Decimal("80000"), None, date(2026, 1, 4),
            today=date(2026, 10, 21))  # fmt: skip
    add_pay(org.hr, org.dev2, "SALARIED", Decimal("85000"), None, date(2026, 1, 4),
            today=date(2026, 10, 21))  # fmt: skip  # a correction of the same date
    org.ops1.status, org.ops1.end_date = "INACTIVE", date(2026, 9, 30)
    org.ops1.save()
    client = login_as(org.hr)
    for key, kind in KINDS.items():
        response = client.get(reverse("admin:data_download", args=[key]))
        assert response["Content-Disposition"].startswith(f'attachment; filename="{key}-')
        rows = workbook_rows(response)
        assert [cell.value for cell in rows[0]] == list(kind.columns), key
        audit = AuditLog.objects.filter(entity_type="DataDownload", entity_id=key).get()
        assert audit.action == "EXPORT" and audit.actor == org.hr and audit.after["rows"]
    people = workbook_rows(client.get(reverse("admin:data_download", args=["employees"])))
    heads = [cell.value for cell in people[0]]
    dev1 = next(r for r in people[1:] if r[0].value == "0042")
    cell = dict(zip(heads, dev1, strict=True))
    assert cell["employee_code"].number_format == "@" and cell["status"].value == "active"
    assert cell["end_date"].value.date() == date(2027, 1, 31)
    assert cell["expected_weekly_hours"].value == 40
    left = next(r for r in people[1:] if r[0].value == "OPS1")  # who left is in the file too
    assert dict(zip(heads, [c.value for c in left], strict=True))["status"] == "inactive"
    teams = workbook_rows(client.get(reverse("admin:data_download", args=["teams"])))
    assert ["'=SUM(A1)", "Tricky"] in [[c.value for c in r] for r in teams]
    projects = workbook_rows(client.get(reverse("admin:data_download", args=["projects"])))
    assert [c.value for c in projects[1]][:3] == ["Customer Portal", "I-001", "true"]
    pay = workbook_rows(client.get(reverse("admin:data_download", args=["pay"])))
    assert len(pay) == 2  # one line per person and date: the correction, not both
    values = [c.value for c in pay[1]]  # employee_code, pay_type, effective_from, salary, rate
    assert values[:2] == ["DEV2", "SALARIED"] and values[2].date() == date(2026, 1, 4)
    assert values[3:] == [85000, 40.87]
    assert PayView.objects.filter(what="PAY_XLSX", viewer=org.hr).count() == 2
    back = send(client, "teams", client.get(reverse("admin:data_download", args=["teams"])).content,
                "teams.xlsx")  # fmt: skip
    assert back.context["preview"].changes == []  # '=SUM(A1) is read back as =SUM(A1)

    from apps.directory.services import permissions

    real = permissions.can_import
    monkeypatch.setattr(
        "apps.directory.upload_pages.can_import", lambda e, k: k != "pay" and real(e, k)
    )
    views = PayView.objects.count()
    assert client.get(reverse("admin:data_download", args=["pay"])).status_code == 403
    assert PayView.objects.count() == views  # no file, no row


def test_the_upload_history(org, project, login_as, monkeypatch, settings, fixed_now):
    """T-486: every upload is in the history as soon as it arrives — refused (with its refused
    lines), checked but not imported, or imported — with who, when, the file name, the kind and
    rows added, updated, ended (employment ended; projects closed) and refused, the result in
    words and never an amount; the file is kept and can be downloaded (audited); a pay file is
    kept in the payroll database, only with pay access, and recorded in Pay views; after
    UPLOAD_FILES_KEEP_DAYS days the files are removed — when Data uploads opens, or by the
    command — and the removal is audited; no file chosen is asked for again, a file that can't be
    read at all is refused and listed; a page still open from before Change 22 (no upload number)
    is checked and imported without a history row; HR admins only (D-232, D-207, D-202)."""
    from datetime import timedelta

    import time_machine

    from apps.audit.models import AuditLog, PayView
    from apps.compensation.models import PayUploadFile
    from apps.directory.models import DataUpload

    client = login_as(org.hr)
    refused = csv_of("team,department", "Ops,", "Ops2,")
    send(client, "teams", refused, "bad teams.csv")
    send(client, "teams", csv_of("team,department", "Audit,Finance"), "teams.csv")  # not confirmed
    closing = send(client, "projects", csv_of("name,code,active", "Customer Portal,I-001,false"),
                   "projects.csv")  # fmt: skip
    confirm(client, kind_url("projects"), closing)
    pay_file = csv_of("employee_code,pay_type,annual_salary,effective_from",
                      "DEV1,SALARIED,123456,2026-01-04")  # fmt: skip
    confirm(client, kind_url("pay"), send(client, "pay", pay_file, "pay.csv"))
    rows = list(DataUpload.objects.order_by("pk"))
    assert [(u.kind, u.status, u.file_name) for u in rows] == [
        ("teams", "REFUSED", "bad teams.csv"),
        ("teams", "CHECKED", "teams.csv"),
        ("projects", "IMPORTED", "projects.csv"),
        ("pay", "IMPORTED", "pay.csv"),
    ]
    assert rows[0].refused == 2 and rows[0].summary.startswith("2 problems. Line 2:")
    assert (rows[1].added, rows[1].summary) == (1, "It would create 1, update 0 and leave 0 "
                                                   "unchanged.")  # fmt: skip
    assert (rows[2].updated, rows[2].ended, rows[2].uploaded_by) == (1, 1, org.hr)
    assert rows[3].added == 1 and "123456" not in rows[3].summary and rows[3].file is None
    assert bytes(PayUploadFile.objects.get(upload_number=rows[3].pk).data) == pay_file
    assert bytes(rows[1].file) == csv_of("team,department", "Audit,Finance")

    page = client.get(reverse("admin:data_upload_history")).content.decode()
    assert page.count("<tr data-upload=") == 4 and "123456" not in page
    assert client.post(kind_url("teams"), {}).context["form"].errors  # no file: asked again
    broken = send(client, "teams", b"not an Excel file", "broken.xlsx")
    assert broken.context["errors"] == ["The Excel file can't be read. Save it as .xlsx again."]
    unread = DataUpload.objects.get(file_name="broken.xlsx")
    assert (unread.status, unread.refused, unread.summary) == (
        "REFUSED", 0, "1 problem. The Excel file can't be read. Save it as .xlsx again.",
    )  # fmt: skip
    from apps.directory.import_pages import KINDS as kinds
    from apps.directory.import_pages import _sign

    old_sheet = {"name": "old.csv", "headings": ["team", "department"], "notes": [],
                 "rows": [[2, ["Old page", "Archive"]]]}  # fmt: skip
    matched = {"sheet": _sign(kinds["teams"], old_sheet), "column-0": "team",
               "column-1": "department"}  # fmt: skip
    old_check = client.post(kind_url("teams"), matched)
    assert old_check.context["preview"].created == 1
    bad_sheet = {**old_sheet, "rows": [[2, ["Old page", ""]]]}
    old_bad = client.post(kind_url("teams"), {**matched, "sheet": _sign(kinds["teams"], bad_sheet)})
    assert old_bad.context["errors"] == ["Line 2: department is required."]
    confirm(client, kind_url("teams"), old_check)
    assert Team.objects.filter(name="Old page").exists()
    assert DataUpload.objects.count() == 5  # the four, and the broken file — none for the old page
    kept = client.get(reverse("admin:data_upload_file", args=[rows[1].pk]))
    assert (
        kept.content == bytes(rows[1].file)
        and 'filename="teams.csv"' in kept["Content-Disposition"]
    )
    assert AuditLog.objects.filter(entity_type="UploadFile", action="EXPORT").count() == 1
    paid = client.get(reverse("admin:data_upload_file", args=[rows[3].pk]))
    assert paid.content == pay_file
    assert PayView.objects.filter(what="PAY_UPLOAD", viewer=org.hr).count() == 1
    from apps.directory.services import permissions

    real = permissions.can_import
    monkeypatch.setattr(
        "apps.directory.upload_pages.can_import", lambda e, k: k != "pay" and real(e, k)
    )
    assert client.get(reverse("admin:data_upload_file", args=[rows[3].pk])).status_code == 403
    assert "pay.csv</a>" not in client.get(reverse("admin:data_upload_history")).content.decode()
    monkeypatch.undo()
    for person in (org.dev1, org.manager):
        assert login_as(person).get(reverse("admin:data_upload_history")).status_code == 403

    kept = list(DataUpload.objects.order_by("pk").values_list("pk", flat=True))
    with time_machine.travel(fixed_now + timedelta(days=31), tick=False):
        assert login_as(org.hr).get(UPLOADS).status_code == 200  # opening it removes them
    gone = DataUpload.objects.get(pk=rows[1].pk)
    assert gone.file is None and gone.file_removed_at is not None
    assert not PayUploadFile.objects.exists()
    assert client.get(reverse("admin:data_upload_file", args=[rows[1].pk])).status_code == 404
    removal = AuditLog.objects.get(entity_type="UploadFile", action="DELETE")
    assert removal.system_actor == "upload-retention"
    assert removal.after == {"uploads": kept, "kept_days": 30}
    assert "File removed" in client.get(reverse("admin:data_upload_history")).content.decode()

    settings.UPLOAD_FILES_KEEP_DAYS = 0
    send(client, "teams", csv_of("team,department", "Late,Finance"), "late.csv")  # removes too
    out = StringIO()
    with time_machine.travel(fixed_now + timedelta(days=32), tick=False):
        call_command("remove_old_upload_files", stdout=out)
    assert out.getvalue().strip() in ("Removed 1 kept upload file.", "Removed 0 kept upload files.")
    assert not DataUpload.objects.filter(file_removed_at__isnull=True).exclude(
        file_name="late.csv").exists()  # fmt: skip


def people_file(ending=(), status=None):
    """The test company's people file as it is, with these people's employment ending."""
    from apps.directory.services.importer import COLUMNS, current_rows

    lines = [",".join(COLUMNS)]
    for row in current_rows():
        if row["employee_code"] in ending:
            row = {**row, "end_date": "2026-10-16", "status": status or ""}
        lines.append(",".join(str(row[c] if row[c] is not None else "") for c in COLUMNS))
    return csv_of(*lines)


def test_warnings_before_confirming(org, project, login_as, settings, fixed_now):
    """T-487: the check warns — and confirming needs "I have checked this", also in the service —
    when more than UPLOAD_WARNING_PERCENT % of the active people would end their employment,
    when a manager who has people would have nobody, when a project or a task with logged hours
    would be closed, and when more than that share of projects or tasks would get another code;
    a file without warnings needs no tick; the setting changes the share; the warnings and the
    tick are kept in the history (D-233)."""
    from apps.directory.models import DataUpload
    from apps.directory.services import data_import
    from apps.directory.services.uploads import ImportRefused
    from apps.projects.models import Task
    from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory, task

    client = login_as(org.hr)
    page = send(client, "employees", people_file(ending=("DEV1", "DEV2")), "people.csv")
    assert page.context["warnings"] == [
        "2 of the 10 active people (20 %) would end their employment.",
        "MANAGER Priya Shah would have nobody reporting to them (2 now).",
    ]
    assert 'name="checked" value="1" id="checked" required' in page.content.decode()
    unticked = client.post(kind_url("employees"), {
        "confirm": "1", "payload": page.context["payload"], "sheet": page.context["sheet"],
        **{f"column-{i}": c for i, c in enumerate(page.context["chosen"])},
    })  # fmt: skip
    assert unticked.context["errors"] == [data_import.UNTICKED] and "preview" in unticked.context
    org.dev1.refresh_from_db()
    assert org.dev1.status == "ACTIVE"  # nothing changed
    confirm(client, kind_url("employees"), page)  # ticked
    org.dev1.refresh_from_db()
    assert org.dev1.status == "INACTIVE"
    saved = DataUpload.objects.filter(status="IMPORTED").get()
    assert saved.checked and len(saved.warnings) == 2 and saved.ended == 2
    with pytest.raises(ImportRefused) as refused:
        data_import.confirm("employees", KINDS["employees"].run, None, actor=org.hr,
                            warnings=["big"], ticked=False)  # fmt: skip
    assert refused.value.errors == [data_import.UNTICKED]

    settings.UPLOAD_WARNING_PERCENT = 50
    quiet = send(client, "employees", people_file(ending=("OPS1",)), "people.csv")
    assert quiet.context["warnings"] == ["OPSMGR Omar Diaz would have nobody reporting to them "
                                         "(1 now)."]  # fmt: skip
    settings.UPLOAD_WARNING_PERCENT = 10

    sheet = TimesheetFactory(employee=org.dev2, week_start=fixed_now.date().replace(day=11))
    TimeEntryFactory(timesheet=sheet, project=project, task=task("DEV"),
                     work_date=sheet.week_start.replace(day=12))  # fmt: skip
    for n in range(3):
        ProjectFactory(code=None, name=f"Pending {n}")
    closing = send(client, "projects", csv_of(
        "name,code,active", "Customer Portal,I-001,false", "Pending 0,I-5000,", "Pending 1,I-5001,",
    ), "projects.csv")  # fmt: skip
    assert closing.context["warnings"] == [
        "I-001 Customer Portal would be closed; it has 8.00 hours logged.",
        "2 of the 4 projects (50 %) would get a different code.",
    ]
    tasks = send(client, "tasks", csv_of("name,code,active", "Development,DEV,false"), "t.csv")
    assert tasks.context["warnings"] == ["DEV Development would be closed; it has 8.00 hours "
                                         "logged."]  # fmt: skip
    for n in range(2):
        Task.objects.create(name=f"Pending task {n}")
    recoded = csv_of("name,code", "Pending task 0,PT0", "Pending task 1,PT1")
    assert send(client, "tasks", recoded, "t.csv").context["warnings"] == [
        "2 of the 11 tasks (18 %) would get a different code."
    ]
    total = Task.objects.count()
    calm = send(client, "teams", csv_of("team,department", "Platform,Technology"), "teams.csv")
    assert calm.context["warnings"] == [] and "upload-warnings" not in calm.content.decode()
    assert total == Task.objects.count()


def test_the_guide_for_hr(org, login_as):
    """T-488: Data uploads → How to keep the data up to date shows docs/runbooks/maintaining-data.md
    as a page in the Admin — the one copy — with its headings, lists and pictures; the guide uses
    only the simple writing the app shows (no tables, quotes or code blocks) and every picture
    exists; everything is escaped and a link goes only to a web address; HR admins only (D-234)."""
    from apps.directory.services import guide

    assert guide.problems() == []
    pictures = guide.pictures()
    assert len(pictures) == 5 and all(path.startswith("directory/guide/") for _, path in pictures)
    client = login_as(org.hr)
    page = client.get(reverse("admin:data_uploads_guide")).content.decode()
    assert "<h2>Maintaining the data</h2>" in page and "<h3>A new joiner</h3>" in page
    assert '<img src="/static/directory/guide/data-uploads.png"' in page
    assert "<li>" in page and "<strong>Download current data</strong>" in page
    assert (
        'href="' + reverse("admin:data_uploads_guide") + '"' in client.get(UPLOADS).content.decode()
    )

    unsafe = guide.render(
        "<script>x</script> [here](javascript:alert(1)) [web](https://example.com)"
    )
    assert "<script>" not in unsafe and "&lt;script&gt;" in unsafe and "javascript:" not in unsafe
    assert '<a href="https://example.com" rel="noopener">web</a>' in unsafe
    assert guide.problems("| a | b |\n> quote\n![x](elsewhere.png)\n") == [
        "line 1: a table is not shown in the app",
        "line 2: a quote is not shown in the app",
        "line 3: a picture must be on its own line, from ../../apps/directory/static/",
        "picture elsewhere.png does not exist",
    ]
    assert guide.problems("Some **bold without its end.") == [
        "** is left in the page: unknown writing"
    ]
    for person in (org.dev1, org.manager):
        assert login_as(person).get(reverse("admin:data_uploads_guide")).status_code == 403
