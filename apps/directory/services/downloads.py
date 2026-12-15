"""Admin → Data uploads → Download current data (Change 22, D-231): one Excel file per kind, in
exactly the columns its upload reads, so HR can change it and upload it back. Uploaded again
unchanged, it changes nothing.

Only the layout is here: what each file holds is that import's own current_rows(). Dates are real
date cells, amounts and hours are numbers, true/false are words, everything else is text (so an
ID like 0042 keeps its zeros), formula-safe (D-92: the reader removes the guard again). Who may
download is permissions.can_import, the same as who may upload; a pay download also needs pay
access and is recorded in Pay views by the view (D-202). Every download is audited.
"""

import io
from datetime import date
from decimal import Decimal

from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.payroll.services.export import safe_cell

DATE_FORMAT = "yyyy-mm-dd"


def _cell(cell, value):
    if isinstance(value, bool):
        cell.value, cell.number_format = "true" if value else "false", "@"
    elif isinstance(value, date):
        cell.value, cell.number_format = value, DATE_FORMAT
    elif isinstance(value, (Decimal, int, float)):
        cell.value = value
    else:
        cell.value, cell.number_format = safe_cell("" if value is None else str(value)), "@"


def workbook(columns, rows, sheet_name):
    """The bytes of an .xlsx file: a heading line with the columns, then the rows."""
    from openpyxl import Workbook  # only when needed: it is slow to import

    book = Workbook()
    sheet = book.active
    sheet.title = sheet_name[:31]
    sheet.append(list(columns))
    for row in rows:
        sheet.append([None] * len(columns))
        for index, column in enumerate(columns, start=1):
            _cell(sheet.cell(row=sheet.max_row, column=index), row.get(column))
    for index, column in enumerate(columns, start=1):
        sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = max(
            12, len(column) + 4
        )
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def current_data(kind, actor):
    """(file name, bytes) of a kind's current data; audited."""
    rows = kind.rows()
    data = workbook(kind.columns, rows, kind.key)
    record(
        AuditLog.Action.EXPORT,
        "DataDownload",
        kind.key,
        actor=actor,
        after={"rows": len(rows), "format": "xlsx"},
    )
    return f"{kind.key}-{timezone.localdate().isoformat()}.xlsx", data
