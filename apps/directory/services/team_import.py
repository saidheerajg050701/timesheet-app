"""Teams from a file, and the team rule both the teams file and the employees file use
(Change 16, D-203)."""

from dataclasses import dataclass, field

from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Team
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns

REQUIRED = {
    "team": "The team's name. A team with this name is updated, a new name is added.",
    "department": "The department the team belongs to.",
}
OPTIONAL = {}


@dataclass
class TeamResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    changes: list = field(default_factory=list)  # [(name, "created"|"updated", {f: (old, new)})]


def current_rows():
    """Every team in this file's columns: what Admin → Data uploads → Download current data
    gives (Change 22, D-231). Uploaded again unchanged, it changes nothing."""
    return [
        {"team": team.name, "department": team.department}
        for team in Team.objects.order_by("name", "pk")
    ]


def team_problems(lines):
    """What is wrong with the teams named in a file: [(line, team, department)] → errors. Names
    that differ only in capitals are one team typed twice; one file can't give a team two
    departments; a new team needs one."""
    errors = []
    known = {team.name.casefold(): team for team in Team.objects.all()}
    spelled, departments = {}, {}
    for line, name, department in lines:
        if not name:
            continue
        key = name.casefold()
        usual = known[key].name if key in known else spelled.setdefault(key, name)
        if name != usual:
            errors.append(f'Line {line}: team "{name}" is written "{usual}" elsewhere.')
        if not department:
            continue
        first = departments.setdefault(key, (line, department))
        if first[1] != department:
            errors.append(
                f'Line {line}: team "{name}" has department "{department}", but '
                f'"{first[1]}" on line {first[0]}.'
            )
    for line, name, _ in lines:
        if name and name.casefold() not in known and name.casefold() not in departments:
            errors.append(
                f'Line {line}: department is required when team is set, because "{name}" is new.'
            )
            departments[name.casefold()] = (line, "")  # said once
    return errors


def upsert_team(name, department, who):
    """(team, None | "created" | "updated", old department); audited. An empty department leaves
    the team's as it is."""
    team, created = Team.objects.get_or_create(name=name, defaults={"department": department})
    if created:
        record(AuditLog.Action.CREATE, "Team", name, after={"department": department}, **who)
        return team, "created", ""
    if not department or team.department == department:
        return team, None, team.department
    old, team.department = team.department, department
    team.save()
    record(
        AuditLog.Action.UPDATE,
        "Team",
        name,
        before={"department": old},
        after={"department": department},
        **who,
    )
    return team, "updated", old


def import_teams(rows, *, columns, actor, dry_run=False):
    """Add and update teams, all or nothing. `dry_run` does it all and rolls back: the preview."""
    if errors := missing_columns(REQUIRED, columns):
        raise ImportRefused(errors)
    errors, parsed, seen = [], [], {}
    for index, raw in enumerate(rows):
        cells = Cells(raw, index, errors)
        name, department = cells.required("team"), cells.required("department")
        cells.limit("team", name, Team, "name")
        cells.limit("department", department, Team, "department")
        if name and name.casefold() in seen:
            cells.refuse(f'team "{name}" repeats line {seen[name.casefold()]}.')
        seen.setdefault(name.casefold(), cells.line)
        parsed.append((cells.line, name, department))
    errors = errors or team_problems(parsed)
    if errors:
        raise ImportRefused(errors)
    result = TeamResult()
    with transaction.atomic():
        for _, name, department in parsed:
            _, change, old = upsert_team(name, department, {"actor": actor})
            if change is None:
                result.unchanged += 1
            elif change == "created":
                result.created += 1
                result.changes.append((name, change, {}))
            else:
                result.updated += 1
                result.changes.append((name, change, {"department": (old, department)}))
        if dry_run:
            transaction.set_rollback(True)
    return result
