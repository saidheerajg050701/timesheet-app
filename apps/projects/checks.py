"""System checks: the project code format must be a valid pattern (Change 20, D-217).

runserver, migrate and every other management command run the checks first, so a mistyped
PROJECT_CODE_PATTERN stops the app before anybody types a code.
"""

from django.conf import settings
from django.core.checks import Error, register

from apps.projects.services.codes import pattern_problem


@register()
def project_code_pattern_is_valid(app_configs, **kwargs):
    if problem := pattern_problem(settings.PROJECT_CODE_PATTERN):
        hint = "Fix PROJECT_CODE_PATTERN in .env (in Docker: docker.env); see .env.example."
        return [Error(problem, hint=hint, id="projects.E001")]
    return []
