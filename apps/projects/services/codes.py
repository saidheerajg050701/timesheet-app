"""The company's project codes (Change 20, D-217): the one place that reads a typed code.

A code is given by the company (e.g. I-4711) and typed by HR (Admin, a file) or by the employee
who adds a project (D-218). It is stored the way normalize() writes it — capitals, no spaces —
so " i-4711 " and "I-4711" are the same code, and the database refuses a second one. A code
typed from now on must match PROJECT_CODE_PATTERN (settings; the same rule in words is
PROJECT_CODE_FORMAT); codes saved before keep working whatever the format. No code yet:
"Code pending" (D-220), never a made-up one.
"""

import re

from django.conf import settings
from django.core.exceptions import ValidationError

from apps.projects.models import CODE_PENDING, Project

MAX_LENGTH = Project._meta.get_field("code").max_length  # 20


def normalize(text):
    """ " i-4711 " → "I-4711"; "i 47 11" → "I4711"; nothing typed → "" (Code pending)."""
    return "".join((text or "").split()).upper()


def format_problem(code):
    """Why the normalized `code` can't be a project code, or ""."""
    if len(code) > MAX_LENGTH:
        return f'"{code}" is too long: a project code has at most {MAX_LENGTH} characters.'
    if not re.fullmatch(settings.PROJECT_CODE_PATTERN, code):
        return f'"{code}" is not a project code. A code {settings.PROJECT_CODE_FORMAT}.'
    return ""


def owner(code, *, besides=None):
    """The project that has `code` (compared without case and spaces), other than `besides`."""
    code = normalize(code)
    if not code:
        return None
    found = Project.objects.filter(code=code)
    if besides is not None and besides.pk:
        found = found.exclude(pk=besides.pk)
    return found.first()


def saved_code(project):
    """The code `project` has in the database (None for a new or Code pending project)."""
    if project is None or project.pk is None:
        return None
    return Project.objects.filter(pk=project.pk).values_list("code", flat=True).first()


def code_problem(code, *, project=None):
    """Why `code` can't be given to `project` (None: a new one), or "". Empty = Code pending.
    A project may keep the code it has, even one that doesn't fit today's format."""
    code = normalize(code)
    if not code or code == saved_code(project):
        return ""
    if problem := format_problem(code):
        return problem
    if taken := owner(code, besides=project):
        return f'{code} is already the code of "{taken.name}".'
    return ""


def clean_code(code, *, project=None):
    """The code to store (None for Code pending); ValidationError with the reason otherwise."""
    if problem := code_problem(code, project=project):
        raise ValidationError(problem)
    return normalize(code) or None


def looks_like_a_code(text):
    """Typed search text that could be a new project's code: fits the format, nobody has it."""
    code = normalize(text)
    return bool(code) and not format_problem(code) and owner(code) is None


def audit_id(project):
    """How audit rows name a project: its code, or "pending #<id>" while it has none."""
    return project.code or f"pending #{project.pk}"


def pattern_problem(pattern):
    """Why PROJECT_CODE_PATTERN can't be used (the start-up check), or ""."""
    try:
        re.compile(pattern)
    except re.error as error:
        return f"PROJECT_CODE_PATTERN is not a valid pattern: {error}."
    return ""


def label(project):
    """The code, or "Code pending" (D-220); the model's code_label, for services."""
    return project.code or CODE_PENDING
