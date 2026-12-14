from types import SimpleNamespace

from django.db import router

from apps.directory.models import User
from apps.payroll.routers import PayrollRouter

payroll_router = PayrollRouter()


def model_in(app_label):
    return SimpleNamespace(_meta=SimpleNamespace(app_label=app_label))


def test_payroll_app_reads_and_writes_payroll_database():
    """Helper check: payroll and pay (compensation, D-207) are routed to the payroll database."""
    for app in ("payroll", "compensation"):
        assert payroll_router.db_for_read(model_in(app)) == "payroll"
        assert payroll_router.db_for_write(model_in(app)) == "payroll"


def test_other_apps_use_default_database():
    """Helper check: every other app stays on the default database."""
    assert payroll_router.db_for_read(model_in("directory")) is None
    assert payroll_router.db_for_write(model_in("timesheets")) is None
    assert router.db_for_write(User) == "default"


def test_migrations_stay_in_their_own_database():
    """Helper check: payroll and pay tables only in the payroll database, others never there."""
    for app in ("payroll", "compensation"):
        assert payroll_router.allow_migrate("payroll", app) is True
        assert payroll_router.allow_migrate("default", app) is False
    assert payroll_router.allow_migrate("default", "directory") is True
    assert payroll_router.allow_migrate("payroll", "directory") is False
    assert payroll_router.allow_migrate("payroll", "auth") is False


def test_no_relations_across_databases():
    """Helper check: relations only between objects in the same database."""
    assert payroll_router.allow_relation(model_in("payroll"), model_in("payroll")) is True
    assert payroll_router.allow_relation(model_in("directory"), model_in("audit")) is True
    assert payroll_router.allow_relation(model_in("payroll"), model_in("directory")) is False
    assert payroll_router.allow_relation(model_in("compensation"), model_in("directory")) is False
