"""A missing task, added while entering a timesheet — or an existing task used on the project
(Change 21, D-224)."""

import re
from datetime import date, timedelta

import time_machine
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.services.permissions import can_add_task
from apps.notifications.models import EmailLog
from apps.notifications.services import messages
from apps.notifications.services.send import ALREADY_SENT, deliver
from apps.projects.models import Task
from apps.projects.services.added_tasks import similar_tasks
from apps.timesheets.models import TimeEntry
from apps.timesheets.services.changes import raise_request
from tests.factories import EmployeeFactory, ProjectFactory, UserFactory, task
from tests.forms import form, work

WEEK = date(2026, 10, 18)  # the open week at fixed_now
MONDAY = WEEK + timedelta(days=1)
OPTIONS = reverse("task_options")
ADD = reverse("task_add")


def options(client, project, text=""):
    return client.get(OPTIONS, {"project": project.pk, "q": text}).content.decode()


def add(client, project, **data):
    return client.post(ADD, {"where": "own", "project": project.pk, **data})


def added(response):
    """The task a successful add (or use) picked — the answer search_box.js reads."""
    found = re.search(r'data-role="task-added" data-value="(\d+)"', response.content.decode())
    return Task.objects.get(pk=found[1]) if found else None


def listed(html):
    """The tasks the box lists, as shown: ["DEV Development", …]."""
    return [
        re.sub(r"<[^>]+>", "", option).strip()
        for option in re.findall(r'data-label="[^"]*">(.*?)</div>', html)
    ]


def test_the_task_box_list(org, project, login_as, settings, fixed_now):
    """T-468: in every week grid the task box lists the chosen project's allowed, active tasks
    in list order, found by code or name, then "Not in the list?": "Use <task> on this project"
    when the typed code is an active task the project doesn't allow, "Add task with code X" when
    the typed text is a valid code nobody has, and "Other – task not in the list" always; with
    the daily limit reached, a note instead of adding (Use is still offered); a closed or merged
    project, or none, gets no list (D-224)."""
    client = login_as(org.dev1)
    everything = options(client, project)
    assert listed(everything)[:3] == ["PLN Planning &amp; Analysis", "DES Design &amp; "
                                      "Architecture", "DEV Development"]  # fmt: skip
    assert len(listed(everything)) == 9 and "Tasks of I-001" in everything
    assert 'data-value="add-other"' in everything and "Other – task not in the list" in everything
    assert 'data-add="code"' not in everything
    assert f'"{project.pk}": [["{task("PLN").pk}"' in everything  # the page's task choices
    assert listed(options(client, project, "dev")) == ["DEV Development",
                                                      "REL Release &amp; DevOps"]  # fmt: skip
    assert listed(options(client, project, "TESTING")) == ["TST Testing &amp; QA"]
    assert 'data-add="allow"' not in options(client, project, "dev")  # allowed already

    nothing = options(client, project, " d m ")
    assert "No matching task" in nothing and 'data-add="code" data-code="DM"' in nothing
    assert "Add task with code <strong>DM</strong>" in nothing
    assert 'data-value="add-other"' in nothing
    project.tasks.remove(task("SEC"))
    sec = options(client, project, "sec")
    assert f'data-add="allow" data-task="{task("SEC").pk}"' in sec
    assert "Use <strong>SEC Security &amp; Compliance</strong> on this project" in sec
    assert 'data-add="code"' not in sec and listed(sec) == []
    Task.objects.filter(code="DOC").update(active=False)
    project.tasks.remove(task("DOC"))
    assert 'data-add="allow"' not in options(client, project, "doc")  # closed: not offered

    for name, where in (("timesheet_week", "own"),):
        page = client.get(reverse(name, args=[WEEK])).content.decode()
        assert f'data-task-add-url="{ADD}?where={where}"' in page
        assert f'data-search-url="{OPTIONS}"' in page and 'id="add-row-task"' in page
    change = raise_request(org.dev1, WEEK - timedelta(weeks=1), "Wrong", now=fixed_now)
    manager = login_as(org.manager)
    edit = manager.get(reverse("request_edit", args=[change.pk])).content.decode()
    assert f'data-task-add-url="{ADD}?where=edit"' in edit  # Edit directly (and Approvals edit)

    settings.TASK_ADDS_PER_DAY = 1
    Task.objects.create(name="Earlier", added_by=org.dev1, added_at=fixed_now, standard=False)
    limited = options(login_as(org.dev1), project, "sec")
    assert 'data-role="add-limit"' in limited and "You have added 1 task today" in limited
    assert 'data-add="other"' not in limited and 'data-add="allow"' in limited

    closed = ProjectFactory(code="I-3592", active=False)
    merged = ProjectFactory(code="I-3593", merged_into=project)
    for other in (closed, merged):
        answer = login_as(org.dev1).get(OPTIONS, {"project": other.pk})
        assert (answer.status_code, answer.content) == (400, b"Choose an active project first.")
    assert login_as(org.dev1).get(OPTIONS).status_code == 400


