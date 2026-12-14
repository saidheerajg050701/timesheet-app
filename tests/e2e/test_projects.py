"""Browser tests: adding a missing project from the week grid, and HR's review (Change 20,
D-218, D-219)."""

from datetime import timedelta

from playwright.sync_api import expect

from apps.projects.models import Project
from apps.timesheets.models import TimeEntry
from tests.e2e.conftest import E2E, THIS_WEEK
from tests.e2e.helpers import (
    MONDAY,
    PORTAL,
    add_row,
    cell,
    forget_toasts,
    menu_item,
    open_cell,
    status_of,
    week_url,
)
from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory

pytestmark = E2E
OTHER = "Other – project not in the list"


def test_add_a_project_by_its_code(e2e_org, open_as):
    """T-462: E2E an employee types a code nobody has in "+ Add row", chooses "Add project with
    code I-7781", names it and adds it: it is chosen with its tasks, the row is added and the
    week saved; next time, "Other" with a similar name offers that project, and Use picks it
    (D-218)."""
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    page.get_by_role("button", name="+ Add row").click()
    panel = page.locator("dialog[open]")
    panel.get_by_label("Category").select_option(label="Project work")
    box = panel.get_by_role("combobox", name="Project")
    box.fill("i-7781")
    listbox = panel.get_by_role("listbox")
    expect(listbox.get_by_role("option")).to_have_text(["Add project with code I-7781", OTHER])
    expect(panel.locator("[data-role=project-count]")).to_have_text(
        "No matching project, or add one"
    )
    listbox.get_by_role("option", name="Add project with code I-7781").click()
    expect(panel.get_by_text("New project with code I-7781")).to_be_visible()
    panel.get_by_label("Project name").fill("Warehouse audit")
    panel.get_by_label("Description (optional)").fill("Yearly stock count.")
    panel.get_by_role("button", name="Add project").click()
    expect(box).to_have_value("I-7781 Warehouse audit")
    expect(panel.locator("[data-role=project-count]")).to_contain_text("HR will review it")
    panel.get_by_label("Task").select_option(label="DEV Development")
    panel.get_by_role("button", name="Add row", exact=True).click()
    row = "I-7781 Warehouse audit · DEV Development"
    entry = open_cell(page, row, MONDAY)
    entry.get_by_label("Start").fill("09:00")
    entry.get_by_label("End").fill("12:00")
    entry.get_by_role("button", name="Done").click()
    forget_toasts(page)
    page.get_by_role("button", name="Save draft").click()
    expect(page.get_by_role("alert")).to_contain_text("Draft saved.")
    expect(status_of(page)).to_have_text("Draft")
    project = Project.objects.get(code="I-7781")
    assert (project.name, project.added_by) == ("Warehouse audit", e2e_org.dev1)
    assert TimeEntry.objects.get().project == project

    page.get_by_role("button", name="+ Add row").click()
    panel = page.locator("dialog[open]")
    panel.get_by_label("Category").select_option(label="Project work")
    panel.get_by_role("combobox", name="Project").fill("stock")
    panel.get_by_role("option", name=OTHER).click()
    expect(panel.get_by_text("Code pending")).to_be_visible()
    panel.get_by_label("Project name").press_sequentially("warehouse Audit")
    panel.get_by_label("Project name").press("Enter")  # adds; never submits the week
    expect(panel.get_by_text("These projects look like yours")).to_be_visible()
    panel.get_by_role("button", name="Use I-7781 Warehouse audit").click()
    expect(panel.get_by_role("combobox", name="Project")).to_have_value("I-7781 Warehouse audit")
    assert Project.objects.count() == 2  # nothing new
    expect(status_of(page)).to_have_text("Draft")


