"""The company's project codes: the one place that reads a typed code (Change 20, D-217)."""

import pytest
from django.core.exceptions import ValidationError

from apps.projects.checks import project_code_pattern_is_valid
from apps.projects.services.codes import (
    audit_id,
    clean_code,
    code_problem,
    format_problem,
    looks_like_a_code,
    normalize,
)
from tests.factories import ProjectFactory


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
    assert project_code_pattern_is_valid(None) == []
    settings.PROJECT_CODE_PATTERN = "I[A-Z"
    (error,) = project_code_pattern_is_valid(None)
    assert error.id == "projects.E001" and "not a valid pattern" in error.msg
