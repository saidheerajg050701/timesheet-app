from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin import RelatedOnlyFieldListFilter
from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.hashers import identify_hasher
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html_join

from apps.audit.services.pay_views import What, record_view
from apps.compensation.admin import PayAdminMixin
from apps.compensation.models import PayRecord
from apps.directory.admin_base import AuditedAdmin, ViewOnlyAdmin
from apps.directory.import_pages import EXAMPLE, KINDS, import_page, template_file
from apps.directory.models import Employee, Invitation, Team, User
from apps.directory.services import data_import, directory_admin, invitations, links, lockout
from apps.directory.services.permissions import can_import, ensure
from apps.directory.services.signup import check_eligibility
from apps.projects.models import Project
from apps.timesheets.services import last_day


@admin.register(Team)
class TeamAdmin(AuditedAdmin):
    list_display = ("name", "department")
    list_filter = ("department",)
    search_fields = ("name", "department")
    save_service = staticmethod(directory_admin.save_team)


class EmployeeForm(forms.ModelForm):
    """Expected hours are typed as hours (e.g. 37.5) and stored as minutes (D-87)."""

    expected_weekly_hours = forms.DecimalField(
        min_value=Decimal("0.25"),
        max_value=Decimal("80"),
        decimal_places=2,
        step_size=Decimal("0.25"),
        help_text="Hours per week, in quarter hours (40 = full time).",
    )

    class Meta:
        model = Employee
        fields = (
            "employee_code",
            "first_name",
            "last_name",
            "email",
            "job_title",
            "team",
            "manager",
            "location",
            "hire_date",
            "expected_weekly_hours",
            "is_admin",
            "is_payroll",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        minutes = self.instance.expected_weekly_minutes
        self.fields["expected_weekly_hours"].initial = Decimal(minutes) / 60

    def clean_employee_code(self):
        return self.cleaned_data["employee_code"].strip().upper()

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def _post_clean(self):
        super()._post_clean()
        hours = self.cleaned_data.get("expected_weekly_hours")
        if hours is not None:
            self.instance.expected_weekly_minutes = int(hours * 60)


class DeactivateForm(forms.Form):
    end_date = forms.DateField(
        label="End date (last working day)",
        widget=forms.DateInput(attrs={"type": "date"}),
        help_text="Today or earlier; not before the hire date or the last saved time entry.",
    )


@admin.register(Employee)
class EmployeeAdmin(PayAdminMixin, AuditedAdmin):
    form = EmployeeForm
    list_display = (
        "employee_code",
        "first_name",
        "last_name",
        "email",
        "job_title",
        "team",
        "manager",
        "status",
        "is_admin",
        "is_payroll",
    )
    list_filter = (
        "status",
        "team__department",
        "team",
        "is_admin",
        "is_payroll",
        ("manager", RelatedOnlyFieldListFilter),
    )
    search_fields = (
        "employee_code",
        "first_name",
        "last_name",
        "email",
        "job_title",
        "team__name",
        "team__department",
        "manager__first_name",
        "manager__last_name",
        "manager__employee_code",
    )
    list_select_related = ("team", "manager")
    autocomplete_fields = ("team", "manager")
    ordering = ("employee_code",)
    actions = ("deactivate", "reactivate", "send_invitation")
    save_service = staticmethod(directory_admin.save_employee)
    check_service = staticmethod(directory_admin.check_employee)

    def get_readonly_fields(self, request, obj=None):
        fixed = ("status", "end_date")  # changed only by Deactivate / Reactivate (D-90)
        return ("employee_code", *fixed, "pay") if obj else fixed

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("import/", view(self.import_view), name="directory_employee_import"),
            path(
                "import-data/", view(self.import_data_view), name="directory_employee_import_data"
            ),
            path(
                "import-data/<str:key>/",
                view(self.import_view),
                name="directory_employee_import_kind",
            ),
            path(
                "import-data/<str:key>/template.<str:extension>",
                view(self.import_template_view),
                name="directory_employee_import_template",
            ),
            path("export/", view(self.export_view), name="directory_employee_export"),
            path(
                "after-last-day/",
                view(self.after_last_day_view),
                name="directory_employee_after_last_day",
            ),
            path(
                "<int:pk>/reset-password/",
                view(self.reset_password_view),
                name="directory_employee_reset_password",
            ),
            path("<int:pk>/invite/", view(self.invite_view), name="directory_employee_invite"),
            path("invite/", view(self.invite_everyone_view), name="directory_employee_invite_all"),
            path(
                "<int:pk>/clear-lockout/",
                view(self.clear_lockout_view),
                name="directory_employee_clear_lockout",
            ),
            *self.pay_urls(view),  # the Pay pages (compensation app, D-174)
            *super().get_urls(),
        ]

    def page(self, request, template, title, **context):
        return TemplateResponse(
            request,
            f"admin/directory/employee/{template}",
            {**self.admin_site.each_context(request), "opts": self.opts, "title": title, **context},
        )

    # --- deactivate / reactivate (D-90) ---------------------------------------------------

    @admin.action(description="Deactivate selected employees")
    def deactivate(self, request, queryset):
        form = DeactivateForm(
            request.POST if "apply" in request.POST else None,
            initial={"end_date": timezone.localdate()},
        )
        if form.is_valid():
            try:
                count = directory_admin.deactivate(
                    request.user.employee, queryset, form.cleaned_data["end_date"]
                )
            except ValidationError as exc:
                for message in exc.messages:
                    self.message_user(request, message, messages.ERROR)
                self.message_user(request, "Nobody was deactivated.", messages.ERROR)
                return None
            self.message_user(request, f"Deactivated {count} employee(s).", messages.SUCCESS)
            return None
        return self.page(
            request,
            "deactivate.html",
            "Deactivate employees",
            form=form,
            employees=queryset,
            action_checkbox_name=ACTION_CHECKBOX_NAME,
        )

    @admin.action(description="Reactivate selected employees")
    def reactivate(self, request, queryset):
        try:
            count = directory_admin.reactivate(request.user.employee, queryset)
        except ValidationError as exc:
            for message in exc.messages:
                self.message_user(request, message, messages.ERROR)
            return
        self.message_user(request, f"Reactivated {count} employee(s).", messages.SUCCESS)

    # --- invitations (Change 16, D-198) ---------------------------------------------------

    @admin.action(description="Send an invitation to selected employees")
    def send_invitation(self, request, queryset):
        sent, problems = 0, []
        for employee in queryset.order_by("employee_code")[: invitations.BATCH]:
            try:
                link = invitations.invite(request.user.employee, employee, now=timezone.now())
            except ValidationError as exc:
                problems.extend(exc.messages)
                continue
            if failure := invitations.mail_failure(link):
                problems.append(f"The email to {employee.email} failed: {failure}")
                break  # the mail server is down: the others would fail too
            sent += 1
        if sent:
            self.message_user(request, f"Sent {sent} invitation(s).", messages.SUCCESS)
        for problem in dict.fromkeys(problems):
            self.message_user(request, problem, messages.ERROR)

    def invite_view(self, request, pk):
        """Send (or send again) one person's invitation, from their page or their Team page."""
        employee = get_object_or_404(Employee, pk=pk)
        eligibility = check_eligibility(employee)
        refused = "" if eligibility.ok else eligibility.message
        if request.method == "POST":
            self.send_invitation(request, Employee.objects.filter(pk=pk))
            return redirect("admin:directory_invitation_changelist")
        links.close_stale(timezone.now(), employee=employee)
        return self.page(
            request,
            "invite.html",
            f"Invite {employee}",
            employee=employee,
            refused=refused or invitations.email_problem(),
            waiting=links.open_links(kind=invitations.INVITATION, employee=employee).first(),
            days=settings.INVITATION_DAYS,
        )

    def invite_everyone_view(self, request):
        """Everyone without an account: who gets an invitation and who doesn't, then send."""
        now = timezone.now()
        everyone = invitations.everyone_without_account(now)
        problem = invitations.email_problem()
        if request.method == "POST" and not problem:
            sent = invitations.invite_many(request.user.employee, everyone.to_invite, now=now)
            self.message_user(request, f"Sent {sent.count} invitation(s).", messages.SUCCESS)
            if sent.failure:
                self.message_user(
                    request,
                    f"Stopped: the mail server didn't accept an email ({sent.failure}). "
                    "Check the email settings, then send the failed one again from this list.",
                    messages.ERROR,
                )
            if sent.left:
                self.message_user(
                    request,
                    f"{sent.left} more to invite: choose Invite everyone again.",
                    messages.WARNING,
                )
            return redirect("admin:directory_invitation_changelist")
        return self.page(
            request,
            "invite_everyone.html",
            "Invite everyone without an account",
            everyone=everyone,
            problem=problem,
            batch=invitations.BATCH,
            days=settings.INVITATION_DAYS,
        )

    def clear_lockout_view(self, request, pk):
        """HR lets someone try to log in again at once (D-201)."""
        employee = get_object_or_404(Employee, pk=pk)
        if request.method == "POST":
            removed = lockout.clear(request.user.employee, employee)
            text = f"The lockout of {employee} was cleared." if removed else "Nothing to clear."
            self.message_user(request, text, messages.SUCCESS if removed else messages.INFO)
        return redirect("admin:directory_employee_change", employee.pk)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        employee = self.get_object(request, object_id)
        extra = {}
        if employee is not None:
            extra = {
                "no_account": check_eligibility(employee).ok,
                "wrong_passwords": lockout.has_failures(employee.email, now=timezone.now()),
                "after_last_day": last_day.after_last_day([employee]),  # D-213
            }
        response = super().change_view(
            request, object_id, form_url, {**extra, **(extra_context or {})}
        )
        if employee is not None and response.status_code == 200:  # it shows the current pay (D-202)
            record_view(request.user.employee, What.EMPLOYEE, employee=employee)
        return response

    # --- hours after the last working day (D-213) -----------------------------------------

    def after_last_day_view(self, request):
        """Everyone with hours after their last working day: kept, counted nowhere."""
        return self.page(
            request,
            "after_last_day.html",
            "Hours after last working day",
            people=last_day.after_last_day(),
        )

    # --- password reset (D-91) ------------------------------------------------------------

    def reset_password_view(self, request, pk):
        employee = get_object_or_404(Employee, pk=pk)
        user = User.objects.filter(employee=employee).first()
        form = SetPasswordForm(user, request.POST or None) if user else None
        if form is not None:
            form.fields["new_password1"].label = "Temporary password"
            form.fields["new_password2"].label = "Temporary password (again)"
        if request.method == "POST" and form is not None and form.is_valid():
            try:
                directory_admin.reset_password(
                    request.user.employee, employee, form.cleaned_data["new_password1"]
                )
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                self.message_user(
                    request,
                    f"Temporary password set for {employee}. They must choose a new one at "
                    "their next login; any lockout was cleared.",
                    messages.SUCCESS,
                )
                return redirect("admin:directory_employee_change", employee.pk)
        return self.page(
            request,
            "reset_password.html",
            f"Reset password: {employee}",
            employee=employee,
            form=form,
            own=employee.pk == request.user.employee.pk,
        )

    # --- import and export (D-92, D-203) --------------------------------------------------

    def import_data_view(self, request):
        """The four files of real data, in their order, with templates to fill in."""
        counts = {
            "teams": Team.objects.count(),
            "employees": Employee.objects.count(),
            "projects": Project.objects.count(),
            "pay": PayRecord.objects.values("employee_id").distinct().count(),
        }
        steps = [(kind, counts[key]) for key, kind in KINDS.items()]
        return self.page(
            request,
            "import_data.html",
            "Import data",
            steps=steps,
            demo=data_import.holds_demo_company(),
        )

    def import_view(self, request, key="employees"):
        if key in ("employees", "pay") and "import-data" in request.path:
            return redirect(KINDS[key].url)  # their pages keep the addresses they had

        def page(template, title, **context):
            return self.page(request, template, title, **context)

        return import_page(request, key, page)

    def import_template_view(self, request, key, extension):
        ensure(key == EXAMPLE or can_import(request.user.employee, key))
        return template_file(key, extension)

    def export_view(self, request):
        """The employees in the current list filters, as CSV."""
        queryset = self.get_changelist_instance(request).get_queryset(request)
        text = directory_admin.export_employees(request.user.employee, queryset)
        response = HttpResponse("﻿" + text, content_type="text/csv; charset=utf-8")
        stamp = timezone.localdate().isoformat()
        response["Content-Disposition"] = f'attachment; filename="employees-{stamp}.csv"'
        return response

    def changelist_view(self, request, extra_context=None):
        extra = {
            "export_url": reverse("admin:directory_employee_export") + "?" + request.GET.urlencode()
        }
        return super().changelist_view(request, {**extra, **(extra_context or {})})


