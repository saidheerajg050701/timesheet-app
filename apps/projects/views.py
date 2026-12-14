"""Adding a missing project from a week grid (Change 20, D-218). Thin: the rules are in
apps/projects/services/added_projects.py; who may add is permissions.can_add_project.

GET  /projects/add/?code=…&combo=…  the small form shown in the "+ Add row" / Change row dialog
POST /projects/add/                  add it — or the projects to pick instead (same code, similar
                                     name); a problem answers 400 with the message as text
"""

import re

from django.core.exceptions import ValidationError
from django.http import HttpResponseBadRequest
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.directory.services.permissions import can_add_project, ensure
from apps.projects.services.added_projects import WHERE, add_project, limit_problem
from apps.projects.services.codes import code_problem, normalize
from apps.projects.services.tasks import task_choices

SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")


def _where(request):
    where = request.POST.get("where") or request.GET.get("where") or ""
    return where if where in WHERE else "own"


@require_http_methods(["GET", "POST"])
def add(request):
    me = request.user.employee
    ensure(can_add_project(me))
    now = timezone.now()
    if request.method == "GET":
        if problem := limit_problem(me, now):
            return HttpResponseBadRequest(problem)
        code = normalize(request.GET.get("code"))
        if problem := code_problem(code):  # the format; already somebody's code
            return HttpResponseBadRequest(problem)
        combo = request.GET.get("combo", "")
        context = {
            "code": code,
            "prefix": (combo if SAFE_ID.fullmatch(combo) else "new-project") + "-add",
            "where": _where(request),
        }
        return render(request, "projects/_add_project.html", context)
    try:
        added = add_project(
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
