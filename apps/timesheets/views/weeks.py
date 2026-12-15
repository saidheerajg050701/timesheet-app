from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.directory.services.permissions import can_add_project
from apps.projects.services.added_projects import add_choices
from apps.projects.services.projects import project_options
from apps.projects.services.tasks import task_choices
from apps.timesheets.forms import CATEGORY_GROUPS, parse_entries, parse_grid_keys
from apps.timesheets.grid import build_grid, row_notice
from apps.timesheets.models import ChangeRequest, Timesheet
from apps.timesheets.services.approvals import approval_for_week
from apps.timesheets.services.calendar import company_tz, week_start_for, week_state
from apps.timesheets.services.changes import can_request_change, open_request_for, raise_request
from apps.timesheets.services.grid_rows import (
    RowResult,
    change_row,
    copy_last_week,
    delete_row,
    fill_across,
    normalized,
    rows_from_week,
    split_key,
    target_problem,
)
from apps.timesheets.services.summary import summarize
from apps.timesheets.services.weeks import (
    STATUS_LABELS,
    WeekLocked,
    autosave_week,
    entry_rows,
    load_sheet,
    my_weeks,
    save_week,
)


def placeholder(request, title, phase):
    """A page built in a later phase; its permission is already enforced (D-30)."""
    return render(request, "placeholder.html", {"title": title, "phase": phase})


def timesheet_list(request):
    """My weeks: status, hours, deadline, late and missed (FR-8)."""
    me = request.user.employee
    now = timezone.now()
    weeks = my_weeks(me, now)
    return render(
        request,
        "timesheets/list.html",
        {
            "weeks": weeks,
            "missed": sum(state.is_missed for state, _, _ in weeks),
            "current_week": week_start_for(now.astimezone(company_tz()).date()),
        },
    )


def _own_week(request, week):
    """The logged-in employee's Sunday for `week`; future weeks don't open (D-33, D-111)."""
    week_start = week_start_for(week)
    today = timezone.now().astimezone(company_tz()).date()
    if week_start > week_start_for(today):
        raise Http404("Future weeks open on their Sunday.")
    return request.user.employee, week_start


def timesheet_week(request, week):
    """The week's entry rows: Save draft / Submit. Always the logged-in employee's own week."""
    if week_start_for(week) != week:
        return redirect("timesheet_week", week=week_start_for(week))
    me, week_start = _own_week(request, week)
    now = timezone.now()
    state = week_state(me, week_start, load_sheet(me, week_start), now)
    attempt = None
    if request.method == "POST":
        if not state.editable:
            raise WeekLocked("This week can't be changed.")
        submit = request.POST.get("action") == "submit"
        attempt = SaveAttempt(request.POST, week_start)
        if not attempt.errors:
            try:
                save_week(me, week_start, attempt.entries, now=now, submit=submit)
            except ValidationError as exc:
                attempt.rule_errors(exc.messages)
            else:
                messages.success(request, "Week submitted." if submit else "Draft saved.")
                return redirect("timesheet_week", week=week_start)
    context = _week_context(me, state, attempt, now)
    return render(request, "timesheets/week.html", context)


@require_POST
def timesheet_autosave(request, week):
    """The grid saving itself a moment after a change (Change 15, D-181): Save draft without
    the button, answered as JSON for the "Saved at 10:42" note. The rules are autosave_week's
    (save_week, never a submit: the posted "action" is not read). 403 when the week can't be
    changed, 400 with the problems when a rule is broken; nothing is saved in either case."""
    me, week_start = _own_week(request, week)
    now = timezone.now()
    attempt = SaveAttempt(request.POST, week_start)
    errors = [str(message) for message in attempt.errors]
    result = None
    if not errors:
        try:
            result = autosave_week(me, week_start, attempt.entries, now=now)
        except WeekLocked as exc:
            return JsonResponse({"saved": False, "locked": True, "errors": [str(exc)]}, status=403)
        except ValidationError as exc:
            errors = list(exc.messages)
    if errors:
        return JsonResponse({"saved": False, "errors": errors}, status=400)
    state = week_state(me, week_start, result.sheet, now)
    badges = render_to_string(
        "includes/week_badges.html",
        {"state": state, "label": STATUS_LABELS[state.status], "badge_id": "week-status"},
    )
    saved_at = now.astimezone(company_tz()).strftime("%-I:%M %p")
    return JsonResponse({"saved": True, "changed": result.saved, "at": saved_at, "badges": badges})


