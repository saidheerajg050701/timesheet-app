"""Read a file of real data, CSV or Excel, into rows (Change 16, D-203): the one reader every
import uses — teams, employees, projects and pay, in the Admin and from the command line.

Columns are found by their header names, in any order; capitals, spaces and hyphens don't
matter ("Employee Code" is employee_code). Columns an import doesn't know are left out — and
named in the preview, so a misspelled heading is seen. Lines keep the number they have in the
spreadsheet. What a value means is checked by each import's own service.
"""

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import PurePath

from apps.payroll.services.export import FORMULA_STARTS

MAX_BYTES = 1024 * 1024  # 1 MB (D-92)
MAX_UNPACKED = 50 * 1024 * 1024  # an Excel file is a zip: what it may unpack to
MAX_ROWS = 20_000
FIRST_DATA_LINE = 2  # line 1 is the header
LINE = "#line"  # each row's line number in the file
TRUE_VALUES = {"true", "yes", "y", "1"}
FALSE_VALUES = {"false", "no", "n", "0", ""}
EXCEL_ERRORS = ("#N/A", "#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!")


class ImportRefused(Exception):
    """Nothing was imported; `errors` lists every problem, with its line where it has one."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__(f"{len(self.errors)} error(s) in the file")


@dataclass
class Table:
    columns: list  # the known columns the file has, by their own names
    rows: list  # [{column: text, LINE: number}], blank lines left out
    ignored: list = field(default_factory=list)  # headings no import column has
    notes: list = field(default_factory=list)


def column_name(heading):
    """ "Employee Code" → "employee_code"."""
    return re.sub(r"[\s\-./]+", "_", str(heading or "").strip().lower()).strip("_")


def read_file(name, data, known):
    """The Table of an uploaded file. `known`: the columns this import understands. Raises
    ImportRefused when the file can't be read as a table at all."""
    lines, notes = _lines(name, data)
    return _table(lines, known, notes)


@dataclass
class Sheet:
    """Every column of a file, as it is, for matching its columns by hand (Change 18, D-210)."""

    name: str
    headings: list  # the first line, as written
    rows: list  # [[line number, [cell text, …]]], blank lines left out
    notes: list = field(default_factory=list)


def read_sheet(name, data):
    """The whole file, every column kept, for the column-matching step. Raises ImportRefused
    when it can't be read as a table, holds an Excel error, or is too large."""
    lines, notes = _lines(name, data)
    headings = [str(h).strip() for h in lines[0]] if lines else []
    if not any(headings):
        raise ImportRefused(["The first line must hold the column names."])
    if len(lines) - 1 > MAX_ROWS:
        raise ImportRefused([f"The file has more than {MAX_ROWS:,} lines. Split it."])
    rows, errors = [], []
    for number, cells in enumerate(lines[1:], start=FIRST_DATA_LINE):
        cells = [str(cell) for cell in cells]
        if not any(cell.strip() for cell in cells):
            continue
        if any(cell.strip() for cell in cells[len(headings) :]):
            errors.append(
                f"Line {number}: more values than columns. Put a value with a comma in quotes."
            )
        for heading, cell in zip(headings, cells, strict=False):
            if cell.strip() in EXCEL_ERRORS:
                errors.append(f"Line {number}: {heading} holds the Excel error {cell.strip()}.")
        rows.append([number, cells[: len(headings)] + [""] * (len(headings) - len(cells))])
    if errors:
        raise ImportRefused(errors)
    return Sheet(name, headings, rows, notes)


def _lines(name, data):
    """(lines, notes) of a CSV or .xlsx file; ImportRefused when it can't be read."""
    if len(data) > MAX_BYTES:
        raise ImportRefused(["The file is larger than 1 MB."])
    kind = PurePath(name or "").suffix.lower()
    if kind == ".xlsx" or data[:2] == b"PK":
        lines, notes = _excel_lines(data)
    elif kind == ".xls" or data[:4] == b"\xd0\xcf\x11\xe0":
        raise ImportRefused(
            ["An old or password-protected Excel file: save it as .xlsx without a password."]
        )
    else:
        try:
            lines, notes = _csv_lines(data.decode("utf-8-sig")), []
        except UnicodeDecodeError:
            raise ImportRefused(["Save the file as CSV UTF-8 and try again."]) from None
    return lines, notes


def read_csv(text, known):
    """The same for CSV text."""
    return _table(_csv_lines(text.removeprefix("﻿")), known, [])


