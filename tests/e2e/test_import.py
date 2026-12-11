"""Browser test: HR loads made-up data from files (Change 16, D-203)."""

import io

from django.urls import reverse
from openpyxl import Workbook
from playwright.sync_api import expect

from apps.directory.models import Employee
from apps.projects.models import Project
from tests.e2e.conftest import E2E

pytestmark = E2E


def excel(*rows):
    book, out = Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(out)
    return out.getvalue()


def test_hr_imports_a_file_with_a_mistake_then_the_right_one(e2e_org, open_as):
    """T-419: E2E from the employee list HR opens Import data, downloads a template, uploads a CSV
    with a mistake and reads the line and what to fix, uploads the corrected Excel file, sees
    what would change and which column is ignored, confirms, and finds the new person; then
    a project gets its code from the app (D-203)."""
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_changelist"))
    hr.get_by_role("link", name="Import data").click()
    steps = hr.locator("#import-steps")
    with hr.expect_download() as download:
        steps.locator("tr", has_text="Import employees").get_by_role("link", name="Excel").click()
    assert download.value.suggested_filename == "template-employees.xlsx"
    steps.get_by_role("link", name="Import employees").click()

    header = "employee_code,email,first_name,last_name,job_title,manager_code"
    wrong = f"{header}\nN1,nia@yourcompany.com,Nia,New,Analyst,NOBODY\n"
    box = hr.get_by_label("File:")
    box.set_input_files({"name": "people.csv", "mimeType": "text/csv", "buffer": wrong.encode()})
    hr.get_by_role("button", name="Check file").click()
    errors = hr.locator("#import-errors")
    expect(errors).to_contain_text("Line 2: manager_code NOBODY does not exist.")
    expect(errors).to_contain_text("Nothing was imported")

    right = excel(
        [
            "Employee Code",
            "Email",
            "First Name",
            "Last Name",
            "Job Title",
            "Manager Code",
            "Shoe size",
        ],
        ["N1", "nia@yourcompany.com", "Nia", "New", "Analyst", "MANAGER", 39],
    )
    box.set_input_files({"name": "people.xlsx", "mimeType": "", "buffer": right})
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#import-preview")).to_contain_text("will create 1, update 0")
    expect(hr.locator("#ignored-columns")).to_contain_text("Shoe size")
    assert not Employee.objects.filter(employee_code="N1").exists()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Imported: 1 created, 0 updated")).to_be_visible()
    expect(hr.locator("#result_list")).to_contain_text("nia@yourcompany.com")

    hr.goto(reverse("admin:directory_employee_import_kind", args=["projects"]))
    projects = b"name,allowed_tasks\nP-4711 Example,DEV\n"
    hr.get_by_label("File:").set_input_files(
        {"name": "projects.csv", "mimeType": "text/csv", "buffer": projects}
    )
    hr.get_by_role("button", name="Check file").click()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Projects imported: 1 created")).to_be_visible()
    assert Project.objects.get(name="P-4711 Example").code == "I-002"