class SaveAttempt:
    """A posted week that didn't save: the grid is shown again exactly as posted (D-107),
    with each problem on its cell (D-108). Shared by the week page and Edit directly."""

    def __init__(self, post, week_start):
        self.week_start = week_start
        self.parsed = parse_entries(post, week_start)
        self.keys = parse_grid_keys(post)
        self.entries = self.parsed.entries
        self.errors = list(self.parsed.errors)
        self.messages = []

    def rule_errors(self, messages):
        self.errors = self.messages = list(messages)

    def grid(self, last_day=None):
        return build_grid(
            self.parsed.rows,
            self.week_start,
            editable=True,
            entries=self.entries,
            problems=self.parsed.problems,
            messages=self.messages,
            keys=self.keys,
            last_day=last_day,
        )


def week_grid(sheet, week_start, attempt=None, *, editable, employee=None):
    """The grid for a saved week, or for a failed save (D-109). Days after the employee's last
    working day are marked and read-only (D-213)."""
    person = employee or (sheet.employee if sheet else None)
    last_day = person.end_date if person else None
    if attempt is not None:
        return attempt.grid(last_day)
    return build_grid(entry_rows(sheet), week_start, editable=editable, last_day=last_day)


def today_column(week_start, now):
    """Which day column of this week is today, company time: 0 (Sunday) … 6, or None when
    today is in another week (D-177). The grid highlights it."""
    offset = (now.astimezone(company_tz()).date() - week_start).days
    return offset if 0 <= offset < 7 else None


def _week_context(me, state, attempt, now):
    sheet = state.timesheet
    entries = attempt.entries if attempt else list(sheet.entries.all()) if sheet else []
    grid = week_grid(sheet, state.week_start, attempt, editable=state.editable, employee=me)
    open_until = None
    if state.editable:
        reopened = sheet and sheet.status == Timesheet.Status.REOPENED
        open_until = sheet.reopen_until if reopened else state.deadline
    current_week = week_start_for(now.astimezone(company_tz()).date())
    return {
        "state": state,
        "status_label": STATUS_LABELS[state.status],
        "sheet": sheet,
        "grid": grid,
        "summary": summarize(entries, me, state.week_start),
        "summary_url": reverse("timesheet_totals", args=[state.week_start]),
        "change_request": open_request_for(sheet),
        "approval": approval_for_week(sheet),
        "can_request_change": can_request_change(state, now),
        "errors": grid.errors,
        "open_until": open_until,
        "now": now,
        "today_col": today_column(state.week_start, now),
        "tiles_state": state,  # the four tiles under the grid (D-177)
        "tiles_label": STATUS_LABELS[state.status],
        "copy_rows": copy_offer(me, state.week_start, grid) if state.editable else 0,
        # The grid saves itself only on the employee's own editable week (D-181).
        "autosave_url": reverse("timesheet_autosave", args=[state.week_start])
        if state.editable
        else "",
        "previous_week": state.week_start - timedelta(weeks=1),
        "next_week": state.week_start + timedelta(weeks=1)
        if state.week_start < current_week
        else None,
        **grid_choices(state.week_start, editor_urls("timesheet", state.week_start)),
    }


ADD_FROM = {"timesheet": "own", "request": "edit", "approval_week": "approval"}  # D-218


def editor_urls(name, *args):
    """(rows_url, projects_url, add_url, task_add_url) of one week editor — "timesheet" (the
    employee's own week), "request" (Edit directly) or "approval_week" (the Approvals edit):
    where its row actions post the week as typed (D-129), where its project search box asks
    (D-157) and where a missing project or task is added, saying from which grid (D-218,
    D-224)."""
    where = f"?where={ADD_FROM[name]}"
    return (
        reverse(f"{name}_rows", args=args),
        reverse(f"{name}_projects", args=args),
        reverse("project_add") + where,
        reverse("task_add") + where,
    )


def grid_choices(week_start, urls):
    """What the editable grid's "+ Add row" and ⋮ dialogs offer: categories, a project search
    box (active projects, D-18, D-157) and a task search box with each project's allowed active
    tasks (D-152, D-224)."""
    rows_url, projects_url, add_url, task_add_url = urls
    return {
        "row_url": reverse("timesheet_row", args=[week_start]),
        "rows_url": rows_url,
        "projects_url": projects_url,
        "add_url": add_url,
        "task_add_url": task_add_url,
        "category_groups": CATEGORY_GROUPS,
        "task_choices": task_choices(),
    }


def project_list(request, employee, week_start):
    """HTMX: the project search box's list for `employee`'s week (D-157, D-158), then what can
    be added when the project isn't there (D-218), with every listed project's tasks (a project
    added after the page was drawn has them too). The caller has already checked that this user
    may edit that week."""
    text = request.GET.get("q", "")
    context = {
        "groups": project_options(text, employee, week_start),
        "choices": add_choices(text, request.user.employee, timezone.now())
        if can_add_project(request.user.employee)
        else None,
        "task_lists": task_choices(),
    }
    return render(request, "projects/_project_options.html", context)