def test_add_a_task_by_code_or_as_other(org, project, login_as, fixed_now):
    """T-469: "Add task with code X" asks for a name and an optional description; the new task
    is active at once with the code as typed (capitals, no spaces), allowed on THAT project
    only — so colleagues booking it see it — not on the standard list, last in the lists; it
    records who added it, when and on which project, and is audited; the employee books a row
    to it and saves the week. "Other" adds a task with Code pending. A manager may add one from
    Edit directly (D-224, D-223)."""
    client = login_as(org.dev1)
    form_page = client.get(ADD, {"project": project.pk, "code": " d m", "where": "own",
                                 "combo": "add-row-task"})  # fmt: skip
    html = form_page.content.decode()
    assert form_page.status_code == 200 and "New task with code <strong>DM</strong>" in html
    assert 'id="add-row-task-add-name"' in html and 'maxlength="80"' in html
    assert 'name="' not in html and ">Add task</button>" in html  # never posted with the week
    response = add(client, project, code="d m ", name="  Data   migration ",
                   description="Old records into the new system.")  # fmt: skip
    new = added(response)
    assert (new.code, new.name) == ("DM", "Data migration")
    assert new.description == "Old records into the new system."
    assert new.active and not new.standard and new.reviewed_at is None
    assert (new.added_by, new.added_at, new.added_on) == (org.dev1, fixed_now, project)
    assert list(Task.objects.all())[-1] == new  # last in every list
    assert list(new.projects.all()) == [project]
    other = ProjectFactory(code="I-002", name="Mobile App")
    assert new not in other.tasks.all()  # nor on projects added later
    html = response.content.decode()
    assert 'data-label="DM Data migration"' in html
    assert 'data-status="Task added: DM Data migration. HR will review it."' in html
    assert f'["{new.pk}", "DM Data migration"]' in html  # the page's task choices learn it
    row = AuditLog.objects.get(entity_type="Task", action="CREATE")
    assert (row.entity_id, row.actor) == ("DM", org.dev1)
    assert row.after == {
        "id": new.pk,
        "code": "DM",
        "name": "Data migration",
        "description": "Old records into the new system.",
        "project": "I-001",
        "project_id": project.pk,
        "added_by": "DEV1",
        "where": "own week",
    }
    colleague = login_as(org.dev2)
    assert "DM Data migration" in listed(options(colleague, project, "migration"))
    assert listed(options(colleague, other, "migration")) == []

    client = login_as(org.dev1)
    picked = {"category": "PROJECT", "project": project.pk, "task": new.pk}
    row_html = client.get(reverse("timesheet_row", args=[WEEK]), picked)
    assert row_html.status_code == 200
    saved = client.post(reverse("timesheet_week", args=[WEEK]),
                        form(work(MONDAY, "09:00", "12:00", project, task="DM")))  # fmt: skip
    assert saved.status_code == 302
    assert TimeEntry.objects.get(timesheet__employee=org.dev1).task == new

    pending = added(add(client, project, name="Office move"))
    assert pending.code is None and str(pending) == "Office move (Code pending)"
    assert AuditLog.objects.get(entity_id=f"pending #{pending.pk}").after["code"] is None

    raise_request(org.dev1, WEEK - timedelta(weeks=1), "Wrong", now=fixed_now)
    manager = login_as(org.manager)
    by_manager = added(manager.post(ADD, {"where": "edit", "project": project.pk,
                                          "name": "Fair stand"}))  # fmt: skip
    assert (by_manager.added_by, by_manager.added_on) == (org.manager, project)
    assert AuditLog.objects.get(entity_id=f"pending #{by_manager.pk}").after["where"] == (
        "Edit directly"
    )


