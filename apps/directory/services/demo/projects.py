"""The seeder's projects and their tasks (D-154; company codes, Change 20, D-217; a task an
employee added, Change 21, D-224)."""

from datetime import datetime, time, timedelta

from apps.audit.models import AuditLog
from apps.audit.services.log import build
from apps.directory.services.demo.constants import (
    ADDED_PROJECT,
    ADDED_TASK,
    PROJECT_TASKS,
    PROJECTS,
    SYSTEM_ACTOR,
    TEAM_TASKS,
)
from apps.projects.models import Project, Task
from apps.projects.services.codes import audit_id
from apps.timesheets.models import TimeEntry


class ProjectsMixin:
    """Part of _Seeder (__init__.py); uses its attributes (self.rng, self.audit, …)."""

    def _projects(self):
        """The projects with the company's made-up codes, each with its allowed tasks (the 9
        default tasks come from migration timesheets/0007, D-148, D-154)."""
        projects = []
        for code, name, active in PROJECTS:
            projects.append(Project.objects.create(code=code, name=name, active=active))
        self.tasks = {t.code: t for t in Task.objects.all()}
        for project in projects:
            codes = PROJECT_TASKS[project.code]
            project.tasks.set([self.tasks[c] for c in codes])
            self.audit.append(
                build(
                    AuditLog.Action.CREATE,
                    "Project",
                    project.code,
                    system_actor=SYSTEM_ACTOR,
                    after={
                        "code": project.code,
                        "name": project.name,
                        "active": project.active,
                        "tasks": list(codes),
                    },
                )
            )
        return {p.code: p for p in projects}

    def _task_for(self, project, team):
        """A task the team usually books to and the project allows (D-154)."""
        allowed = PROJECT_TASKS[project.code]
        usual = [c for c in TEAM_TASKS[team] if c in allowed] or list(allowed)
        return self.tasks[self.rng.choice(usual)]

    def _book_tasks(self, week):
        for entry in week.entries:
            if entry.category == TimeEntry.Category.PROJECT:
                entry.task = self._task_for(entry.project, week.employee.team.name)

    def _added_project(self, weeks):
        """An Operations analyst (not the one whose week the manager edits) added a project
        from their week as "Other" — Code pending, the standard task list — and booked the
        first day of project work of the last finished week to it (D-218). It waits in
        Projects to review (D-219); no random choice, so the rest of the demo is unchanged."""
        week_start = self.last_completed + timedelta(weeks=1)
        project_work = TimeEntry.Category.PROJECT
        week = next(
            (
                w
                for w in weeks
                if w.employee.team.name == "Operations"
                and w.employee.employee_code != self.edited_code
                and w.week_start == week_start
                and any(e.category == project_work for e in w.entries)
            ),
            None,
        )
        if week is None:
            return None
        day = min(e.work_date for e in week.entries if e.category == project_work)
        added_at = datetime.combine(day, time(8, 30), tzinfo=self.tz)
        name, description = ADDED_PROJECT
        project = Project.objects.create(
            name=name, description=description, added_by=week.employee, added_at=added_at
        )
        project.tasks.set([t for t in self.tasks.values() if t.active and t.standard])
        for entry in week.entries:
            if entry.category == project_work and entry.work_date == day:
                entry.project = project
        self.audit.append(
            build(
                AuditLog.Action.CREATE,
                "Project",
                audit_id(project),
                actor=week.employee,
                at=added_at,
                after={
                    "id": project.pk,
                    "code": None,
                    "name": project.name,
                    "description": project.description,
                    "added_by": week.employee.employee_code,
                    "where": "own week",
                    "tasks": sorted(audit_id(t) for t in project.tasks.all()),
                },
            )
        )
        return project

    def _added_task(self, weeks):
        """A Data analyst added a task on a project from their week as "Other" — Code pending,
        allowed on that project only — and booked the last day of project work of the last
        finished week on that project to it (D-224). It waits in Tasks to review (D-225); no
        random choice, so the rest of the demo is unchanged."""
        week_start = self.last_completed + timedelta(weeks=1)
        project_work = TimeEntry.Category.PROJECT
        week = next(
            (
                w
                for w in weeks
                if w.employee.team.name == "Data"
                and w.week_start == week_start
                and any(e.category == project_work and e.project.code for e in w.entries)
            ),
            None,
        )
        if week is None:
            return None
        booked = [e for e in week.entries if e.category == project_work and e.project.code]
        day = max(e.work_date for e in booked)
        project = next(e.project for e in booked if e.work_date == day)
        added_at = datetime.combine(day, time(8, 45), tzinfo=self.tz)
        name, description = ADDED_TASK
        last = max((t.sort_order for t in self.tasks.values()), default=0)
        task = Task.objects.create(
            name=name,
            description=description,
            sort_order=last + 10,
            standard=False,
            added_by=week.employee,
            added_at=added_at,
            added_on=project,
        )
        project.tasks.add(task)
        for entry in booked:
            if entry.work_date == day and entry.project == project:
                entry.task = task
        self.audit.append(
            build(
                AuditLog.Action.CREATE,
                "Task",
                audit_id(task),
                actor=week.employee,
                at=added_at,
                after={
                    "id": task.pk,
                    "code": None,
                    "name": task.name,
                    "description": task.description,
                    "project": audit_id(project),
                    "project_id": project.pk,
                    "added_by": week.employee.employee_code,
                    "where": "own week",
                },
            )
        )
        return task