def _csv_lines(text):
    header = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=header.count)  # Excel in some countries writes ";"
    return list(csv.reader(io.StringIO(text), delimiter=delimiter if header else ","))


def _excel_lines(data):
    """(lines, notes) of the first sheet, every cell as the text a CSV would hold."""
    from openpyxl import load_workbook  # only when needed: it is slow to import

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            if sum(part.file_size for part in packed.infolist()) > MAX_UNPACKED:
                raise ImportRefused(["The Excel file is too large when unpacked."])
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = book.worksheets[0]
        lines = [
            [_cell_text(value) for value in row]
            for row in sheet.iter_rows(values_only=True, max_row=MAX_ROWS + 2)
        ]
    except ImportRefused:
        raise
    except Exception:  # a broken or foreign file: openpyxl raises many kinds
        raise ImportRefused(["The Excel file can't be read. Save it as .xlsx again."]) from None
    others = [name for name in book.sheetnames if name != sheet.title]
    notes = [f'Only the first sheet, "{sheet.title}", is read.'] if others else []
    return lines, notes


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time() else value.isoformat(" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):  # 2.0 → "2", 37.5 → "37.5": never 1e+05
        return format(Decimal(repr(value)).normalize(), "f")
    return str(value)


def _table(lines, known, notes):
    headings = [str(h).strip() for h in lines[0]] if lines else []
    names = [column_name(h) for h in headings]
    if not any(names):
        raise ImportRefused(["The first line must hold the column names."])
    twice = sorted({n for n in names if n in known and names.count(n) > 1})
    if twice:
        raise ImportRefused([f"Column(s) found more than once: {', '.join(twice)}."])
    if len(lines) - 1 > MAX_ROWS:
        raise ImportRefused([f"The file has more than {MAX_ROWS:,} lines. Split it."])
    rows, errors = [], []
    for number, cells in enumerate(lines[1:], start=FIRST_DATA_LINE):
        if not any(str(cell).strip() for cell in cells):
            continue  # a blank line
        if any(str(cell).strip() for cell in cells[len(names) :]):
            errors.append(
                f"Line {number}: more values than columns. Put a value with a comma in quotes."
            )
        row = {name: cell for name, cell in zip(names, cells, strict=False) if name in known}
        for name, cell in row.items():
            if str(cell).strip() in EXCEL_ERRORS:
                errors.append(f"Line {number}: {name} holds the Excel error {str(cell).strip()}.")
        rows.append({**{name: "" for name in known if name in names}, **row, LINE: number})
    if errors:
        raise ImportRefused(errors)
    return Table(
        columns=[name for name in names if name in known],
        rows=rows,
        ignored=[h for h, name in zip(headings, names, strict=True) if h and name not in known],
        notes=notes,
    )


def missing_columns(required, columns):
    """["Missing column(s): …"] or []."""
    missing = [c for c in required if c not in columns]
    return [f"Missing column(s): {', '.join(missing)}"] if missing else []


class Cells:
    """One line's values, read by column; what is wrong goes to `errors` with the line."""

    def __init__(self, raw, index, errors):
        self.raw, self.errors = raw, errors
        self.line = raw.get(LINE, index + FIRST_DATA_LINE)

    def refuse(self, problem):
        self.errors.append(f"Line {self.line}: {problem}")

    def text(self, column):
        value = (self.raw.get(column) or "").strip()
        if value[:1] == "'" and value[1:2] in FORMULA_STARTS:  # a formula-safe export (D-92)
            value = value[1:]
        return value

    def required(self, column):
        value = self.text(column)
        if not value:
            self.refuse(f"{column} is required.")
        return value

    def flag(self, column, default=False):
        value = self.text(column).lower()
        if value in TRUE_VALUES:
            return True
        if value not in FALSE_VALUES:
            self.refuse(f"{column} must be true or false, not {self.text(column)!r}.")
        return default if value == "" else False

    def date(self, column):
        value = self.text(column)
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            self.refuse(f"{column} must be a date like 2024-01-31, not {value!r}.")
            return None

    def limit(self, column, value, model, model_field):
        """A value longer than its column is a line error here: PostgreSQL would refuse it when
        saving (D-188)."""
        longest = model._meta.get_field(model_field).max_length
        if len(value) > longest:
            self.refuse(f"{column} is longer than {longest} characters.")