def test_what_is_refused(org, project, login_as, client, settings, fixed_now):
    """T-470: refused, nothing added: a code that a task has, however written (the answer
    offers that task instead — or says it is closed); a code that doesn't fit the format; no
    name, a name over 80 or a description over 500 characters; over the daily limit when one is
    set (per person and day in the company's time zone; 0 or empty = no limit); a closed,
    merged or missing project; using a closed task; without a login; any method but GET and
    POST; and nobody inactive may add (D-224)."""
    dev1 = login_as(org.dev1)
    count = Task.objects.count()
    same = add(dev1, project, code=" d e v", name="Dev again").content.decode()
    assert "<strong>DEV</strong> is already the code of" in same
    assert f'data-add-action="use" data-value="{task("DEV").pk}"' in same
    project.tasks.remove(task("SEC"))
    elsewhere = add(dev1, project, code="sec", name="Security").content.decode()
    assert f'data-add-action="allow" data-value="{task("SEC").pk}"' in elsewhere
    assert "on this project</button>" in elsewhere
    assert dev1.get(ADD, {"project": project.pk, "code": "dev"}).content.decode() == (
        'DEV is already the code of "Development".'
    )
    Task.objects.filter(code="DOC").update(active=False)
    closed = add(dev1, project, code="DOC", name="Docs").content.decode()
    assert "It is closed: ask HR to open it again." in closed and "data-add-action" not in closed
    for data, problem in (
        ({"code": "D-1", "name": "X"}, '"D-1" is not a task code'),
        ({"name": "   "}, "Type the task's name."),
        ({"name": "n" * 81}, "The name is too long: at most 80 characters."),
        ({"name": "Ok", "description": "d" * 501}, "The description is too long"),
    ):
        refused = add(dev1, project, **data)
        assert refused.status_code == 400 and problem in refused.content.decode(), data
    assert Task.objects.count() == count

    for n in range(3):  # no limit: the default
        assert added(add(dev1, project, name=f"Free {n}", confirmed="1"))
    settings.TASK_ADDS_PER_DAY = 4
    assert added(add(dev1, project, name="Fourth", confirmed="1"))
    over = add(dev1, project, name="Fifth", confirmed="1")
    assert over.status_code == 400
    assert over.content.decode().startswith("You have added 4 tasks today")
    assert dev1.get(ADD, {"project": project.pk}).status_code == 400
    assert added(add(login_as(org.dev2), project, name="Someone else's", confirmed="1"))
    with time_machine.travel(fixed_now + timedelta(hours=14), tick=False):  # 00:00 next day
        assert added(add(login_as(org.dev1), project, name="Next day", confirmed="1"))

    dev1 = login_as(org.dev1)
    for other in (ProjectFactory(active=False), ProjectFactory(merged_into=project)):
        refused = add(dev1, other, name="Somewhere", confirmed="1")
        assert (refused.status_code, refused.content) == (400, b"Choose an active project first.")
    assert dev1.post(ADD, {"name": "Nowhere", "confirmed": "1"}).status_code == 400
    shut = add(dev1, project, use=task("DOC").pk)
    assert (shut.status_code, shut.content.decode()) == (
        400,
        "That task is closed: ask HR to open it again.",
    )
    assert add(dev1, project, use="999999").status_code == 400

    client.logout()
    assert client.post(ADD, {"name": "Anonymous"}).url.startswith(reverse("login"))
    assert client.get(OPTIONS).url.startswith(reverse("login"))
    assert login_as(org.dev1).put(ADD).status_code == 405
    assert login_as(org.dev1).post(OPTIONS).status_code == 405
    assert not can_add_task(EmployeeFactory(status="INACTIVE"))
    names = ["Anonymous", "Fifth", "Somewhere", "Nowhere", "Dev again", "Docs", "Security"]
    assert not Task.objects.filter(name__in=names).exists()


