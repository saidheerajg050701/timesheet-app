from django.conf import settings
from django.utils import timezone

from apps.directory.models import Employee
from apps.directory.services import sessions
from apps.directory.services.navigation import sidebar
from apps.directory.services.permissions import menu_for


def current_employee(request):
    """`me` (the logged-in employee, FR-4 header), `menu` (what they may open, open requests)
    and `nav` (the sidebar built from it, D-176)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    me = Employee.objects.select_related("team", "manager").get(pk=user.employee_id)
    menu = menu_for(me)
    if menu["approvals"]:
        from apps.timesheets.services.changes import open_request_count

        menu["open_requests"] = open_request_count(me)
    match = getattr(request, "resolver_match", None)
    current = match.view_name if match else ""
    left = sessions.left(getattr(request, "session", {}), timezone.now())
    return {
        "login_left": left,  # for js/session.js: warn before the login ends (D-200)
        "login_warn": sessions.warn_seconds(),
        "login_hours": settings.SESSION_MAX_HOURS,
        "me": me,
        "menu": menu,
        "nav": sidebar(menu, current),
        # The command palette also finds people for those who may open a page about them (D-185).
        "palette_people": menu["team"] or menu["payroll"],
    }
