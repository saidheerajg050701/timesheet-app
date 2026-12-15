"""The upload history of Admin → Data uploads (Change 22, D-232): the one place for it.

Every uploaded file gets a row as soon as it arrives — refused, checked but not imported, or
imported — with who, when, the file name, the kind and what it did: rows added, updated,
unchanged, ended (employment ended; projects or tasks closed) and refused (lines with a problem),
the result in words (never an amount), the warnings shown and whether "I have checked this" was
ticked (D-233). The file itself is kept for UPLOAD_FILES_KEEP_DAYS days, then removed: a pay file
in the payroll database (compensation.PayUploadFile, D-207), every other in the row itself.
Removal needs no scheduler: it runs whenever Data uploads or the history opens and after every
upload (remove_expired), and the command remove_old_upload_files does the same. HR admins only.
"""

import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.compensation.models import PayUploadFile
from apps.directory.models import DataUpload
from apps.payroll.services.locks import both_databases

PAY = "pay"  # the kind whose file lives in the payroll database
SYSTEM = "upload-retention"
LINE = re.compile(r"Line (\d+):")


def start(kind, name, data, *, actor, now=None):
    """A row for a file that just arrived, with the file kept."""
    now = now or timezone.now()
    with both_databases():
        upload = DataUpload.objects.create(
            kind=kind,
            file_name=(name or "file")[:200],
            uploaded_by=actor,
            uploaded_at=now,
            file=None if kind == PAY else data,
            file_size=len(data),
        )
        if kind == PAY:
            PayUploadFile.objects.create(upload_number=upload.pk, data=data, created_at=now)
    return upload


def find(number):
    """The upload a signed page names, or None (e.g. a page from before Change 22)."""
    return DataUpload.objects.filter(pk=number).first() if number else None


def counts(result):
    """{added, updated, unchanged, ended} of an import's result (the people, teams, projects,
    tasks or pay result)."""
    changes = getattr(result, "changes", [])
    closed = sum(
        1
        for change in changes
        if len(change) == 3
        and isinstance(change[2], dict)
        and change[2].get("active", (None, None))[1] is False
    )
    return {
        "added": getattr(result, "created", 0) or getattr(result, "added", 0),
        "updated": getattr(result, "updated", 0),
        "unchanged": getattr(result, "unchanged", 0),
        "ended": len(getattr(result, "ending", [])) + closed,
    }


def _save(upload, **values):
    for name, value in values.items():
        setattr(upload, name, value)
    upload.save(update_fields=list(values))


def refused(upload, errors):
    """The check found problems: nothing was imported."""
    if upload is None:
        return
    lines = {int(found[1]) for error in errors if (found := LINE.match(error))}
    first = errors[0] if errors else ""
    summary = f"{len(errors)} problem{'s' if len(errors) != 1 else ''}. {first}"
    _save(
        upload,
        status=DataUpload.Status.REFUSED,
        refused=len(lines),
        summary=summary[:300],
        warnings=[],
    )


def checked(upload, result, will, warnings):
    """The check passed: what the file would do, and its warnings (D-233)."""
    if upload is None:
        return
    _save(
        upload,
        status=DataUpload.Status.CHECKED,
        refused=0,
        summary=f"It would {will}."[:300],
        warnings=list(warnings),
        **counts(result),
    )


def imported(upload, result, done, *, ticked):
    """It was imported."""
    if upload is None:
        return
    _save(
        upload,
        status=DataUpload.Status.IMPORTED,
        refused=0,
        summary=done[:300],
        checked=ticked,
        **counts(result),
    )


def kept_file(upload):
    """The file's bytes while it is kept, else None. A pay file comes from the payroll database:
    the caller has checked pay access and recorded the view (D-202)."""
    if upload.file_removed_at is not None:
        return None
    if upload.kind == PAY:
        kept = PayUploadFile.objects.filter(upload_number=upload.pk).first()
        return bytes(kept.data) if kept else None
    return bytes(upload.file) if upload.file is not None else None


def opened(actor, upload):
    """A kept file was downloaded: audited, never its content."""
    record(
        AuditLog.Action.EXPORT,
        "UploadFile",
        str(upload.pk),
        actor=actor,
        after={"kind": upload.kind, "file": upload.file_name},
    )


def remove_expired(now=None):
    """Remove the files kept longer than UPLOAD_FILES_KEEP_DAYS days; audited once per run.
    Returns how many were removed."""
    now = now or timezone.now()
    limit = now - timedelta(days=settings.UPLOAD_FILES_KEEP_DAYS)
    with both_databases():
        old = list(
            DataUpload.objects.select_for_update()
            .filter(uploaded_at__lt=limit, file_removed_at__isnull=True)
            .order_by("pk")
        )
        if not old:
            return 0
        numbers = [upload.pk for upload in old]
        PayUploadFile.objects.filter(upload_number__in=numbers).delete()
        DataUpload.objects.filter(pk__in=numbers).update(file=None, file_removed_at=now)
        record(
            AuditLog.Action.DELETE,
            "UploadFile",
            "expired",
            system_actor=SYSTEM,
            after={"uploads": numbers, "kept_days": settings.UPLOAD_FILES_KEEP_DAYS},
        )
    return len(old)


def latest(kind):
    return DataUpload.objects.filter(kind=kind).select_related("uploaded_by").first()
