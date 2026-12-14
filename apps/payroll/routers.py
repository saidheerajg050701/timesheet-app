"""Keep payroll and pay in the "payroll" database and every other app out of it (B.6, D-207).

Pay (the compensation app) moved there in Change 17, so that salaries and rates sit behind the
payroll database's own logins."""

PAYROLL_APPS = {"payroll", "compensation"}
PAYROLL_DB = "payroll"


def in_payroll(model):
    return model._meta.app_label in PAYROLL_APPS


class PayrollRouter:
    def db_for_read(self, model, **hints):
        return PAYROLL_DB if in_payroll(model) else None

    def db_for_write(self, model, **hints):
        return PAYROLL_DB if in_payroll(model) else None

    def allow_relation(self, obj1, obj2, **hints):
        # No relations across databases: both in payroll or both not.
        return in_payroll(obj1) == in_payroll(obj2)

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return (app_label in PAYROLL_APPS) == (db == PAYROLL_DB)
