"""Change or delete a whole row of the weekly grid (Change 7, D-129, D-130); add last week's
rows to an empty week and copy one day's time to the other weekdays (Change 15, D-183, D-184).

These work on the week as typed (the posted EntryRow slots and grid-row keys) and return it
changed. Nothing is saved here: Save draft / Submit (save_week) and Edit directly
(edit_directly) still check every entry rule and write the audit row when the week is saved.
"""

from dataclasses import dataclass, field, replace
from datetime import timedelta

from django.core.exceptions import ValidationError

from apps.projects.models import Project
from apps.projects.services.tasks import task_problem, task_reader
from apps.timesheets.forms import CATEGORY_GROUPS, read_row_key
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services.calendar import after_last_day, week_days, working_days
from apps.timesheets.services.validation import CATEGORY_LABELS, validate_entries


@dataclass
class RowResult:
    rows: list  # EntryRow, every posted slot after the change
    keys: list  # (category, project, task) rows to show even without slots
    slots: int  # filled slots moved or removed
    merged: bool = False  # the target row was already in the grid
    target: tuple = ()  # the row the slots moved to
    filled: list = field(default_factory=list)  # fill across: the days that got the time
    skipped: list = field(default_factory=list)  # fill across: (day, why); copy: rows left out


def split_key(text, read=None):
    """ "PROJECT:3:12" → ("PROJECT", "3", "12"); "MEETING:" → ("MEETING", "", ""). The task is
    its id; a code from a page drawn before Change 21 is read as its id (D-226)."""
    return read_row_key(text, read or task_reader())


def normalized(category, project, task):
    """Only project work has a project and a task."""
    if category == TimeEntry.Category.PROJECT:
        return category, project, task
    return category, "", ""


def target_problem(category, project, task=""):
    """Why (category, project, task) can't be a new grid row, or "": the "+ Add row" rule too
    (D-18, D-151) — an active project and one of its allowed, active tasks."""
    if category not in CATEGORY_LABELS:
        return "Choose a category."
    if category != TimeEntry.Category.PROJECT:
        return ""
    found = Project.objects.filter(pk=project, active=True).first() if project.isdigit() else None
    if found is None:
        return "Choose an active project."
    problem = task_problem(found, task_reader()(task) if task else None)
    return problem[:1].upper() + problem[1:] if problem else ""


def same_kind(source, target):
    """Rows with times (work, Break) change among themselves, leave rows among leave (D-130)."""
    return (source in TimeEntry.TIMED) == (target in TimeEntry.TIMED)


def target_groups(category):
    """The "Change project, task or category" choices for a row of `category`, grouped as in
    "+ Add row": work and Break rows get Work and Break, leave rows get Leave."""
    return [
        (group, options) for group, options in CATEGORY_GROUPS if same_kind(category, options[0][0])
    ]


def _slots(rows, key):
    return [r for r in rows if not r.is_blank and (r.category, r.project, r.task) == key]


def change_row(rows, keys, source, target):
    """Move every slot of row `source` to `target`; dates, times, hours and reasons stay.

    A target that already has a row merges into it (D-130); the save checks overlaps as always.
    """
    target = normalized(*read_row_key(":".join(target), task_reader()))
    category, project, task = target
    problem = target_problem(category, project, task)
    if problem:
        raise ValidationError(problem)
    if source[0] not in CATEGORY_LABELS:
        raise ValidationError("Choose a row of this week.")
    if not same_kind(source[0], category):
        raise ValidationError(
            "Leave is entered in hours, without start and end times: a leave row can only "
            "change to another kind of leave, and a work or Break row only to work or Break."
        )
    moving = _slots(rows, source)
    merged = target != source and (bool(_slots(rows, target)) or target in keys)
    for row in moving:
        row.category, row.project, row.task = category, project, task
    keys = [k for k in keys if k != source]
    if target not in keys:
        keys.append(target)
    return RowResult(rows, keys, len(moving), merged, target)


def delete_row(rows, keys, source):
    """Remove row `source` and all its slots from this week as typed."""
    removed = {r.index for r in _slots(rows, source)}
    kept = [r for r in rows if r.index not in removed]
    return RowResult(kept, [k for k in keys if k != source], len(removed))


