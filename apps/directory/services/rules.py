"""Directory safety rules shared by Admin edits, actions and the CSV import (D-89, D-90).

Ending someone's employment is checked here once, for Admin → Deactivate and for a file's end date
or status alike (Change 18, D-212).
"""

from apps.directory.services.signup import company_domain


def cycle_members(managers):
    """Employee ids that sit on a reporting loop, from {employee id: manager id}."""
    on_loop = set()
    for start in managers:
        seen, current = [], start
        while current is not None and current not in seen:
            seen.append(current)
            current = managers.get(current)
        if current is not None:  # walked back into the path: everything from there loops
            on_loop |= set(seen[seen.index(current) :])
    return on_loop


def creates_loop(managers, employee_id, manager_id):
    """Would giving `employee_id` this manager put them on a reporting loop?"""
    if manager_id is None:
        return False
    return employee_id in cycle_members({**managers, employee_id: manager_id})


def in_company_domain(email):
    return email.strip().lower().endswith(company_domain())


def domain_error(email):
    return f"{email} is not a company email address (it must end in {company_domain()})."


def first_entry_date(employee):
    """The first saved work date of the employee's entries, or None."""
    from apps.timesheets.models import TimeEntry

    if not employee.pk:
        return None
    entries = TimeEntry.objects.filter(timesheet__employee=employee)
    return entries.order_by("work_date").values_list("work_date", flat=True).first()


def hire_date_problem(employee, hire_date):
    """Why `employee` can't start on `hire_date`: they have hours before it (D-89)."""
    first = first_entry_date(employee)
    if hire_date and first and hire_date > first:
        return f"This employee has time entries from {first:%b %-d, %Y}."
    return None


def ending_problems(actor, employee, end_date, ending=()):
    """Why `employee` can't stop working after `end_date` (D-90, D-212). `ending`: the pks of the
    others whose employment ends in the same step; `actor` None for the terminal import. Hours
    after the end date don't refuse it: they stop counting (D-213). The last active admin is
    checked by the caller, once for everyone ending."""
    from apps.directory.models import Employee

    active = Employee.Status.ACTIVE
    name = f"{employee.first_name} {employee.last_name}"
    problems = []
    if actor is not None and employee.pk == actor.pk:
        problems.append("You cannot deactivate yourself.")
    reports = employee.reports.filter(status=active).exclude(pk__in=ending)
    if reports.exists():
        problems.append(
            f"{name} still manages {reports.count()} active people; reassign their reports first."
        )
    if employee.hire_date and end_date < employee.hire_date:
        problems.append(f"{name}: the end date is before their hire date.")
    return problems
