from datetime import timedelta

from django.contrib import admin

from apps.audit.services.pay_views import EVERYONE, What, record_view
from apps.directory.admin_base import ViewOnlyAdmin
from apps.directory.models import Employee
from apps.payroll.models import PayrollWeek


@admin.register(PayrollWeek)
class PayrollWeekAdmin(ViewOnlyAdmin):
    """Read-only: payroll records change only through the payroll services (D-15, D-67)."""

    list_display = (
        "employee_code",
        "employee_name",
        "week_start",
        "version",
        "status",
        "total_minutes",
        "export_batch",
    )
    list_filter = ("status", "period_start", "department")
    search_fields = ("employee_code", "employee_name", "export_batch")
    ordering = ("-week_start", "employee_code", "-version")

    def changelist_view(self, request, extra_context=None):
        """The same hours as in the registers: opening the list or a record is recorded (D-202)."""
        response = super().changelist_view(request, extra_context)
        if response.status_code == 200:
            filters = request.GET.dict()
            record_view(request.user.employee, What.RECORDS, people=EVERYONE, filters=filters)
        return response

    def change_view(self, request, object_id, form_url="", extra_context=None):
        response = super().change_view(request, object_id, form_url, extra_context)
        week = self.get_object(request, object_id)
        if response.status_code == 200 and week is not None:
            record_view(
                request.user.employee,
                What.RECORDS,
                employee=Employee.objects.filter(employee_code=week.employee_code).first(),
                people=f"{week.employee_code} {week.employee_name}",
                start=week.week_start,
                end=week.week_start + timedelta(days=6),
            )
        return response
