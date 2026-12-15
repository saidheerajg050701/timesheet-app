"""System checks: the project and task code formats must be valid patterns (Change 20, D-217;
Change 21, D-223).

runserver, migrate and every other management command run the checks first, so a mistyped
PROJECT_CODE_PATTERN or TASK_CODE_PATTERN stops the app before anybody types a code.
"""

from django.core.checks import Error, register

from apps.projects.services.codes import PROJECTS, TASKS


@register()
def code_patterns_are_valid(app_configs, **kwargs):
    errors = []
    for kind, check_id in ((PROJECTS, "projects.E001"), (TASKS, "projects.E002")):
        if problem := kind.pattern_problem():
            hint = f"Fix {kind.pattern_setting} in .env (in Docker: docker.env); see .env.example."
            errors.append(Error(problem, hint=hint, id=check_id))
    return errors
