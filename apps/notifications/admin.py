from django.contrib import admin, messages
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone

from apps.directory.admin_base import ViewOnlyAdmin
from apps.notifications.models import EmailLog
from apps.notifications.services import messages as emails
from apps.notifications.services import previews, reminders
from apps.notifications.services.send import ALREADY_SENT, FAILED, SENT, SKIPPED
from apps.notifications.services.switch import enabled


@admin.register(EmailLog)
class EmailLogAdmin(ViewOnlyAdmin):
    """Always read-only: every email the app sent, skipped or failed to send (D-175).

    Two extra pages: "Send reminders now" (the same service and once-per-week rule as the
    command, audited) and a preview of every email with made-up names.
    """

    list_display = ("created_at", "kind", "recipient", "subject", "status", "error", "sent_at")
    list_filter = ("kind", "status", "created_at")
    search_fields = ("recipient", "subject", "employee__employee_code")
    list_select_related = ("employee",)
    date_hierarchy = "created_at"
    ordering = ("-created_at", "-pk")

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path(
                "send-reminders/",
                view(self.send_reminders_view),
                name="notifications_emaillog_send_reminders",
            ),
            path("preview/", view(self.preview_view), name="notifications_emaillog_preview"),
            *super().get_urls(),
        ]

    def page(self, request, template, title, **context):
        return TemplateResponse(
            request,
            f"admin/notifications/emaillog/{template}",
            {**self.admin_site.each_context(request), "opts": self.opts, "title": title, **context},
        )

    def send_reminders_view(self, request):
        """GET: who would get this week's reminder (a dry run). POST: send it."""
        if request.method == "POST":
            run = reminders.send_reminders(timezone.now(), actor=request.user.employee)
            if run.off:
                self.message_user(
                    request,
                    "Notifications are off: set NOTIFICATIONS_ENABLED=True in .env and restart "
                    "the app. Nothing was sent.",
                    messages.ERROR,
                )
            else:
                self.message_user(
                    request,
                    f"Reminders for the week of {run.week_start:%b %-d}: {run.count(SENT)} sent, "
                    f"{run.count(SKIPPED)} skipped, {run.count(FAILED)} failed, "
                    f"{run.count(ALREADY_SENT)} already sent.",
                    messages.WARNING if run.count(FAILED) else messages.SUCCESS,
                )
            return redirect("admin:notifications_emaillog_changelist")
        run = reminders.send_reminders(timezone.now(), dry_run=True)
        return self.page(
            request,
            "send_reminders.html",
            "Send reminders now",
            run=run,
            week=emails.week_range(run.week_start),
            sendable=run.count(reminders.WOULD_SEND),
            enabled=enabled(),
        )

    def preview_view(self, request):
        kinds = EmailLog.Kind
        kind = request.GET.get("kind", kinds.REMINDER)
        if kind not in kinds.values:
            kind = kinds.REMINDER
        subject, text, html = previews.preview(kind)
        return self.page(
            request,
            "preview.html",
            "Preview emails",
            kinds=kinds.choices,
            kind=kind,
            subject=subject,
            text=text,
            html=html,
        )

    def changelist_view(self, request, extra_context=None):
        extra = {
            "send_reminders_url": reverse("admin:notifications_emaillog_send_reminders"),
            "preview_url": reverse("admin:notifications_emaillog_preview"),
        }
        return super().changelist_view(request, {**extra, **(extra_context or {})})
