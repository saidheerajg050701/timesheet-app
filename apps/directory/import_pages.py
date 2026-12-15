"""Admin → Data uploads (Change 16, D-203; Change 22, D-228–D-233): the five files, in the order
they build on each other, and the one flow each of them is uploaded, matched, checked and
confirmed through.

Every file arrives in the upload history first (upload_history.start, D-232). Its columns are
matched to the kind's fields (column_matching, D-229) — on a page when a column is unknown, or
straight away when every column is known. The check shows what the file would do and what is big
about it (upload_warnings, D-233); a file with warnings is imported only with "I have checked
this". Who may upload, and download the current data, is permissions.can_import (D-211)."""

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
from apps.directory.services import (
    column_matching,
    data_import,
    importer,
    team_import,
    upload_history,
)
from apps.directory.services.data_import import Upload
from apps.directory.services.file_values import ORDERS
from apps.directory.services.permissions import can_import, ensure
from apps.directory.services.uploads import ImportRefused, Sheet, read_sheet
from apps.projects.services import project_import, task_import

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
    label: str  # the card's name on Data uploads
    about: str
    required: dict  # {column: what it means}
    optional: dict
    run: Callable  # (rows, columns=, actor=, dry_run=) → result
    will: Callable  # result → "create 3, …", for the preview
    done: Callable  # result → the message after importing
    rows: Callable  # () → the current data in this file's columns (D-231)

    @property
    def title(self):
        return f"Upload {self.label.lower()}"

    @property
    def url(self):
        return reverse("admin:data_upload", args=[self.key])

    @property
    def columns(self):
        return (*self.required, *self.optional)

    @property
    def spec(self):
        return column_matching.spec_for(self.key)


KINDS = {
    kind.key: kind
    for kind in (
        Kind(
            key="teams",
            label="Teams",
            about="Teams and their departments. You can skip this file when the people file "
            "has both columns.",
            required=team_import.REQUIRED,
            optional=team_import.OPTIONAL,
            run=team_import.import_teams,
            will=_upserted,
            done=lambda r: (
                f"Teams imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged."
            ),
            rows=team_import.current_rows,
        ),
        Kind(
            key="employees",
            label="People",
            about="Everyone, with their team and manager. Managers may come after their people "
            "in the file. Nobody gets a login account by this: people create their own login, or "
            "you send invitations.",
            required=importer.REQUIRED,
            optional=importer.OPTIONAL,
            run=importer.import_employees,
            will=lambda r: _upserted(r, f"; {r.teams_created} new team(s)"),
            done=lambda r: (
                f"Imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged, {r.teams_created} new team(s)."
            ),
            rows=importer.current_rows,
        ),
        Kind(
            key="projects",
            label="Projects",
            about="Projects with their company code, budget and the tasks people may book on them.",
            required=project_import.REQUIRED,
            optional=project_import.OPTIONAL,
            run=project_import.import_projects,
            will=_upserted,
            done=lambda r: (
                f"Projects imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged."
            ),
            rows=project_import.current_rows,
        ),
        Kind(
            key="tasks",
            label="Tasks",
            about="Tasks with their company code, and whether every new project starts with them.",
            required=task_import.REQUIRED,
            optional=task_import.OPTIONAL,
            run=task_import.import_tasks,
            will=_upserted,
            done=lambda r: (
                f"Tasks imported: {r.created} created, {r.updated} updated, "
                f"{r.unchanged} unchanged."
            ),
            rows=task_import.current_rows,
        ),
        Kind(
            key="pay",
            label="Pay",
            about="Salaries and hourly rates. Uploading only adds pay records: an existing one is "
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
            rows=pay_import.current_rows,
        ),
    )
}


def kind_of(key):
    try:
        return KINDS[key]
    except KeyError:
        raise Http404("No such upload.") from None


def _salt(kind):
    return f"import-{kind.key}"  # a preview of one kind can't be confirmed as another


