"""The admin site: directory admins only, nothing outside the audited services (D-87, D-93)."""

from functools import update_wrapper

from django.apps import apps
from django.contrib import admin
from django.contrib.admin.apps import AdminConfig
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from apps.directory.admin_base import ViewOnlyAdmin


class CompanyAdminSite(admin.AdminSite):
    site_header = "Timesheets Admin"  # light branding only (D-104)
    site_title = "Timesheets Admin"

    def has_permission(self, request):
        """Only a logged-in, ACTIVE employee with is_admin (is_staff mirrors it, D-13)."""
        user = request.user
        employee = getattr(user, "employee", None) if user.is_authenticated else None
        return bool(
            user.is_active
            and user.is_staff
            and employee is not None
            and employee.is_admin
            and employee.status == employee.Status.ACTIVE
        )

    def admin_view(self, view, cacheable=False):
        """Logged-in non-admins get 403 straight away; anonymous users go to /login/ (D-29)."""
        inner = super().admin_view(view, cacheable)

        def wrapper(request, *args, **kwargs):
            if request.user.is_authenticated and not self.has_permission(request):
                raise PermissionDenied("Only directory admins can open the admin site.")
            return inner(request, *args, **kwargs)

        return update_wrapper(wrapper, inner)

    def get_urls(self):
        """Admin → Data uploads (Change 22, D-228) next to the models' pages."""
        from django.urls import path

        from apps.directory import upload_pages as pages  # the models load first

        view = self.admin_view
        return [
            path("data-uploads/", view(pages.index), name="data_uploads"),
            path("data-uploads/history/", view(pages.history), name="data_upload_history"),
            path(
                "data-uploads/history/<int:pk>/file/",
                view(pages.history_file),
                name="data_upload_file",
            ),
            path("data-uploads/guide/", view(pages.guide_page), name="data_uploads_guide"),
            path("data-uploads/<str:key>/", view(pages.upload), name="data_upload"),
            path("data-uploads/<str:key>/download/", view(pages.download), name="data_download"),
            path(
                "data-uploads/<str:key>/template.<str:extension>",
                view(pages.template),
                name="data_upload_template",
            ),
            *super().get_urls(),
        ]

    def password_change(self, request, extra_context=None):
        """Passwords change only on Profile, where the change is audited (D-91)."""
        return redirect("profile")

    def password_change_done(self, request, extra_context=None):
        return redirect("profile")


class LoginRecordAdmin(ViewOnlyAdmin):
    """django-axes' records: view only (D-87). Its own clean-up action, which deletes without an
    audit row, is taken away; failed attempts get "Clear selected lockouts" instead (D-201)."""

    actions = ("clear_lockouts",)

    def get_actions(self, request):
        mine = self.model._meta.model_name == "accessattempt"
        return {
            name: action
            for name, action in super().get_actions(request).items()
            if mine and name == "clear_lockouts"
        }

    @admin.action(description="Clear selected lockouts (these attempts are forgotten)")
    def clear_lockouts(self, request, queryset):
        from apps.directory.services.lockout import clear_records  # models load first

        count = clear_records(request.user.employee, queryset)
        self.message_user(request, f"Cleared {count} record(s); logging in works again.")


class CompanyAdminConfig(AdminConfig):
    default_site = "apps.directory.admin_site.CompanyAdminSite"

    def ready(self):
        from django.contrib.auth.models import Group  # models load after the app configs

        super().ready()  # every app's admin.py is registered now
        site = admin.site
        if site.is_registered(Group):  # access comes from is_admin, not groups (D-13)
            site.unregister(Group)
        for model in apps.get_app_config("axes").get_models():  # lockouts: view only (D-87)
            if site.is_registered(model):
                original = type(site.get_model_admin(model))
                site.unregister(model)
                site.register(
                    model, type(f"ViewOnly{original.__name__}", (LoginRecordAdmin, original), {})
                )
