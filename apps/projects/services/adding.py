"""What adding a missing project and adding a missing task from a week grid share (Change 20,
D-218; Change 21, D-224): the optional daily limit, the similar names offered before adding, the
name and description checks, and the grid it was added from. The rules of each kind are in
added_projects.py and added_tasks.py.
"""

import re
from datetime import datetime, time, timedelta
from difflib import SequenceMatcher

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.directory.models import Employee
from apps.projects.models import DESCRIPTION_LENGTH
from apps.projects.services.codes import normalize
from apps.timesheets.services.calendar import company_tz

SIMILAR_SHOWN = 5
SIMILAR_SPELLING = 0.8  # difflib ratio from which two names are "nearly the same"
WHERE = {  # the week grid it was added from (audit and email only)
    "own": "own week",
    "edit": "Edit directly",
    "approval": "Approvals edit",
}


def where_label(where):
    return WHERE.get(where, WHERE["own"])


# --- the limit ---------------------------------------------------------------------------


def day_bounds(now):
    """Today, in the company's time zone, as [start, end)."""
    day = timezone.localtime(now, company_tz()).date()
    start = datetime.combine(day, time.min, tzinfo=company_tz())
    return start, start + timedelta(days=1)


def added_today(model, employee, now):
    """How many projects or tasks (`model`) `employee` added on today's date in the company's
    time zone."""
    start, end = day_bounds(now)
    return model.objects.filter(added_by=employee, added_at__gte=start, added_at__lt=end).count()


def limit_problem(model, employee, now, limit, noun):
    """Why `employee` can't add another `noun` today, or "" (no limit when 0 or empty)."""
    if limit and added_today(model, employee, now) >= limit:
        many = noun if limit == 1 else f"{noun}s"
        return (
            f"You have added {limit} {many} today, the most allowed per day. Pick a {noun} "
            "from the list, or ask HR to add it."
        )
    return ""


def lock_adder(employee):
    """First in the transaction that adds: one person's adds are counted one at a time."""
    Employee.objects.select_for_update(no_key=True).filter(pk=employee.pk).first()


# --- similar names -------------------------------------------------------------------------


def _words(text):
    return re.findall(r"\w+", (text or "").casefold())


def _alike(typed, name):
    """Same words in any order, one name inside the other, or nearly the same spelling."""
    a, b = " ".join(typed), " ".join(name)
    if not a or not b:
        return 0.0
    if a == b or sorted(typed) == sorted(name):
        return 1.0
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 0.9
    ratio = SequenceMatcher(None, a, b).ratio()
    return ratio if ratio >= SIMILAR_SPELLING else 0.0


def similar(items, name, order):
    """The `items` whose name is like `name`, most alike first, then by `order(item)`; at most
    SIMILAR_SHOWN (plain Python: a few hundred names at most; no database extras, D-188)."""
    typed = _words(name)
    found = [(-score, item) for item in items if (score := _alike(typed, _words(item.name)))]
    found.sort(key=lambda pair: (pair[0], order(pair[1])))
    return [item for _, item in found[:SIMILAR_SHOWN]]


# --- what is typed -------------------------------------------------------------------------


def clean(kind, code, name, description, *, name_length):
    """(code or None, name, description) as they will be saved — the code normalized and
    format-checked by `kind` (codes.PROJECTS or codes.TASKS), spaces tidied; ValidationError
    listing every problem otherwise."""
    problems = []
    code = normalize(code)
    if code and (problem := kind.format_problem(code)):
        problems.append(problem)
    name = " ".join((name or "").split())
    if not name:
        problems.append(f"Type the {kind.noun}'s name.")
    elif len(name) > name_length:
        problems.append(f"The name is too long: at most {name_length} characters.")
    description = (description or "").strip()
    if len(description) > DESCRIPTION_LENGTH:
        problems.append(f"The description is too long: at most {DESCRIPTION_LENGTH} characters.")
    if problems:
        raise ValidationError(problems)
    return code or None, name, description
