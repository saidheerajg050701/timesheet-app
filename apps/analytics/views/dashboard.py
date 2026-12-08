"""The personal dashboard (FR-5, D-74–D-80)."""

from django.shortcuts import render
from django.utils import timezone

from apps.analytics.services.metrics import RANGES, dashboard_for, range_weeks
from apps.directory.services.permissions import can_access_approvals
from apps.timesheets.services.pending import waiting_for


def dashboard(request):
    """FR-5: the logged-in person's own dashboard. No parameter can pick another employee."""
    weeks = range_weeks(request.GET.get("weeks"))
    me, now = request.user.employee, timezone.now()
    dash = dashboard_for(me, weeks, now)
    # "Waiting for you" (D-177): only for people who approve others.
    waiting = waiting_for(me, now) if can_access_approvals(me) else None
    context = {"dash": dash, "ranges": RANGES, "waiting": waiting}
    return render(request, "analytics/dashboard.html", context)
