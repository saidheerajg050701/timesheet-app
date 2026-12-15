"""Admin for projects and tasks (D-148, D-149, D-168, D-217, D-219, D-223, D-225): audited,
never deleted. Moved from timesheets in Refactor R2 (D-174); the pages now live under Admin →
Projects."""

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.utils.formats import date_format

from apps.directory.admin_base import AuditedAdmin
from apps.directory.services.permissions import can_review_projects, ensure
from apps.projects.models import CODE_PENDING, Project, Task
from apps.projects.services import merge, review
from apps.projects.services.codes import TASKS, code_problem, normalize
from apps.projects.services.project_admin import save_project, save_task, set_project_tasks
from apps.projects.services.tasks import standard_tasks

OPEN_WEEKS_NOTE = "open weeks must choose another task when they are saved again."


def saved_entries(count):
    return f"{count} saved {'entry' if count == 1 else 'entries'}"


class TaskForm(forms.ModelForm):
    """The code is the company's (D-223): stored as codes.normalize writes it, refused next to
    the field when it doesn't fit TASK_CODE_FORMAT or another task has it (codes.TASKS); a task
    may keep the code it has. Empty = Code pending (D-226)."""

    def clean_code(self):
        code = normalize(self.cleaned_data.get("code"))
        if problem := TASKS.code_problem(code, item=self.instance):
            raise ValidationError(problem)
        return code or None


class CodePendingFilter(admin.SimpleListFilter):
    title = "code"
    parameter_name = "code"

    def lookups(self, request, model_admin):
        return [("pending", CODE_PENDING), ("set", "Code set")]

    def queryset(self, request, queryset):
        if self.value() == "pending":
            return queryset.filter(code__isnull=True)
        if self.value() == "set":
            return queryset.filter(code__isnull=False)
        return queryset


def added_and_reviewed(item, where=""):
    """ "Added by … on …; reviewed by …; merged into …." for a project's or a task's page."""
    parts = []
    if item.added_by:
        parts.append(f"Added by {item.added_by} on {date_format(item.added_at)}{where}")
    else:
        parts.append("Added by HR (Admin or a file)")
    if item.reviewed_by:
        parts.append(f"reviewed by {item.reviewed_by} on {date_format(item.reviewed_at)}")
    if item.merged_into:
        parts.append(f"merged into {item.merged_into}")
    return "; ".join(parts) + "."


