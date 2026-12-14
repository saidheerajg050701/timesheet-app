from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    """Projects (the company's codes), tasks, allowed tasks and budgets (D-148–D-154, D-168,
    D-174, D-217–D-221)."""

    name = "apps.projects"
    label = "projects"

    def ready(self):
        from apps.projects import checks  # noqa: F401 — registers the code-format check (D-217)