def test_similar_tasks_come_first(org, project, login_as, fixed_now):
    """T-471: before adding, active tasks with a similar name are offered (the same rule as for
    projects): the same words in any order, one name inside the other, or nearly the same
    spelling — most alike first, never a closed or merged one; the person uses one — a task the
    project doesn't allow yet becomes allowed on it at once, audited on the project — or adds
    theirs anyway (D-224)."""
    Task.objects.create(code="OLD", name="Testing old", active=False)
    Task.objects.create(name="QA Testing 2", active=False, merged_into=task("TST"))
    assert similar_tasks("QA, testing") == [task("TST")]  # same words, any order
    assert similar_tasks("security") == [task("SEC")]  # inside the other name
    assert similar_tasks("Developmnt") == [task("DEV")]  # nearly the same spelling
    assert similar_tasks("Payroll") == similar_tasks("") == []

    client = login_as(org.dev1)
    answer = add(client, project, name="QA testing")
    html = answer.content.decode()
    assert answer.status_code == 200 and "These tasks look like yours" in html
    assert f'data-add-action="use" data-value="{task("TST").pk}"' in html
    assert 'data-add-action="add-anyway"' in html and not Task.objects.filter(name="QA testing")
    project.tasks.remove(task("SEC"))
    html = add(client, project, name="Security").content.decode()
    assert f'data-add-action="allow" data-value="{task("SEC").pk}"' in html

    used = add(client, project, use=task("SEC").pk)
    assert added(used) == task("SEC") and task("SEC") in project.tasks.all()
    assert 'data-status="SEC Security &amp; Compliance is now allowed on I-001."' in (
        used.content.decode()
    )
    row = AuditLog.objects.get(entity_type="Project", action="UPDATE")
    assert (row.entity_id, row.actor) == ("I-001", org.dev1)
    assert "SEC" not in row.before["tasks"] and "SEC" in row.after["tasks"]
    assert row.after == {
        **row.after,
        "task_allowed": "SEC",
        "task_id": task("SEC").pk,
        "project_id": project.pk,
        "added_by": "DEV1",
        "where": "own week",
    }
    assert added(add(client, project, use=task("SEC").pk)) == task("SEC")  # allowed: just picked
    assert AuditLog.objects.filter(entity_type="Project").count() == 1
    mine = added(add(client, project, name="QA testing", confirmed="1"))
    assert mine.name == "QA testing" and mine != task("TST")


def test_hr_hears_of_a_new_task(
    org, project, login_as, mail_on, settings, django_capture_on_commit_callbacks, fixed_now
):
    """T-472: every other active HR admin with a login gets "New task to review" — who added
    it, from which grid, the code or "Code pending", the name and description, the project, a
    link to Tasks to review — or "Task now allowed on <project>" when someone used an existing
    task there; never pay; built from the audit row after the commit, once; not at all with
    NOTIFY_HR_OF_NEW_TASKS off (D-224, D-175)."""
    UserFactory(employee=org.hr)
    UserFactory(employee=org.ceo)
    client = login_as(org.dev1)
    with django_capture_on_commit_callbacks(execute=True):
        add(client, project, code="DM", name="Data migration", description="Old records.")
    assert sorted(m.to[0] for m in mail_on) == sorted([org.ceo.email, org.hr.email])
    email = mail_on[0]
    assert email.subject == "New task to review: Data migration"
    assert "John Kim (DEV1) added a task" in email.body and "(own week)" in email.body
    assert "DM Data migration" in email.body and "Old records." in email.body
    assert "It is allowed on I-001 Customer Portal" in email.body
    assert "/admin/projects/task/review/" in email.body
    assert "$" not in email.body and "salary" not in email.body.lower()
    row = AuditLog.objects.get(entity_type="Task", action="CREATE")
    for again in messages.task_added_emails(row.pk):
        assert deliver(again) == ALREADY_SENT
    assert EmailLog.objects.filter(kind="TASK_ADDED").count() == 2

    with django_capture_on_commit_callbacks(execute=True):
        add(client, project, name="Office move")
    assert "Code pending Office move" in mail_on[-1].body
    project.tasks.remove(task("SEC"))
    with django_capture_on_commit_callbacks(execute=True):
        add(client, project, use=task("SEC").pk)
    assert mail_on[-1].subject == (
        "Task now allowed on I-001 Customer Portal: Security & Compliance"
    )
    assert "allowed an existing task on I-001 Customer Portal" in mail_on[-1].body
    assert "SEC Security & Compliance" in mail_on[-1].body
    settings.NOTIFY_HR_OF_NEW_TASKS = False
    with django_capture_on_commit_callbacks(execute=True):
        add(client, project, name="Quiet one", confirmed="1")
    assert len(mail_on) == 6 and Task.objects.filter(name="Quiet one").exists()
    settings.NOTIFY_HR_OF_NEW_TASKS = True
    with django_capture_on_commit_callbacks(execute=True):
        add(login_as(org.hr), project, name="HR's own", confirmed="1")
    assert [m.to for m in mail_on[6:]] == [[org.ceo.email]]  # not to who added it