@admin.register(Task)
class TaskAdmin(AuditedAdmin):
    """Add and edit (audited, D-148); retire a task by clearing Active, never delete. The code
    is the company's: typed here, checked and unique, and HR may correct it (D-223); empty =
    Code pending. "Standard": every new project starts with it. Tasks to review, Mark reviewed,
    Make available on all projects and Merge are HR's review (D-225)."""

    form = TaskForm
    list_display = ("code_shown", "name", "active", "standard", "added_by", "reviewed_at")
    list_filter = ("active", "standard", CodePendingFilter)
    search_fields = ("code", "name")
    ordering = Task.BY_ORDER
    save_service = staticmethod(save_task)
    fields = ("code", "name", "description", "active", "standard", "sort_order")

    @admin.display(description="Code", ordering="code")
    def code_shown(self, task):
        return task.code_label

    def get_fields(self, request, obj=None):
        return (*self.fields, "history", "usage") if obj else self.fields

    def get_readonly_fields(self, request, obj=None):
        return ("history", "usage") if obj else ()

    @admin.display(description="Used by")
    def usage(self, task):
        return f"{saved_entries(task.entries.count())} (history keeps this task)"

    @admin.display(description="Added and reviewed")
    def history(self, task):
        where = f", on {task.added_on.reference}" if task.added_on else ""
        return added_and_reviewed(task, where)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "code":
            field.help_text = (
                f"The company's code for this task; it {settings.TASK_CODE_FORMAT}. Capitals and "
                "spaces don't matter. Leave it empty while you don't know it: the task shows "
                f'"{CODE_PENDING}". Changing it keeps every entry of the task.'
            )
        return field

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        used = obj.entries.count()
        if change and "active" in form.changed_data and not obj.active and used:
            note = f"{obj.reference} is used by {saved_entries(used)}; {OPEN_WEEKS_NOTE}"
            messages.info(request, note)

    def changelist_view(self, request, extra_context=None):
        extra = {"to_review": review.tasks_waiting().count(), **(extra_context or {})}
        return super().changelist_view(request, extra_context=extra)

    # --- HR's review (D-225) ----------------------------------------------------------------

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("review/", view(self.review_view), name="projects_task_review"),
            path("<int:pk>/reviewed/", view(self.reviewed_view), name="projects_task_reviewed"),
            path(
                "<int:pk>/everywhere/", view(self.everywhere_view), name="projects_task_everywhere"
            ),
            path("<int:pk>/merge/", view(self.merge_view), name="projects_task_merge"),
            *super().get_urls(),
        ]

    def page(self, request, template, title, **context):
        ensure(can_review_projects(request.user.employee))
        return TemplateResponse(
            request,
            f"admin/projects/task/{template}",
            {**self.admin_site.each_context(request), "opts": self.opts, "title": title, **context},
        )

    def review_view(self, request):
        """Tasks added from a week grid and not yet reviewed, and every Code pending one."""
        return self.page(request, "review.html", "Tasks to review", rows=review.tasks_to_review())

    def reviewed_view(self, request, pk):
        ensure(can_review_projects(request.user.employee))
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        task = get_object_or_404(Task, pk=pk)
        review.mark_reviewed(request.user.employee, task)
        self.message_user(request, f"{task} is marked reviewed.", messages.SUCCESS)
        return redirect("admin:projects_task_review")

    def everywhere_view(self, request, pk):
        """Make available on all projects (D-225): what it adds, then confirm."""
        ensure(can_review_projects(request.user.employee))
        task = get_object_or_404(Task, pk=pk)
        problem = review.everywhere_problem(task)
        if request.method == "POST" and not problem:
            try:
                added = review.make_available_everywhere(request.user.employee, task)
            except ValidationError as exc:
                problem = " ".join(exc.messages)
            else:
                count = f"{len(added)} more project{'' if len(added) == 1 else 's'}"
                note = f"{task} is now on every project ({count}) and on the standard task list."
                self.message_user(request, note, messages.SUCCESS)
                return redirect("admin:projects_task_review")
        return self.page(
            request,
            "everywhere.html",
            f"Make {task} available on all projects",
            task=task,
            problem=problem,
            projects=review.projects_without(task),
        )

    def merge_view(self, request, pk):
        """Choose the task to merge into, see what moves, then merge (D-225)."""
        ensure(can_review_projects(request.user.employee))
        source = get_object_or_404(Task, pk=pk)
        chosen = (request.POST.get("into") or request.GET.get("into") or "").strip()
        target = Task.objects.filter(pk=chosen).first() if chosen.isdigit() else None
        problem = ""
        if source.merged_into_id:
            problem = merge.task_merge_problem(source, source.merged_into)
        elif chosen:
            problem = merge.task_merge_problem(source, target)
        if request.method == "POST" and target is not None and not problem:
            try:
                done = merge.merge_task(request.user.employee, source, target)
            except ValidationError as exc:
                problem = " ".join(exc.messages)
            else:
                moved = saved_entries(done.entries)
                note = f'"{source.name}" is merged into {target}: {moved} moved.'
                self.message_user(request, note, messages.SUCCESS)
                return redirect("admin:projects_task_review")
        targets = Task.objects.filter(active=True, merged_into__isnull=True).exclude(pk=pk)
        return self.page(
            request,
            "merge.html",
            f"Merge {source}",
            source=source,
            targets=targets.order_by(*Task.BY_ORDER),
            chosen=chosen,
            problem=problem,
            plan=merge.task_plan(source, target) if target is not None and not problem else None,
        )


class ProjectForm(forms.ModelForm):
    """The code is the company's (D-217): stored as codes.normalize writes it, refused next to
    the field when it doesn't fit the format or another project has it (codes.code_problem);
    a project may keep the code it has. Empty = Code pending."""

    def clean_code(self):
        code = normalize(self.cleaned_data.get("code"))
        if problem := code_problem(code, project=self.instance):
            raise ValidationError(problem)
        return code or None