def test_other_on_a_phone(e2e_org, open_as):
    """T-463: E2E on a phone, ⋮ Change row → "Other – project not in the list": the similar
    project is offered, the employee adds theirs anyway; the row moves to it, its label says
    Code pending, and the page never scrolls sideways (D-218, D-220, D-186)."""
    page = open_as(e2e_org.dev1)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(week_url(THIS_WEEK))
    add_row(page, "Project work", "I-001 Customer Portal")
    entry = open_cell(page, PORTAL, MONDAY)
    entry.get_by_label("Start").fill("09:00")
    entry.get_by_label("End").fill("11:00")
    entry.get_by_role("button", name="Done").click()
    panel = menu_item(page, PORTAL, "Change row")
    panel.get_by_role("combobox", name="Project").fill("zzz")
    other = panel.get_by_role("option", name=OTHER)
    assert other.bounding_box()["width"] <= 390
    other.click()
    panel.get_by_label("Project name").fill("Portal customer")
    panel.get_by_role("button", name="Add project").click()
    expect(panel.get_by_role("button", name="Use I-001 Customer Portal")).to_be_visible()
    panel.get_by_role("button", name="No, add mine as a new project").click()
    expect(panel.get_by_role("combobox", name="Project")).to_have_value(
        "Portal customer (Code pending)"
    )
    panel.get_by_label("Task").select_option(label="DEV Development")
    panel.get_by_role("button", name="Change row").click()
    moved = "Portal customer (Code pending) · DEV Development"
    expect(cell(page, moved, MONDAY)).to_have_text("2.00")
    expect(page.locator("#entries .grid-code").first).to_have_text("Code pending")
    forget_toasts(page)
    page.get_by_role("button", name="Save draft").click()
    expect(page.get_by_role("alert")).to_contain_text("Draft saved.")
    assert TimeEntry.objects.get().project.code is None
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_hr_reviews_and_merges(e2e_org, open_as):
    """T-464: E2E HR opens Projects to review, marks a Code pending project reviewed (it stays
    until it has a code), sets the code of another, and merges a duplicate into the project
    it really is — its hours move there (D-219)."""
    office = ProjectFactory(code=None, name="Office move", added_by=e2e_org.dev1)
    duplicate = ProjectFactory(code=None, name="Portal (mine)", added_by=e2e_org.dev2)
    sheet = TimesheetFactory(employee=e2e_org.dev2, week_start=THIS_WEEK - timedelta(weeks=1))
    TimeEntryFactory(timesheet=sheet, project=duplicate, work_date=sheet.week_start
                     + timedelta(days=1))  # fmt: skip
    hr = open_as(e2e_org.hr)
    hr.goto("/admin/projects/project/")
    hr.get_by_role("link", name="Projects to review (2)").click()
    table = hr.locator("#projects-to-review")
    expect(table).to_contain_text("Office move")
    expect(table).to_contain_text("DEV2 Sara Ng")
    table.locator("tr", has_text="Office move").get_by_role("button", name="Mark reviewed").click()
    expect(hr.get_by_text("Office move (Code pending) is marked reviewed.")).to_be_visible()
    expect(table.locator("tr", has_text="Office move")).to_contain_text("Hana Reed")

    table.locator("tr", has_text="Office move").get_by_role("link", name="Set code").click()
    hr.get_by_label("Code:").fill(" i-5555 ")
    hr.get_by_role("button", name="Save", exact=True).click()
    expect(hr.get_by_text("was changed successfully")).to_be_visible()
    office.refresh_from_db()
    assert office.code == "I-5555"

    hr.goto("/admin/projects/project/review/")
    hr.locator("tr", has_text="Portal (mine)").get_by_role("link", name="Merge into…").click()
    hr.get_by_label("Merge into:").select_option(label="I-001 Customer Portal")
    hr.get_by_role("button", name="Show what moves").click()
    expect(hr.locator("#merge-plan")).to_contain_text(
        "1 entry, 8.00 hours, to I-001 Customer Portal"
    )
    hr.get_by_role("button", name="Merge", exact=True).click()
    expect(hr.get_by_text('"Portal (mine)" is merged into I-001 Customer Portal')).to_be_visible()
    expect(hr.locator("#projects-to-review-none")).to_be_visible()
    assert TimeEntry.objects.get().project == e2e_org.project