# --- copy last week's rows (Change 15, D-183) -------------------------------------------


def rows_from_week(employee, week_start):
    """(rows, left out): the grid rows of the week before `week_start` that can be rows again
    — an active project with one of its allowed, active tasks, or a category (target_problem,
    the "+ Add row" rule) — and the ones that can't. Rows only: never hours."""
    sheet = Timesheet.objects.filter(
        employee=employee, week_start=week_start - timedelta(weeks=1)
    ).first()
    if sheet is None:
        return [], []
    found = []
    for entry in sheet.entries.select_related("task").order_by(
        "work_date", TimeEntry.BY_START_TIME, "pk"
    ):
        task = str(entry.task_id or "")
        key = normalized(entry.category, str(entry.project_id or ""), task)
        if key not in found:
            found.append(key)
    rows = [key for key in found if not target_problem(*key)]
    return rows, [key for key in found if key not in rows]


def copy_last_week(rows, keys, employee, week_start):
    """Last week's rows as empty rows of this week as typed. Only for a week with no rows yet,
    so nothing typed is ever replaced."""
    if keys or any(not row.is_blank for row in rows):
        raise ValidationError("Copy last week's rows is for a week that has no rows yet.")
    copied, left_out = rows_from_week(employee, week_start)
    if not copied and not left_out:
        raise ValidationError("Last week has no rows to copy.")
    return RowResult(rows, copied, 0, skipped=left_out)


# --- fill across: one day's time to the other weekdays (Change 15, D-184) ----------------

CLASHES = (
    ("overlap", "it would overlap other time that day"),
    ("more than 24 hours", "the day would have more than 24 hours"),
    ("not employed", "not employed that day"),
)


def _why_not(messages):
    """A short reason from validate_entries' messages about one day."""
    for needle, reason in CLASHES:
        if any(needle in message for message in messages):
            return reason
    return "it would break a rule that day"


def fill_across(rows, entries, keys, source, day, employee, week_start):
    """Copy the slots of row `source` on `day` (ISO date) to the week's other weekdays,
    Monday–Friday, as typed. A day is skipped when the row already has time there, or when
    the copy would break an entry rule on that day — checked with validate_entries, the
    rule used when saving, on that day's entries with and without the copy.

    `entries` are the EntryData parse_entries read from `rows`. Nothing is saved here.
    """
    if day not in {d.isoformat() for d in week_days(week_start)}:
        raise ValidationError("Choose a day of this week.")
    mine = _slots(rows, source)
    slots = [row for row in mine if row.work_date == day]
    if not slots:
        raise ValidationError("Enter this day's time first, then copy it to the other weekdays.")

    def in_row(entry):
        project = str(entry.project.pk) if entry.project else ""
        task = str(entry.task.pk) if entry.task else ""
        return normalized(entry.category, project, task) == source

    typed = [e for e in entries if in_row(e) and e.work_date.isoformat() == day]
    if len(typed) != len(slots):  # a slot of this day couldn't be read (a bad time, …)
        raise ValidationError("Fix this day's time first: it has a problem.")
    index = max((row.index for row in rows), default=-1) + 1
    result = RowResult(rows, keys, 0, target=source)
    for other in working_days(week_start):
        iso = other.isoformat()
        if iso == day:
            continue
        if any(row.work_date == iso for row in mine):
            result.skipped.append((other, "this row already has time"))
            continue
        if after_last_day(employee, other):
            result.skipped.append((other, "after the last working day"))  # D-213
            continue
        there = [e for e in entries if e.work_date == other]
        before = validate_entries(employee, week_start, there)
        copies = [replace(entry, work_date=other) for entry in typed]
        new = [m for m in validate_entries(employee, week_start, there + copies) if m not in before]
        if new:
            result.skipped.append((other, _why_not(new)))
            continue
        for slot in slots:
            rows.append(replace(slot, index=index, work_date=iso))
            index += 1
        result.filled.append(other)
        result.slots += len(slots)
    return result
