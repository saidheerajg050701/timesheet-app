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
    a projects file adds one project with the company's code and one with Code pending (D-203,
    D-221)."""
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_changelist"))
    hr.get_by_role("link", name="Import data").click()
    steps = hr.locator("#import-steps")
    with hr.expect_download() as download:
        steps.locator("tr", has_text="Import employees").get_by_role("link", name="Excel").click()
    assert download.value.suggested_filename == "template-employees.xlsx"
    steps.get_by_role("link", name="Import employees").click()

    header = "employee_code,email,first_name,last_name,job_title,manager_code,hire_date"
    wrong = f"{header}\nN1,nia@yourcompany.com,Nia,New,Analyst,NOBODY,2026-10-01\n"
    box = hr.get_by_label("File:")
    box.set_input_files({"name": "people.csv", "mimeType": "text/csv", "buffer": wrong.encode()})
    hr.get_by_role("button", name="Check file").click()
    hr.get_by_role("button", name="Check file").click()  # the proposed matching (D-210)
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
            "Hire Date",
            "Shoe size",
        ],
        ["N1", "nia@yourcompany.com", "Nia", "New", "Analyst", "MANAGER", "2026-10-01", 39],
    )
    hr.goto(reverse("admin:directory_employee_import"))
    hr.get_by_label("File:").set_input_files(
        {"name": "people.xlsx", "mimeType": "", "buffer": right}
    )
    hr.get_by_role("button", name="Check file").click()
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#import-preview")).to_contain_text("will create 1, update 0")
    expect(hr.locator("#ignored-columns")).to_contain_text("Shoe size")
    assert not Employee.objects.filter(employee_code="N1").exists()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Imported: 1 created, 0 updated")).to_be_visible()
    expect(hr.locator("#result_list")).to_contain_text("nia@yourcompany.com")

    hr.goto(reverse("admin:directory_employee_import_kind", args=["projects"]))
    projects = b"name,code,allowed_tasks\nExample,i-4711,DEV\nNo code yet,,DEV\n"
    hr.get_by_label("File:").set_input_files(
        {"name": "projects.csv", "mimeType": "text/csv", "buffer": projects}
    )
    hr.get_by_role("button", name="Check file").click()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Projects imported: 2 created")).to_be_visible()
    assert Project.objects.get(name="Example").code == "I-4711"  # the company's code (D-221)
    assert Project.objects.get(name="No code yet").code is None  # Code pending


def test_hr_imports_the_company_file_as_it_is(e2e_org, open_as):
    """T-443: E2E HR downloads the example company file as Excel, uploads it unchanged, sees each
    of its columns matched to a field (the shoe size ignored), checks it without being asked
    about dates (real date cells), confirms, and finds the people; the next upload offers the
    same matching (D-210)."""
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_import"))
    with hr.expect_download() as download:
        hr.locator("#example-xlsx").click()
    data = download.value.path().read_bytes()  # the file the browser saved
    hr.get_by_label("File:").set_input_files(
        {"name": "company.xlsx", "mimeType": "", "buffer": data}
    )
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#match-intro")).to_contain_text("which column holds what")
    expect(hr.get_by_label("Working from")).to_have_value("hire_date")
    expect(hr.get_by_label("Shoe size")).to_have_value("")
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#import-preview")).to_contain_text("will create 6, update 0")
    expect(hr.locator("#ignored-columns")).to_contain_text("Shoe size")
    expect(hr.locator("#import-leaving")).to_contain_text("CX-212 Jack Madeup Jr.")
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Imported: 6 created")).to_be_visible()
    assert Employee.objects.get(employee_code="CX-210").last_name == "van Sample"

    hr.goto(reverse("admin:directory_employee_import"))
    hr.get_by_label("File:").set_input_files(
        {"name": "company.xlsx", "mimeType": "", "buffer": data}
    )
    hr.get_by_role("button", name="Check file").click()
    expect(hr.get_by_label("Office")).to_have_value("location")  # the saved matching