def _sign(kind, value):
    return signing.dumps(value, salt=_salt(kind), compress=True)


def _unsign(kind, text):
    return signing.loads(text, salt=_salt(kind), max_age=MAX_AGE)


@dataclass
class Step:
    """What one request of the flow works with: the kind, who, how a page is drawn."""

    request: object
    kind: Kind
    actor: object
    page: Callable  # (template, title, **context) → response
    previewed: Callable | None
    context: dict


def import_page(request, key, page, *, previewed=None):
    """Upload → match the columns (skipped when every column is known) → check (nothing
    changes; every error with its line; warnings) → confirm. `page(template, title, **context)`
    draws inside the Admin; `previewed(upload)` is called for a preview (pay: Pay views)."""
    kind, actor = kind_of(key), request.user.employee
    ensure(can_import(actor, kind.key))
    step = Step(
        request,
        kind,
        actor,
        page,
        previewed,
        {"kind": kind, "form": ImportForm(), "demo": data_import.holds_demo_company()},
    )
    if "confirm" in request.POST:
        return _confirm(step)
    if "sheet" in request.POST:
        return _matched(step)
    if request.method == "POST":
        return _received(step)
    return page("upload.html", kind.title, **step.context)


def _received(step):
    """A file arrived: keep it in the history, read it, then match or check it."""
    form = ImportForm(step.request.POST, step.request.FILES)
    if not form.is_valid():
        return step.page("upload.html", step.kind.title, **{**step.context, "form": form})
    file = form.cleaned_data["file"]
    data = file.read()
    upload = upload_history.start(step.kind.key, file.name, data, actor=step.actor)
    upload_history.remove_expired()
    try:
        sheet = read_sheet(file.name, data)
    except ImportRefused as exc:
        upload_history.refused(upload, exc.errors)
        return step.page("upload.html", step.kind.title, **step.context, errors=exc.errors)
    spec = step.kind.spec
    saved = column_matching.saved_matching(spec)
    chosen = column_matching.propose(spec, sheet.headings, saved)
    orders = dict(saved.orders) if saved else {}
    signed = _sign(step.kind, {**vars(sheet), "upload": upload.pk})
    known = column_matching.recognised(spec, sheet.headings, saved)
    if known and not column_matching.problems(spec, sheet.headings, chosen):
        return _check(step, sheet, signed, upload.pk, chosen, orders, skipped=True)
    return _match_page(step, sheet, signed, chosen, orders)


def _match_page(step, sheet, signed, chosen, orders, **more):
    """The file's columns, each with its first values and the field it holds; the saved
    matching and its date orders are offered (D-210, D-229)."""
    spec = step.kind.spec
    columns = [
        {
            "index": index,
            "heading": heading or f"(column {index + 1}, no name)",
            "samples": [cells[index] for _, cells in sheet.rows[: column_matching.SAMPLES]],
            "chosen": chosen[index],
        }
        for index, heading in enumerate(sheet.headings)
    ]
    return step.page(
        "match.html",
        step.kind.title,
        **step.context,
        **more,
        sheet=signed,
        columns=columns,
        fields=spec.fields,
        needed=spec.needed,
        orders=orders,
        order_choices=ORDERS,
        notes=sheet.notes,
    )


def _posted_matching(step, sheet):
    post = step.request.POST
    fields = step.kind.spec.fields
    chosen = [post.get(f"column-{index}", "") for index in range(len(sheet.headings))]
    chosen = [c if c in fields else "" for c in chosen]
    orders = {
        name: post[f"order-{name}"]
        for name in step.kind.spec.dates
        if post.get(f"order-{name}") in ORDERS
    }
    return chosen, orders


def _sheet(step):
    """(Sheet, signed text, upload number) from the posted page, or None when it expired."""
    signed = step.request.POST.get("sheet", "")
    try:
        data = _unsign(step.kind, signed)
    except signing.BadSignature:
        return None
    number = data.pop("upload", None)
    return Sheet(**data), signed, number


