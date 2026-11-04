"""The "what changed" summary in the approver's and the employee's emails (D-175)."""

from apps.notifications.services.changes import Change, compare


def row(day, minutes, category="PROJECT", project="I-001", task="DEV"):
    if category != "PROJECT":
        project = task = None
    return {
        "work_date": day,
        "category": category,
        "project": project,
        "task": task,
        "minutes": minutes,
    }


def test_changes_per_day_and_per_row():
    """T-273: the summary lists only the days and rows whose hours changed, before → after;
    project work by its charge code (I-001-DEV), other rows by category; nothing changed is
    "unchanged" (D-175)."""
    before = [
        row("2026-11-03", 480),
        row("2026-11-04", 60, "MEETING"),
        row("2026-11-05", 480, task="TEST"),
    ]
    after = [
        row("2026-11-03", 510),
        row("2026-11-04", 60, "MEETING"),
        row("2026-11-05", 240, task="TEST"),
        row("2026-11-05", 240, "PTO"),
        row("2026-11-02", 120, "TRAINING"),
    ]
    changes = compare(before, after)
    assert changes.days == [Change("Mon Nov 2", 0, 120), Change("Tue Nov 3", 480, 510)]
    assert changes.rows == [
        Change("I-001-DEV", 480, 510),
        Change("I-001-TEST", 480, 240),
        Change("PTO", 0, 240),
        Change("Training", 0, 120),
    ]
    assert not changes.unchanged
    assert compare(before, list(reversed(before))).unchanged
