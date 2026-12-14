"""Values as a company's own files write them (Change 18, D-210): full names and dates.

Pure functions, used by column_matching before the employee import's own checks run.
"""

import re
from datetime import date, timedelta

DAY_FIRST, MONTH_FIRST = "DMY", "MDY"
ORDERS = {DAY_FIRST: "day first (31/12/2026)", MONTH_FIRST: "month first (12/31/2026)"}

# Words that belong to the last name when they come before it: "Ludwig van Beethoven".
PARTICLES = {
    "van", "von", "de", "der", "den", "del", "della", "di", "da", "das", "dos", "du", "la", "le",
    "bin", "binti", "al", "el", "ter", "ten", "st", "st.",
}  # fmt: skip
SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"}

MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
            ("dec", "december"),
        ),
        start=1,
    )
    for name in names
}  # fmt: skip
EXCEL_DAY_ONE = date(1899, 12, 30)  # an Excel day number counts from here

_ISO = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T].*)?")
_NUMERIC = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})")
_DAY_MONTH = re.compile(r"(\d{1,2})[\s\-]+([a-z]+)\.?,?[\s\-]+(\d{4})")
_MONTH_DAY = re.compile(r"([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})")
_EXCEL_NUMBER = re.compile(r"(\d{5})(?:\.0+)?")


class NotADate(ValueError):
    pass


def split_name(full):
    """(first, last) of a full name. "Last, First" goes by the comma; otherwise the last word is
    the last name, with the particles before it (van, de …) and a suffix after it (Jr., III).
    Raises ValueError when there is no first and last name."""
    text = " ".join(str(full).split())
    if "," in text:
        last, first = (part.strip() for part in text.split(",", 1))
        if not first or not last:
            raise ValueError("needs a first and a last name")
        return first, last
    words = text.split(" ") if text else []
    suffix = []
    if len(words) > 2 and words[-1].lower() in SUFFIXES:
        suffix = [words.pop()]
    if len(words) < 2:
        raise ValueError("needs a first and a last name")
    start = len(words) - 1
    while start > 1 and words[start - 1].lower() in PARTICLES:
        start -= 1
    return " ".join(words[:start]), " ".join(words[start:] + suffix)


def _real_date(year, month, day):
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _year(text):
    year = int(text)
    return 2000 + year if len(text) == 2 else year


def _month(word):
    return MONTHS.get(word.lower().rstrip("."))


def readings(text):
    """Every date `text` could mean: {order or "": date}. "" for a value whose meaning doesn't
    depend on the order (2026-04-03, 3 Apr 2026, an Excel day number)."""
    value = str(text).strip().lower()
    if match := _ISO.fullmatch(value):
        found = _real_date(*(int(part) for part in match.groups()))
        return {"": found} if found else {}
    if match := _EXCEL_NUMBER.fullmatch(value):
        return {"": EXCEL_DAY_ONE + timedelta(days=int(match[1]))}
    if match := _DAY_MONTH.fullmatch(value):
        month = _month(match[2])
        found = month and _real_date(int(match[3]), month, int(match[1]))
        return {"": found} if found else {}
    if match := _MONTH_DAY.fullmatch(value):
        month = _month(match[1])
        found = month and _real_date(int(match[3]), month, int(match[2]))
        return {"": found} if found else {}
    if match := _NUMERIC.fullmatch(value):
        first, second, year = int(match[1]), int(match[2]), _year(match[3])
        options = {
            DAY_FIRST: _real_date(year, second, first),
            MONTH_FIRST: _real_date(year, first, second),
        }
        options = {order: found for order, found in options.items() if found}
        if len(options) == 2 and options[DAY_FIRST] == options[MONTH_FIRST]:
            return {"": options[DAY_FIRST]}  # 05/05/2026: the same either way
        return options
    return {}


def column_order(values):
    """How a column writes its dates: (order, conflict). `order` is DAY_FIRST or MONTH_FIRST when
    a value shows it (13/04/2026 can only be day first), None when no value decides. `conflict`
    is True when values show both orders."""
    seen = set()
    for value in values:
        options = readings(value)
        if "" not in options and len(options) == 1:
            seen.update(options)
    if len(seen) == 2:
        return None, True
    return (seen.pop() if seen else None), False


def needs_order(values):
    """A value of the column that means two different days, or None."""
    for value in values:
        if len(readings(value)) == 2:
            return str(value).strip()
    return None


def to_date(text, order):
    """The date `text` means, reading day/month numbers in `order`. Raises NotADate."""
    options = readings(text)
    found = options.get("") or options.get(order)
    if found is None:
        raise NotADate(text)
    return found