def copy_offer(employee, week_start, grid):
    """How many of last week's rows "Copy last week's rows" would add: offered only on the
    employee's own week while it has no rows (D-183)."""
    return 0 if grid.rows else len(rows_from_week(employee, week_start)[0])


def row_action(request, week_start, urls, *, employee, own=False, **extra):
    """HTMX: the grid as typed with one row changed or deleted (D-129, D-130), one day's time
    copied to the other weekdays (D-184) or, on the employee's `own` week, last week's rows
    added (D-183). Never saves: the caller has already checked that this user may edit this
    week of `employee`."""
    parsed = parse_entries(request.POST, week_start)
    keys = parse_grid_keys(request.POST)
    action = request.POST.get("row-action")
    source = split_key(request.POST.get("row-key"))
    target = tuple(request.POST.get(f"new-{n}", "") for n in ("category", "project", "task"))
    try:
        if action == "delete":
            result = delete_row(parsed.rows, keys, source)
        elif action == "change":
            result = change_row(parsed.rows, keys, source, target)
        elif action == "fill":
            day = request.POST.get("fill-day", "")
            result = fill_across(
                parsed.rows, parsed.entries, keys, source, day, employee, week_start
            )
        elif action == "restore":  # typed before the login ended: the grid as posted (D-200)
            result = RowResult(parsed.rows, keys, 0)
        elif action == "copy" and own:
            result = copy_last_week(parsed.rows, keys, employee, week_start)
        else:
            raise ValidationError("Choose Change or Delete.")
    except ValidationError as exc:
        return HttpResponseBadRequest(" ".join(exc.messages))
    grid = build_grid(
        result.rows, week_start, editable=True, keys=result.keys, last_day=employee.end_date
    )
    context = {
        "grid": grid,
        "notice": row_notice(action, source, result),
        "copy_rows": copy_offer(employee, week_start, grid) if own else 0,
        **grid_choices(week_start, urls),
        **extra,
    }
    return render(request, "timesheets/_grid.html", context)


@require_POST
def timesheet_rows(request, week):
    """HTMX: change or delete a row of the employee's own week, only while it is editable."""
    me, week_start = _own_week(request, week)
    if not week_state(me, week_start, load_sheet(me, week_start), timezone.now()).editable:
        raise WeekLocked("This week can't be changed.")
    today = today_column(week_start, timezone.now())
    urls = editor_urls("timesheet", week_start)
    return row_action(request, week_start, urls, employee=me, own=True, today_col=today)


@require_GET
def timesheet_projects(request, week):
    """HTMX: the project search list for the employee's own open week (D-157)."""
    me, week_start = _own_week(request, week)
    if not week_state(me, week_start, load_sheet(me, week_start), timezone.now()).editable:
        raise WeekLocked("This week can't be changed.")
    return project_list(request, me, week_start)


@require_POST
def timesheet_totals(request, week):
    """HTMX: the day summary recomputed on the server from the rows as typed. Never saves."""
    me, week_start = _own_week(request, week)
    entries = parse_entries(request.POST, week_start).entries
    state = week_state(me, week_start, load_sheet(me, week_start), timezone.now())
    context = {
        "summary": summarize(entries, me, week_start),
        "summary_url": request.path,
        "live": True,
        "tiles_state": state,
        "tiles_label": STATUS_LABELS[state.status],
    }
    return render(request, "timesheets/_summary.html", context)


@require_GET
def timesheet_row(request, week):
    """HTMX: one empty grid row for "+ Add row" (D-107): an active project and one of its
    allowed, active tasks for project work (D-18, D-152)."""
    me, week_start = _own_week(request, week)
    typed = ":".join(request.GET.get(n, "") for n in ("category", "project", "task"))
    key = normalized(*split_key(typed))  # the task by its id (D-226)
    problem = target_problem(*key)
    if problem:
        return HttpResponseBadRequest(problem)
    grid = build_grid([], week_start, editable=True, keys=[key], last_day=me.end_date)
    context = {"row": grid.rows[0], "grid": grid}
    return render(request, "timesheets/_grid_row.html", context)


@require_POST
def request_change(request, week):
    """The employee asks their manager to change a submitted, locked or approved week."""
    me, week_start = _own_week(request, week)
    try:
        raise_request(me, week_start, request.POST.get("reason", ""), now=timezone.now())
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, "Change requested. Your manager will see it in their inbox.")
    return redirect("timesheet_week", week=week_start)


def request_list(request):
    """My change requests and how they were handled (FR-9)."""
    requests = (
        ChangeRequest.objects.filter(timesheet__employee=request.user.employee)
        .select_related("timesheet", "reviewer")
        .order_by("-created_at", "-pk")
    )
    return render(request, "timesheets/my_requests.html", {"requests": requests})
