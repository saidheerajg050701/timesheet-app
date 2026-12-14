"""Admin → Employees → Import data (Change 16, D-203): the four files, in the order they build on
each other, and the one page each of them is uploaded, checked and confirmed on.

The employees file may be the company's own (Change 18, D-210): after the upload HR matches its
columns to the fields (column_matching), and only then sees the preview. Who may import is
permissions.can_import (D-211)."""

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
from apps.directory.services import column_matching, data_import, importer, team_import
from apps.directory.services.data_import import Upload
from apps.directory.services.file_values import ORDERS
from apps.directory.services.permissions import can_import, ensure
from apps.directory.services.uploads import ImportRefused, Sheet, read_file, read_sheet
from apps.projects.services import project_import

MAX_AGE = 60 * 60  # a preview can be confirmed for an hour
TEMPLATES = settings.BASE_DIR / "data" / "import-templates"
EXAMPLES = settings.BASE_DIR / "data" / "import-examples"
EXAMPLE = "company-employees"  # made-up people under a company's own column names (D-210)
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
    matched: bool = False  # HR matches the file's columns first (Change 18, D-210)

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
            matched=True,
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
    """Upload → (match the columns) → check (nothing changes; every error with its line) →
    confirm. `page(template, title, **context)` renders inside the Admin; `previewed(upload)` is
    called for a preview."""
    kind, actor = kind_of(key), request.user.employee
    ensure(can_import(actor, kind.key))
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
        matching = data.pop("matching", None)
        then = None
        if matching:  # remember the matching with the import, in the same step

            def then():
                column_matching.save(actor, **matching)

        try:
            result = data_import.confirm(kind.key, kind.run, Upload(**data), actor=actor, then=then)
        except ImportRefused as exc:  # something changed since the preview
            return page("import.html", kind.title, **context, errors=exc.errors)
        messages.success(request, kind.done(result))
        return redirect(kind.back)
    if kind.matched and "sheet" in request.POST:
        return _matched(request, kind, actor, page, context, previewed)
    if request.method == "POST":
        context["form"] = form = ImportForm(request.POST, request.FILES)
        if form.is_valid():
            file = form.cleaned_data["file"]
            try:
                if kind.matched:
                    sheet = read_sheet(file.name, file.read())
                    return _match_page(kind, page, context, sheet)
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


def _match_page(kind, page, context, sheet, chosen=None, orders=None, **more):
    """The file's columns, each with its first values and the field it holds; the saved
    matching and its date orders are offered for a new file (D-210)."""
    saved = column_matching.saved_matching()
    chosen = chosen or column_matching.propose(sheet.headings, saved)
    if orders is None:
        orders = dict(saved.orders) if saved else {}
    columns = [
        {
            "index": index,
            "heading": heading or f"(column {index + 1}, no name)",
            "samples": [cells[index] for _, cells in sheet.rows[: column_matching.SAMPLES]],
            "chosen": chosen[index],
        }
        for index, heading in enumerate(sheet.headings)
    ]
    return page(
        "import_match.html",
        kind.title,
        **context,
        **more,
        sheet=signing.dumps(vars(sheet), salt=_salt(kind), compress=True),
        columns=columns,
        fields=column_matching.FIELDS,
        orders=orders,
        order_choices=ORDERS,
        notes=sheet.notes,
    )


def _matched(request, kind, actor, page, context, previewed):
    """The matching was sent: check it, ask about dates if needed, then the preview."""
    try:
        sheet = Sheet(**signing.loads(request.POST["sheet"], salt=_salt(kind), max_age=MAX_AGE))
    except signing.BadSignature:
        messages.error(request, "The file expired; upload it again.")
        return redirect(kind.url)
    fields = column_matching.FIELDS
    chosen = [request.POST.get(f"column-{index}", "") for index in range(len(sheet.headings))]
    chosen = [c if c in fields else "" for c in chosen]
    orders = {
        name: request.POST[f"order-{name}"]
        for name in column_matching.DATES
        if request.POST.get(f"order-{name}") in ORDERS
    }
    if "rematch" in request.POST:
        return _match_page(kind, page, context, sheet, chosen, orders)  # the preview's choice
    if problems := column_matching.problems(sheet.headings, chosen):
        return _match_page(kind, page, context, sheet, chosen, orders, errors=problems)
    try:
        applied = column_matching.apply(sheet, chosen, orders)
        if applied.question:
            return _match_page(
                kind, page, context, sheet, chosen, orders, question=applied.question
            )
        upload = Upload(sheet.name, applied.columns, applied.rows)
        result = data_import.check(kind.run, upload, actor=actor)
    except ImportRefused as exc:
        return _match_page(kind, page, context, sheet, chosen, orders, errors=exc.errors)
    matching = {"headings": sheet.headings, "matching": chosen, "orders": applied.orders}
    if previewed:
        previewed(upload)
    return page(
        "import.html",
        kind.title,
        **context,
        preview=result,
        will=kind.will(result),
        ignored=applied.ignored,
        absent=[c for c in kind.columns if c not in applied.columns],
        notes=sheet.notes,
        names=applied.names,
        used=[(sheet.headings[i], fields[c]) for i, c in enumerate(chosen) if c],
        orders={fields[name]: ORDERS[order] for name, order in applied.orders.items()},
        sheet=request.POST["sheet"],
        chosen=chosen,
        chosen_orders=orders,
        payload=signing.dumps(
            {**vars(upload), "matching": matching}, salt=_salt(kind), compress=True
        ),
    )


def template_rows(key):
    with (TEMPLATES / f"{key}.csv").open(newline="", encoding="utf-8") as file:
        return list(csv.reader(file))


def template_file(key, extension):
    """The template with made-up rows, as CSV or as Excel (made from the CSV: one source). The
    key EXAMPLE gives the made-up company file with its own column names (D-210); in Excel its
    dates are real date cells."""
    if key == EXAMPLE:
        return _file(EXAMPLE, _csv(EXAMPLES / f"{EXAMPLE}.csv"), extension, dates=True)
    kind = kind_of(key)
    return _file(f"template-{kind.key}", template_rows(kind.key), extension, sheet=kind.key)


def _csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.reader(file))


def _file(name, rows, extension, *, sheet="Employees", dates=False):
    if extension == "csv":
        out = io.StringIO()
        csv.writer(out, lineterminator="\r\n").writerows(rows)
        response = HttpResponse("﻿" + out.getvalue(), content_type="text/csv; charset=utf-8")
    elif extension == "xlsx":
        from openpyxl import Workbook

        book = Workbook()
        book.active.title = sheet
        for row in rows:
            book.active.append(row)
        for cells in book.active.columns:  # text, so an ID like 0042 keeps its zeros
            for cell in cells:
                cell.number_format = "@"
                if dates and cell.row > 1 and (day := _iso_date(cell.value)):
                    cell.value, cell.number_format = day, "dd/mm/yyyy"
        data = io.BytesIO()
        book.save(data)
        response = HttpResponse(data.getvalue(), content_type=XLSX)
    else:
        raise Http404("Templates are CSV or Excel.")
    response["Content-Disposition"] = f'attachment; filename="{name}.{extension}"'
    return response


def _iso_date(value):
    """A date written day first (the example file's way) as a real date, for the Excel copy."""
    from apps.directory.services.file_values import DAY_FIRST, NotADate, to_date

    if not value or not any(ch in str(value) for ch in "/.-"):
        return None
    try:
        return to_date(value, DAY_FIRST)
    except NotADate:
        return None