def _matched(step):
    """The matching was sent: check it, ask about dates if needed, then the preview."""
    found = _sheet(step)
    if found is None:
        messages.error(step.request, "The file expired; upload it again.")
        return redirect(step.kind.url)
    sheet, signed, number = found
    chosen, orders = _posted_matching(step, sheet)
    if "rematch" in step.request.POST:
        return _match_page(step, sheet, signed, chosen, orders)  # the preview's choice
    spec = step.kind.spec
    if problems := column_matching.problems(spec, sheet.headings, chosen):
        return _match_page(step, sheet, signed, chosen, orders, errors=problems)
    return _check(step, sheet, signed, number, chosen, orders, skipped=False)


def _check(step, sheet, signed, number, chosen, orders, *, skipped, errors=()):
    """Apply the matching and check the file: the preview, its warnings — or its problems."""
    kind, spec = step.kind, step.kind.spec
    upload = upload_history.find(number)
    try:
        applied = column_matching.apply(spec, sheet, chosen, orders)
        if applied.question:
            return _match_page(step, sheet, signed, chosen, orders, question=applied.question)
        rows = Upload(sheet.name, applied.columns, applied.rows)
        result, warnings = data_import.check(kind.key, kind.run, rows, actor=step.actor)
    except ImportRefused as exc:
        upload_history.refused(upload, exc.errors)
        if skipped:
            return step.page("upload.html", kind.title, **step.context, errors=exc.errors)
        return _match_page(step, sheet, signed, chosen, orders, errors=exc.errors)
    upload_history.checked(upload, result, kind.will(result), warnings)
    matching = {"headings": sheet.headings, "matching": chosen, "orders": applied.orders}
    if step.previewed:
        step.previewed(rows)
    fields = spec.fields
    return step.page(
        "upload.html",
        kind.title,
        **step.context,
        **({"errors": list(errors)} if errors else {}),
        preview=result,
        will=kind.will(result),
        warnings=warnings,
        ignored=applied.ignored,
        absent=[c for c in kind.columns if c not in applied.columns],
        notes=sheet.notes,
        names=applied.names,
        used=[(sheet.headings[i], fields[c]) for i, c in enumerate(chosen) if c],
        orders={fields[name]: ORDERS[order] for name, order in applied.orders.items()},
        sheet=signed,
        chosen=chosen,
        chosen_orders=orders,
        payload=_sign(
            kind,
            {**vars(rows), "matching": matching, "upload": number, "warnings": warnings},
        ),
    )


def _confirm(step):
    kind, request = step.kind, step.request
    try:
        data = _unsign(kind, request.POST.get("payload", ""))
    except signing.BadSignature:
        messages.error(request, "The preview expired; upload the file again.")
        return redirect(kind.url)
    matching = data.pop("matching", None)
    upload = upload_history.find(data.pop("upload", None))
    warnings = data.pop("warnings", [])
    ticked = request.POST.get("checked") == "1"
    if warnings and not ticked and (found := _sheet(step)):  # the preview again, with the reason
        sheet, signed, number = found
        chosen, orders = _posted_matching(step, sheet)
        return _check(
            step, sheet, signed, number, chosen, orders, skipped=True,
            errors=[data_import.UNTICKED],
        )  # fmt: skip

    def then():  # remember the matching with the import, in the same step (D-210, D-229)
        if matching:
            column_matching.save(step.actor, kind.key, **matching)

    try:
        result = data_import.confirm(
            kind.key,
            kind.run,
            Upload(**data),
            actor=step.actor,
            then=then,
            warnings=warnings,
            ticked=ticked,
        )
    except ImportRefused as exc:  # something changed since the preview, or no tick
        upload_history.refused(upload, exc.errors)
        return step.page("upload.html", kind.title, **step.context, errors=exc.errors)
    upload_history.imported(upload, result, kind.done(result), ticked=ticked)
    messages.success(request, kind.done(result))
    return redirect("admin:data_uploads")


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
