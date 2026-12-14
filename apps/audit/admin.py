from django.contrib import admin
from django.contrib.admin import RelatedOnlyFieldListFilter

from apps.audit.models import AuditLog, PayView
from apps.audit.services.pay_views import What, record_view, shows_pay
from apps.compensation.services.pay import audit_amounts
from apps.directory.admin_base import ViewOnlyAdmin
from apps.directory.models import Employee


@admin.register(AuditLog)
class AuditLogAdmin(ViewOnlyAdmin):
    """Always read-only: audit rows are never edited or deleted (D-87, D-93)."""

    list_display = (
        "created_at",
        "action",
        "entity_type",
        "entity_id",
        "actor",
        "system_actor",
        "change_request",
    )
    list_filter = (
        "action",
        "entity_type",
        ("actor", RelatedOnlyFieldListFilter),
        "system_actor",
        "created_at",
    )
    search_fields = (
        "entity_id",
        "actor__employee_code",
        "actor__first_name",
        "actor__last_name",
        "system_actor",
    )
    list_select_related = ("actor", "change_request")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    def get_object(self, request, object_id, from_field=None):
        """A pay change's row is shown with the amounts of its records, which are in the payroll
        database (D-207); the row itself holds none."""
        row = super().get_object(request, object_id, from_field)
        if row is not None and shows_pay(row):
            row.before, row.after = audit_amounts(row.before), audit_amounts(row.after)
        return row

    def change_view(self, request, object_id, form_url="", extra_context=None):
        """The row of a pay change shows its amounts: opening it is recorded (D-202)."""
        response = super().change_view(request, object_id, form_url, extra_context)
        row = self.get_object(request, object_id)
        if response.status_code == 200 and row is not None and shows_pay(row):
            person = Employee.objects.filter(employee_code=row.entity_id).first()
            record_view(request.user.employee, What.AUDIT, employee=person, audit_row=row.pk)
        return response


@admin.register(PayView)
class PayViewAdmin(ViewOnlyAdmin):
    """Who viewed pay, costs or payroll hours, when and whose (Change 16, D-202). Read only, for
    HR admins; never an amount. Looking at this list isn't recorded itself."""

    list_display = ("viewed_at", "viewer", "what", "whose", "projects", "period")
    list_filter = ("what", ("viewer", RelatedOnlyFieldListFilter), "viewed_at")
    search_fields = (
        "viewer__employee_code",
        "viewer__first_name",
        "viewer__last_name",
        "employee__employee_code",
        "employee__first_name",
        "employee__last_name",
        "projects",
    )
    list_select_related = ("viewer", "employee")
    date_hierarchy = "viewed_at"
    ordering = ("-viewed_at", "-pk")

    @admin.display(description="Whose")
    def whose(self, view):
        return view.employee or view.people or "—"

    @admin.display(description="Period")
    def period(self, view):
        if view.period_start is None:
            return "—"
        return f"{view.period_start:%b %-d, %Y} – {view.period_end:%b %-d, %Y}"
