"""The company's project and task codes (Change 20, D-217; Change 21, D-223): the one place
that reads a typed code.

A code is given by the company (e.g. I-4711 for a project, DEV for a task) and typed by HR (Admin,
a file) or by the employee who adds a project or a task (D-218, D-224). It is stored the way
normalize() writes it — capitals, no spaces — so " i-4711 " and "I-4711" are the same code, and
the database refuses a second one. A code typed from now on must match the kind's pattern
(PROJECT_CODE_PATTERN / TASK_CODE_PATTERN in settings; the same rule in words is
PROJECT_CODE_FORMAT / TASK_CODE_FORMAT); codes saved before keep working whatever the format. No
code yet: "Code pending" (D-220, D-226), never a made-up one.

The two kinds share every rule (Codes); the project functions keep their Change 20 names.
"""

import re

from django.conf import settings
from django.core.exceptions import ValidationError

from apps.projects.models import CODE_PENDING, Project, Task


def normalize(text):
    """ " i-4711 " → "I-4711"; "i 47 11" → "I4711"; nothing typed → "" (Code pending)."""
    return "".join((text or "").split()).upper()


class Codes:
    """The code rules of one kind: projects or tasks."""

    def __init__(self, model, noun, pattern_setting, format_setting):
        self.model, self.noun = model, noun
        self.pattern_setting, self.format_setting = pattern_setting, format_setting
        self.max_length = model._meta.get_field("code").max_length  # projects 20, tasks 10

    @property
    def pattern(self):
        return getattr(settings, self.pattern_setting)

    @property
    def format(self):
        return getattr(settings, self.format_setting)

    def format_problem(self, code):
        """Why the normalized `code` can't be a code of this kind, or ""."""
        if len(code) > self.max_length:
            return (
                f'"{code}" is too long: a {self.noun} code has at most {self.max_length} '
                "characters."
            )
        if not re.fullmatch(self.pattern, code):
            return f'"{code}" is not a {self.noun} code. A code {self.format}.'
        return ""

    def owner(self, code, *, besides=None):
        """What has `code` (compared without case and spaces), other than `besides`."""
        code = normalize(code)
        if not code:
            return None
        found = self.model.objects.filter(code=code)
        if besides is not None and besides.pk:
            found = found.exclude(pk=besides.pk)
        return found.first()

    def saved_code(self, item):
        """The code `item` has in the database (None for a new or Code pending one)."""
        if item is None or item.pk is None:
            return None
        return self.model.objects.filter(pk=item.pk).values_list("code", flat=True).first()

    def code_problem(self, code, *, item=None):
        """Why `code` can't be given to `item` (None: a new one), or "". Empty = Code pending.
        An item may keep the code it has, even one that doesn't fit today's format."""
        code = normalize(code)
        if not code or code == self.saved_code(item):
            return ""
        if problem := self.format_problem(code):
            return problem
        if taken := self.owner(code, besides=item):
            return f'{code} is already the code of "{taken.name}".'
        return ""

    def clean_code(self, code, *, item=None):
        """The code to store (None for Code pending); ValidationError with the reason
        otherwise."""
        if problem := self.code_problem(code, item=item):
            raise ValidationError(problem)
        return normalize(code) or None

    def looks_like_a_code(self, text):
        """Typed search text that could be a new code: fits the format, nobody has it."""
        code = normalize(text)
        return bool(code) and not self.format_problem(code) and self.owner(code) is None

    def pattern_problem(self):
        """Why the pattern setting can't be used (the start-up check), or ""."""
        try:
            re.compile(self.pattern)
        except re.error as error:
            return f"{self.pattern_setting} is not a valid pattern: {error}."
        return ""


PROJECTS = Codes(Project, "project", "PROJECT_CODE_PATTERN", "PROJECT_CODE_FORMAT")
TASKS = Codes(Task, "task", "TASK_CODE_PATTERN", "TASK_CODE_FORMAT")
MAX_LENGTH = PROJECTS.max_length  # 20


# --- both kinds ----------------------------------------------------------------------------


def audit_id(item):
    """How audit rows name a project or task: its code, or "pending #<id>" while it has none."""
    return item.code or f"pending #{item.pk}"


def label(item):
    """The code, or "Code pending" (D-220, D-226); the models' code_label, for services."""
    return item.code or CODE_PENDING


# --- projects (Change 20's names) ----------------------------------------------------------


def format_problem(code):
    return PROJECTS.format_problem(code)


def owner(code, *, besides=None):
    return PROJECTS.owner(code, besides=besides)


def saved_code(project):
    return PROJECTS.saved_code(project)


def code_problem(code, *, project=None):
    return PROJECTS.code_problem(code, item=project)


def clean_code(code, *, project=None):
    return PROJECTS.clean_code(code, item=project)


def looks_like_a_code(text):
    return PROJECTS.looks_like_a_code(text)
