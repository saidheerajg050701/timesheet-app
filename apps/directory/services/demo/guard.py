"""When the demo company may be built (Change 16, D-204): only in an app without any data, and
never with production settings. Demo people next to real ones could not be told apart — and all
of them have the same password."""

from django.apps import apps
from django.conf import settings

from apps.directory.services.data_import import holds_demo_company

OUR_APPS = (
    "directory",
    "projects",
    "timesheets",
    "compensation",
    "payroll",
    "audit",
    "notifications",
)
# Rows every new app has (the default tasks), and the counting of "Forgot your password?".
NOT_DATA = {"projects.Task", "directory.ResetRequest"}


class DemoRefused(Exception):
    """The demo company was not built; nothing was changed."""


class DemoDataExists(DemoRefused):
    """… because there is data already, in either database."""


def tables_with_data():
    """The names of everything stored, in the main and in the payroll database."""
    models = [model for label in OUR_APPS for model in apps.get_app_config(label).get_models()]
    return [
        str(model._meta.verbose_name_plural)
        for model in models
        if not model._meta.proxy
        and model._meta.label not in NOT_DATA
        and model._default_manager.exists()
    ]


def check_demo_allowed():
    """Raise DemoRefused unless the demo company may be built here."""
    if not settings.DEMO_ALLOWED:
        raise DemoRefused(
            "The demo company is never built with production settings (DEMO_ALLOWED is off): "
            "this app is for real data."
        )
    if found := tables_with_data():
        what = "the demo company" if holds_demo_company() else ", ".join(found)
        raise DemoDataExists(
            f"The database already has data ({what}), so seed_demo did nothing. "
            "To start over, see docs/runbooks/demo-data.md."
        )
