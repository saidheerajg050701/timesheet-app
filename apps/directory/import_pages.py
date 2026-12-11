"""Admin → Employees → Import data (Change 16, D-203): the four files, in the order they build on
each other, and the one page each of them is uploaded, checked and confirmed on."""

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass

from django.conf import settings
from django.contrib import messages
from django.core import signing
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse

from apps.compensation.services import pay_import
from apps.directory.forms import ImportForm
from apps.directory.services import data_import, importer, team_import
from apps.directory.services.data_import import Upload
from apps.directory.services.uploads import ImportRefused, read_file
from apps.projects.services import project_import

MAX_AGE = 60 * 60  # a preview can be confirmed for an hour
TEMPLATES = settings.BASE_DIR / "data" / "import-templates"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _upserted(result, extra=""):
    return (
        f"create {result.created}, update {result.updated} and leave {result.unchanged} "
        f"unchanged{extra}"
    )


@dataclass(frozen=True)
class Kind:
    key: str
    title: str
    about: str
    required: dict  # {column: what it means}
    optional: dict
    run: Callable  # (rows, columns=, actor=, dry_run=) → result
    will: Callable  # result → "create 3, …", for the preview
    done: Callable  # result → the message after importing
    address: str  # URL name of its page
    back: str  # URL name of the list to go to afterwards

    @property
    def url(self):
        if self.address == "admin:directory_employee_import_kind":
            return reverse(self.address, args=[self.key])
        return reverse(self.address)

    @property
    def columns(self):
        return (*self.required, *self.optional)


KINDS = {
    kind.key: kind
    for kind in (
        Kind(
            key="teams",
            title="Import teams",
            about="Teams and their departments. You can skip this file when the employees file "
            "has both columns.",
            required=team_import.REQUIRED,
            optional=team_import.OPTIONAL,
            run=team_import.import_teams,
            will=_upserted,
            done=lambda r: (
                f"Teams imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged."
            ),
            address="admin:directory_employee_import_kind",
            back="admin:directory_team_changelist",
        ),
        Kind(
            key="employees",
            title="Import employees",
            about="Everyone, with their team and manager. Managers may come after their people "
            "in the file. Nobody gets a login account by this: send invitations afterwards.",
            required=importer.REQUIRED,
            optional=importer.OPTIONAL,
            run=importer.import_employees,
            will=lambda r: _upserted(r, f"; {r.teams_created} new team(s)"),
            done=lambda r: (
                f"Imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged, {r.teams_created} new team(s)."
            ),
            address="admin:directory_employee_import",
            back="admin:directory_employee_changelist",
        ),
        Kind(
            key="projects",
            title="Import projects",
            about="Projects with their budget and the tasks people may book on them.",
            required=project_import.REQUIRED,
            optional=project_import.OPTIONAL,
            run=project_import.import_projects,
            will=_upserted,
            done=lambda r: (
                f"Projects imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged."
            ),
            address="admin:directory_employee_import_kind",
            back="admin:projects_project_changelist",
        ),
        Kind(
            key="pay",
            title="Import pay",
            about="Salaries and hourly rates. Importing only adds pay records: an existing one is "
            "never changed, and a line identical to one is skipped.",
            required=pay_import.REQUIRED,
            optional=pay_import.OPTIONAL,
            run=pay_import.import_pay,
            will=lambda r: (
                f"add {r.added} pay record(s) ({r.corrections} correction(s) of a "
                f"record with the same date) and leave {r.unchanged} unchanged"
            ),
            done=lambda r: (
                f"Pay imported: {r.added} added ({r.corrections} correction(s)), "
                f"{r.unchanged} unchanged."
            ),
            address="admin:directory_employee_pay_import",
            back="admin:directory_employee_changelist",
        ),
    )
}


def kind_of(key):
    try:
        return KINDS[key]
    except KeyError:
        raise Http404("No such import.") from None


def _salt(kind):
    return f"import-{kind.key}"  # a preview of one kind can't be confirmed as another


def import_page(request, key, page, *, previewed=None):
    """Upload → check (nothing changes; every error with its line) → confirm. `page(template,
    title, **context)` renders inside the Admin; `previewed(upload)` is called for a preview."""
    kind, actor = kind_of(key), request.user.employee
    context = {
        "kind": kind,
        "form": ImportForm(),
        "demo": data_import.holds_demo_company(),
    }
    if "confirm" in request.POST:
        try:
            data = signing.loads(request.POST["payload"], salt=_salt(kind), max_age=MAX_AGE)
        except signing.BadSignature:
            messages.error(request, "The preview expired; upload the file again.")
            return redirect(kind.url)
        try:
            result = data_import.confirm(kind.key, kind.run, Upload(**data), actor=actor)
        except ImportRefused as exc:  # something changed since the preview
            return page("import.html", kind.title, **context, errors=exc.errors)
        messages.success(request, kind.done(result))
        return redirect(kind.back)
    if request.method == "POST":
        context["form"] = form = ImportForm(request.POST, request.FILES)
        if form.is_valid():
            file = form.cleaned_data["file"]
            try:
                table = read_file(file.name, file.read(), kind.columns)
                context.update(
                    ignored=table.ignored,
                    notes=table.notes,
                    absent=[c for c in kind.columns if c not in table.columns],
                )
                upload = Upload(file.name, table.columns, table.rows)
                context["preview"] = result = data_import.check(kind.run, upload, actor=actor)
            except ImportRefused as exc:
                context["errors"] = exc.errors
            else:
                context["will"] = kind.will(result)
                context["payload"] = signing.dumps(vars(upload), salt=_salt(kind), compress=True)
                if previewed:
                    previewed(upload)
    return page("import.html", kind.title, **context)


def template_rows(key):
    with (TEMPLATES / f"{key}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.reader(file))


def template_file(key, extension):
    """The template with made-up rows, as CSV or as Excel (made from the CSV: one source)."""
    kind = kind_of(key)
    rows = template_rows(kind.key)
    if extension == "csv":
        out = io.StringIO()
        csv.writer(out, lineterminator="\r\n").writerows(rows)
        response = HttpResponse("﻿" + out.getvalue(), content_type="text/csv; charset=utf-8")
    elif extension == "xlsx":
        from openpyxl import Workbook

        book = Workbook()
        book.active.title = kind.key
        for row in rows:
            book.active.append(row)
        for cells in book.active.columns:  # text, so an ID like 0042 keeps its zeros
            for cell in cells:
                cell.number_format = "@"
        data = io.BytesIO()
        book.save(data)
        response = HttpResponse(data.getvalue(), content_type=XLSX)
    else:
        raise Http404("Templates are CSV or Excel.")
    name = f"template-{kind.key}.{extension}"
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response