@admin.register(User)
class UserAdmin(ViewOnlyAdmin):
    list_display = (
        "email",
        "employee",
        "is_active",
        "is_staff",
        "must_change_password",
        "last_login",
    )
    list_filter = ("is_active", "is_staff", "must_change_password")
    search_fields = ("email", "employee__employee_code")
    list_select_related = ("employee",)
    ordering = ("email",)
    fields = (
        "email",
        "employee",
        "password_summary",
        "must_change_password",
        "is_active",
        "is_staff",
        "is_superuser",
        "last_login",
        "date_joined",
    )
    readonly_fields = ("password_summary",)

    @admin.display(description="Password")
    def password_summary(self, obj):
        """Algorithm and parameters only; salt and hash are masked, never shown in full."""
        try:
            hasher = identify_hasher(obj.password)
        except ValueError:
            return "No usable password"
        return format_html_join(", ", "{}: {}", hasher.safe_summary(obj.password).items())


class InvitationStatus(admin.SimpleListFilter):
    title, parameter_name = "status", "state"

    def lookups(self, request, model_admin):
        return [(s, s) for s in (links.PENDING, links.USED, links.EXPIRED, links.REVOKED)]

    def queryset(self, request, queryset):
        ended = {links.USED: "used_at", links.EXPIRED: "expired_at", links.REVOKED: "revoked_at"}
        if self.value() in ended:
            return queryset.filter(**{f"{ended[self.value()]}__isnull": False})
        if self.value() == links.PENDING:
            return queryset.filter(**{f"{name}__isnull": True for name in ended.values()})
        return queryset