@admin.register(Project)
class ProjectAdmin(AuditedAdmin):
    """Add and edit (audited, D-88); retire a project by clearing Active, never delete.
    "Allowed tasks" is ticked here; a new project starts with the standard tasks (D-149, D-223).
    The
    code is the company's: typed here, checked and unique (D-217); empty = Code pending. Projects
    to review, Mark reviewed and Merge are HR's review (D-219)."""

    form = ProjectForm
    list_display = ("code_shown", "name", "active", "added_by", "reviewed_at")
    list_filter = ("active", CodePendingFilter)
    search_fields = ("code", "name")
    ordering = Project.BY_CODE
    save_service = staticmethod(save_project)
    fields = ("code", "name", "description", "active", "budget", "costs_from", "tasks")

    @admin.display(description="Code", ordering="code")
    def code_shown(self, project):
        return project.code_label

    def get_fields(self, request, obj=None):
        return (*self.fields, "history") if obj else self.fields

    def get_readonly_fields(self, request, obj=None):
        return ("history",) if obj else ()

    @admin.display(description="Added and reviewed")
    def history(self, project):
        return added_and_reviewed(project)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "code":
            field.help_text = (
                f"The company's code for this project; it {settings.PROJECT_CODE_FORMAT}. Capitals "
                "and spaces don't matter. Leave it empty while you don't know it: the project "
                f'shows "{CODE_PENDING}".'
            )
        return field

    def render_change_form(self, request, context, add=False, **kwargs):
        if add:
            context["subtitle"] = (
                "Type the company's code. Leave it empty if you don't know it yet; the project "
                f'shows "{CODE_PENDING}" until you set it.'
            )
        return super().render_change_form(request, context, add=add, **kwargs)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "tasks":
            kwargs.update(widget=forms.CheckboxSelectMultiple, label="Allowed tasks")
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        return {"tasks": list(standard_tasks()), **super().get_changeform_initial_data(request)}

    def save_related(self, request, form, formsets, change):
        """The task list goes through the audited service instead of form.save_m2m()."""
        project = form.instance
        in_use = set_project_tasks(request.user.employee, project, form.cleaned_data["tasks"])
        for task, count in in_use.items():
            used = f"{saved_entries(count)} of {project.reference}"
            note = f"{task.reference} is used by {used}; {OPEN_WEEKS_NOTE}"
            messages.info(request, note)
        for formset in formsets:
            self.save_formset(request, form, formset, change=change)

    def changelist_view(self, request, extra_context=None):
        extra = {"to_review": review.waiting().count(), **(extra_context or {})}
        return super().changelist_view(request, extra_context=extra)

    # --- HR's review (D-219) ----------------------------------------------------------------

    def get_urls(self):
        view = self.admin_site.admin_view
        return [
            path("review/", view(self.review_view), name="projects_project_review"),
            path("<int:pk>/reviewed/", view(self.reviewed_view), name="projects_project_reviewed"),
            path("<int:pk>/merge/", view(self.merge_view), name="projects_project_merge"),
            *super().get_urls(),
        ]

    def page(self, request, template, title, **context):
        ensure(can_review_projects(request.user.employee))
        return TemplateResponse(
            request,
            f"admin/projects/project/{template}",
            {**self.admin_site.each_context(request), "opts": self.opts, "title": title, **context},
        )

    def review_view(self, request):
        """Projects added from a week grid and not yet reviewed, and every Code pending one."""
        return self.page(
            request, "review.html", "Projects to review", rows=review.projects_to_review()
        )

    def reviewed_view(self, request, pk):
        ensure(can_review_projects(request.user.employee))
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        project = get_object_or_404(Project, pk=pk)
        review.mark_reviewed(request.user.employee, project)
        self.message_user(request, f"{project} is marked reviewed.", messages.SUCCESS)
        return redirect("admin:projects_project_review")

    def merge_view(self, request, pk):
        """Choose the project to merge into, see what moves, then merge (D-219)."""
        ensure(can_review_projects(request.user.employee))
        source = get_object_or_404(Project, pk=pk)
        chosen = (request.POST.get("into") or request.GET.get("into") or "").strip()
        target = Project.objects.filter(pk=chosen).first() if chosen.isdigit() else None
        problem = ""
        if source.merged_into_id:
            problem = merge.merge_problem(source, source.merged_into)
        elif chosen:
            problem = merge.merge_problem(source, target)
        if request.method == "POST" and target is not None and not problem:
            try:
                done = merge.merge(request.user.employee, source, target)
            except ValidationError as exc:
                problem = " ".join(exc.messages)
            else:
                moved = saved_entries(done.entries)
                note = f'"{source.name}" is merged into {target}: {moved} moved.'
                self.message_user(request, note, messages.SUCCESS)
                return redirect("admin:projects_project_review")
        targets = Project.objects.filter(active=True, merged_into__isnull=True).exclude(pk=pk)
        return self.page(
            request,
            "merge.html",
            f"Merge {source}",
            source=source,
            targets=targets.order_by(*Project.BY_CODE),
            chosen=chosen,
            problem=problem,
            plan=merge.plan(source, target) if target is not None and not problem else None,
        )
