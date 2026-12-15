"""Adding a missing project or task from a week grid (Change 20, D-218; Change 21, D-224).
Thin: the rules are in apps/projects/services/added_projects.py and added_tasks.py; who may add
is permissions.can_add_project / can_add_task.

GET  /projects/add/?code=…&combo=…            the small form shown in the "+ Add row" / Change
                                               row dialog, below the project box
POST /projects/add/                            add it — or the projects to pick instead (same
                                               code, similar name); a problem answers 400 with
                                               the message as text
GET  /projects/tasks/?project=…&q=…            the task box's list: the project's allowed tasks,
                                               then "Not in the list?"
GET  /projects/tasks/add/?project=…&code=…     the small form below the task box
POST /projects/tasks/add/  (project, …)        add a task — or use=<task id>: allow that
                                               existing task on the project — or the tasks to
                                               pick instead; a problem answers 400
"""

import re

from django.core.exceptions import ValidationError
from django.http import HttpResponseBadRequest
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.directory.services.permissions import can_add_project, can_add_task, ensure
from apps.projects.models import Project, Task
from apps.projects.services import added_projects, added_tasks
from apps.projects.services.adding import WHERE
from apps.projects.services.codes import TASKS, code_problem, normalize
from apps.projects.services.tasks import task_choices

SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")


def _where(request):
    where = request.POST.get("where") or request.GET.get("where") or ""
    return where if where in WHERE else "own"


def _form(request, kind, code, name_length):
    combo = request.GET.get("combo", "")
    context = {
        "kind": kind,
        "code": code,
        "prefix": (combo if SAFE_ID.fullmatch(combo) else f"new-{kind}") + "-add",
        "where": _where(request),
        "name_length": name_length,
    }
    return render(request, "projects/_add_form.html", context)


@require_http_methods(["GET", "POST"])
def add(request):
    me = request.user.employee
    ensure(can_add_project(me))
    now = timezone.now()
    if request.method == "GET":
        if problem := added_projects.limit_problem(me, now):
            return HttpResponseBadRequest(problem)
        code = normalize(request.GET.get("code"))
        if problem := code_problem(code):  # the format; already somebody's code
            return HttpResponseBadRequest(problem)
        return _form(request, "project", code, added_projects.NAME_LENGTH)
    try:
        added = added_projects.add_project(
            me,
            code=request.POST.get("code", ""),
            name=request.POST.get("name", ""),
            description=request.POST.get("description", ""),
            confirmed=request.POST.get("confirmed") == "1",
            where=_where(request),
            now=now,
        )
    except ValidationError as exc:
        return HttpResponseBadRequest(" ".join(exc.messages))
    return render(
        request,
        "projects/_project_added.html",
        {"added": added, "task_lists": task_choices()},
    )


# --- tasks (Change 21, D-224) ---------------------------------------------------------------


def _project(request):
    value = request.POST.get("project") or request.GET.get("project") or ""
    return Project.objects.filter(pk=value).first() if value.isdigit() else None


def _task_lists(project):
    """The project's allowed tasks for the page's task choices (search_box.js merges them)."""
    return task_choices(Project.objects.filter(pk=project.pk))


@require_GET
def task_options(request):
    me = request.user.employee
    project = _project(request)
    if problem := added_tasks.project_problem(project):
        return HttpResponseBadRequest(problem)
    text = request.GET.get("q", "")
    context = {
        "project": project,
        "tasks": added_tasks.tasks_for(project, text),
        "choices": added_tasks.task_choices_for(text, project, me, timezone.now())
        if can_add_task(me)
        else None,
        "task_lists": _task_lists(project),
    }
    return render(request, "projects/_task_options.html", context)


@require_http_methods(["GET", "POST"])
def task_add(request):
    me = request.user.employee
    ensure(can_add_task(me))
    project = _project(request)
    if problem := added_tasks.project_problem(project):
        return HttpResponseBadRequest(problem)
    now = timezone.now()
    if request.method == "GET":
        if problem := added_tasks.limit_problem(me, now):
            return HttpResponseBadRequest(problem)
        code = normalize(request.GET.get("code"))
        if problem := TASKS.code_problem(code):  # the format; already somebody's code
            return HttpResponseBadRequest(problem)
        return _form(request, "task", code, added_tasks.NAME_LENGTH)
    try:
        if use := request.POST.get("use", ""):
            task = Task.objects.filter(pk=use).first() if use.isdigit() else None
            added = added_tasks.use_task(me, project, task, where=_where(request))
        else:
            added = added_tasks.add_task(
                me,
                project,
                code=request.POST.get("code", ""),
                name=request.POST.get("name", ""),
                description=request.POST.get("description", ""),
                confirmed=request.POST.get("confirmed") == "1",
                where=_where(request),
                now=now,
            )
    except ValidationError as exc:
        return HttpResponseBadRequest(" ".join(exc.messages))
    context = {"added": added, "project": project, "task_lists": _task_lists(project)}
    return render(request, "projects/_task_added.html", context)