@admin.register(Invitation)
class InvitationAdmin(ViewOnlyAdmin):
    """Every invitation HR sent and what became of it (Change 16, D-198). The list never shows
    a link: it exists only in the email. Send again and Revoke go through the service."""

    list_display = ("employee", "email", "status", "created_at", "expires_at", "used_at", "mail")
    list_filter = (InvitationStatus, "created_at", ("created_by", RelatedOnlyFieldListFilter))
    search_fields = ("email", "employee__employee_code", "employee__last_name")
    list_select_related = ("employee",)
    ordering = ("-created_at", "-pk")
    exclude = ("token_hash", "kind")
    actions = ("send_again", "revoke")

    @admin.display(description="Status")
    def status(self, link):
        return links.status_of(link)

    @admin.display(description="Email")
    def mail(self, link):
        return "failed — send again" if invitations.mail_failure(link) else "sent"

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        links.close_stale(timezone.now())  # so expired ones show, and are audited, as expired
        return super().changelist_view(request, extra_context)

    @admin.action(description="Send a new invitation (the old link stops working)")
    def send_again(self, request, queryset):
        people = Employee.objects.filter(pk__in=queryset.values("employee_id"))
        admin.site.get_model_admin(Employee).send_invitation(request, people)

    @admin.action(description="Revoke selected invitations")
    def revoke(self, request, queryset):
        now = timezone.now()
        count = sum(invitations.revoke(request.user.employee, link, now=now) for link in queryset)
        self.message_user(
            request,
            f"Revoked {count} invitation(s)." if count else "None of them was still pending.",
            messages.SUCCESS if count else messages.WARNING,
        )
