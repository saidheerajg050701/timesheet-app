"""The company's project and task codes: the one place that reads a typed code (Change 20,
D-217; Change 21, D-223)."""

import importlib
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError

from apps.projects.checks import code_patterns_are_valid
from apps.projects.models import Task
from apps.projects.services.codes import (
    TASKS,
    audit_id,
    clean_code,
    code_problem,
    format_problem,
    looks_like_a_code,
    normalize,
)
from tests.factories import ProjectFactory, task


@pytest.mark.django_db
def test_codes_are_the_companys(settings):
    """T-452: a typed code loses its spaces and gets capitals (" i-47 11 " = "I-4711"); it must fit
    PROJECT_CODE_PATTERN — at the start "I", then letters, digits or dashes, at most 20
    characters — and the message says the rule in PROJECT_CODE_FORMAT's words; a code another
    project has is refused, whatever its spelling, while a project may keep its own; empty means
    Code pending; when the company's format is set, only that format is accepted; a pattern
    that isn't valid stops the app at start-up (projects.E001) (D-217, D-220)."""
    assert normalize(" i-47 11 ") == "I-4711" and normalize(None) == normalize("  ") == ""
    for good in ("I-4711", "IX-12-B", "I1", "I" + "9" * 19):
        assert format_problem(good) == "", good
    assert format_problem("P-4711") == (
        '"P-4711" is not a project code. A code starts with I, then letters, digits or dashes, at '
        "most 20 characters (e.g. I-4711)."
    )
    assert format_problem("I") and format_problem("I_47") and format_problem("I-47.1")
    assert format_problem("I" + "9" * 20) == (
        '"I99999999999999999999" is too long: a project code has at most 20 characters.'
    )

    portal = ProjectFactory(code="I-4711", name="Customer Portal")
    old = ProjectFactory(code="PRJ-1", name="From before")
    assert code_problem("i-4711 ") == 'I-4711 is already the code of "Customer Portal".'
    assert code_problem("I-4711", project=portal) == ""  # its own code
    assert code_problem("prj-1", project=old) == ""  # kept, although not today's format
    assert code_problem("", project=portal) == "" and clean_code("  ") is None
    assert clean_code(" i-4712") == "I-4712"
    with pytest.raises(ValidationError, match="already the code"):
        clean_code("I-4711")
    assert looks_like_a_code("i-4712") and not looks_like_a_code("i-4711")
    assert not looks_like_a_code("portal") and not looks_like_a_code("")
    pending = ProjectFactory(code=None)
    assert (audit_id(portal), audit_id(pending)) == ("I-4711", f"pending #{pending.pk}")

    settings.PROJECT_CODE_PATTERN = r"P-\d{4}"
    settings.PROJECT_CODE_FORMAT = "is P- and four digits, like P-0042"
    assert format_problem("P-0042") == "" and format_problem("I-4712") == (
        '"I-4712" is not a project code. A code is P- and four digits, like P-0042.'
    )
    assert code_patterns_are_valid(None) == []
    settings.PROJECT_CODE_PATTERN = "I[A-Z"
    (error,) = code_patterns_are_valid(None)
    assert error.id == "projects.E001" and "not a valid pattern" in error.msg


@pytest.mark.django_db
def test_task_codes_are_the_companys(settings):
    """T-467: task codes follow the same rules as project codes, from the same place
    (codes.TASKS): a typed code loses its spaces and gets capitals (" dev " = "DEV"); it must fit
    TASK_CODE_PATTERN — 2 to 10 letters or digits — and the message says the rule in
    TASK_CODE_FORMAT's words; a code another task has is refused, whatever its spelling, while a
    task keeps its own — the nine tasks keep theirs whatever the format; empty means Code
    pending, shown as "Code pending" and audited as "pending #id", never a made-up code; a
    pattern that isn't valid stops the app at start-up (projects.E002); the migration writes
    every existing code in capitals without spaces, stops changing nothing when two would become
    one, and can only be undone once every task has a code (D-223, D-226)."""
    for good in ("DM", "DEV", "DATA2026", "A" * 10):
        assert TASKS.format_problem(good) == "", good
    assert TASKS.format_problem("D") == (
        '"D" is not a task code. A code has 2 to 10 letters or digits (e.g. DEV).'
    )
    assert TASKS.format_problem("DEV-1") and TASKS.format_problem("DÉV")
    assert TASKS.format_problem("A" * 11) == (
        '"AAAAAAAAAAA" is too long: a task code has at most 10 characters.'
    )
    dev = task("DEV")
    assert TASKS.code_problem(" d ev ") == 'DEV is already the code of "Development".'
    assert TASKS.code_problem("dev", item=dev) == "" and TASKS.code_problem("", item=dev) == ""
    assert TASKS.clean_code(" dm ") == "DM" and TASKS.clean_code("  ") is None
    with pytest.raises(ValidationError, match="already the code"):
        TASKS.clean_code("DEV")
    assert TASKS.looks_like_a_code("dm") and not TASKS.looks_like_a_code("dev")
    assert not TASKS.looks_like_a_code("data migration")  # 13 characters: a name, not a code
    pending = Task.objects.create(name="Data migration", sort_order=dev.sort_order)
    assert (str(pending), pending.code_label, pending.reference) == (
        "Data migration (Code pending)",
        "Code pending",
        "Data migration (Code pending)",
    )
    assert (audit_id(dev), audit_id(pending)) == ("DEV", f"pending #{pending.pk}")
    codes = [t.code for t in Task.objects.all()]
    assert codes[codes.index("DEV") + 1] is None  # after the coded tasks of its sort order

    settings.TASK_CODE_PATTERN = r"T\d{3}"
    settings.TASK_CODE_FORMAT = "is T and three digits, like T001"
    assert TASKS.format_problem("T001") == "" and TASKS.format_problem("DM") == (
        '"DM" is not a task code. A code is T and three digits, like T001.'
    )
    assert TASKS.code_problem("DEV", item=dev) == ""  # kept, although not today's format
    assert code_patterns_are_valid(None) == []
    settings.TASK_CODE_PATTERN = "[A-Z"
    (error,) = code_patterns_are_valid(None)
    assert error.id == "projects.E002" and "TASK_CODE_PATTERN is not a valid pattern" in error.msg

    migration = importlib.import_module("apps.projects.migrations.0003_task_codes_and_review")
    rows = [SimpleNamespace(code=c, save=lambda **kw: None) for c in (" dev", "Tst", "PLN")]
    stub = SimpleNamespace(objects=SimpleNamespace(order_by=lambda *a: rows))
    migration.normalize_codes(SimpleNamespace(get_model=lambda *a: stub), None)
    assert [r.code for r in rows] == ["DEV", "TST", "PLN"]
    rows = [SimpleNamespace(code=c, save=lambda **kw: None) for c in ("dm", "D M")]
    with pytest.raises(RuntimeError, match="would both get the code DM"):
        migration.normalize_codes(SimpleNamespace(get_model=lambda *a: stub), None)
    assert [r.code for r in rows] == ["dm", "D M"]  # nothing changed
    with pytest.raises(RuntimeError, match="no code yet: Data migration"):
        migration.codes_back(django_apps, None)
    pending.code = "DM"
    pending.save()
    migration.codes_back(django_apps, None)  # every task has a code: it may be undone
