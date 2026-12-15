"""Admin → Data uploads (Change 22, D-228): the page with a card per kind, each kind's upload
page, Download current data, the upload history with its kept files, and the guide for HR.

Thin: the flow is import_pages.import_page, the rules are the services (upload_history,
downloads, guide and each kind's import). The Admin's door lets only HR admins in
(admin_site.has_permission); who may upload or download a kind is permissions.can_import.
"""

import re

from django.conf import settings
from django.contrib import admin
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse

from apps.audit.services.pay_views import EVERYONE, What, record_view
from apps.directory.import_pages import EXAMPLE, KINDS, XLSX, import_page, kind_of, template_file
from apps.directory.models import DataUpload, ImportMatching
from apps.directory.services import data_import, downloads, guide, upload_history
from apps.directory.services.permissions import can_import, ensure

HISTORY_PAGE = 100
SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


def page(request, template, title, **context):
    """A page inside the Admin, under Home › Data uploads."""
    return TemplateResponse(
        request,
        f"admin/data_uploads/{template}",
        {**admin.site.each_context(request), "title": title, **context},
    )


def _mine(actor):
    return [kind for kind in KINDS.values() if can_import(actor, kind.key)]


def index(request):
    """A card per kind the person may upload: the last upload, the saved matching, Upload,
    Download current data, the template; the latest uploads below; the guide."""
    actor = request.user.employee
    upload_history.remove_expired()
    kinds = _mine(actor)
    matchings = {m.kind: m for m in ImportMatching.objects.select_related("saved_by")}
    cards = [
        {"kind": kind, "last": upload_history.latest(kind.key), "matching": matchings.get(kind.key)}
        for kind in kinds
    ]
    recent = DataUpload.objects.filter(kind__in=[k.key for k in kinds]).select_related(
        "uploaded_by"
    )[:10]
    return page(
        request,
        "index.html",
        "Data uploads",
        cards=cards,
        recent=recent,
        demo=data_import.holds_demo_company(),
        keep_days=settings.UPLOAD_FILES_KEEP_DAYS,
    )


def upload(request, key):
    """One kind's upload page: the whole flow (import_pages.import_page)."""

    def draw(template, title, **context):
        return page(request, template, title, **context)

    previewed = None
    if key == "pay":

        def previewed(rows):  # the file's amounts are on the uploader's screen (D-202)
            people = f"{len(rows.rows)} row(s) of an uploaded file"
            record_view(request.user.employee, What.PAY_IMPORT, people=people)

    return import_page(request, key, draw, previewed=previewed)


def download(request, key):
    """Download current data: an Excel file in exactly the upload's columns (D-231)."""
    kind, actor = kind_of(key), request.user.employee
    ensure(can_import(actor, kind.key))
    if kind.key == "pay":
        record_view(actor, What.PAY_XLSX, people=EVERYONE)  # before anything is sent (D-202)
    name, data = downloads.current_data(kind, actor)
    return _attachment(data, name, XLSX)


def template(request, key, extension):
    ensure(key == EXAMPLE or can_import(request.user.employee, key))
    return template_file(key, extension)


def history(request):
    """Every upload, newest first; a kept file can be downloaded (D-232)."""
    actor = request.user.employee
    upload_history.remove_expired()
    uploads = DataUpload.objects.select_related("uploaded_by")
    pages = Paginator(uploads, HISTORY_PAGE)
    shown = pages.get_page(request.GET.get("page"))
    rows = [
        {"upload": item, "kind": KINDS.get(item.kind), "may_open": can_import(actor, item.kind)}
        for item in shown
    ]
    return page(
        request,
        "history.html",
        "Upload history",
        rows=rows,
        shown=shown,
        keep_days=settings.UPLOAD_FILES_KEEP_DAYS,
    )


def history_file(request, pk):
    """A kept file, while it is kept; audited. A pay file: pay access and Pay views (D-202)."""
    actor = request.user.employee
    item = get_object_or_404(DataUpload, pk=pk)
    ensure(can_import(actor, item.kind))
    upload_history.remove_expired()
    item.refresh_from_db()
    if item.kind == upload_history.PAY:
        record_view(actor, What.PAY_UPLOAD_FILE, people=f"the pay file of upload {item.pk}")
    data = upload_history.kept_file(item)
    if data is None:
        raise Http404("This file is no longer kept.")
    upload_history.opened(actor, item)
    name = SAFE_NAME.sub("_", item.file_name) or "upload"
    return _attachment(data, name, "application/octet-stream")


def guide_page(request):
    """How to keep the data up to date: docs/runbooks/maintaining-data.md as a page (D-234)."""
    return page(request, "guide.html", guide.TITLE, guide=guide.render())


def _attachment(data, name, content_type):
    response = HttpResponse(data, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response
