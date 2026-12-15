"""Browser tests: HR loads made-up data from files (Change 16, D-203) on Admin → Data uploads
(Change 22, D-228–D-233)."""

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
    """T-419: E2E from the employee list HR opens Data uploads, downloads a template, uploads a CSV
    with a mistake and reads the line and what to fix, uploads the corrected Excel file, sees
    what would change and which column is ignored, confirms, and finds the new person; then
    a projects file adds one project with the company's code and one with Code pending (D-203,
    D-221). Since Change 22: on the People card; a file whose columns are all known goes
    straight to the check (D-228, D-229)."""
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_changelist"))
    hr.get_by_role("link", name="Data uploads", exact=True).first.click()
    card = hr.locator("#card-employees")
    with hr.expect_download() as download:
        card.get_by_role("link", name="Excel").click()
    assert download.value.suggested_filename == "template-employees.xlsx"
    card.get_by_role("link", name="Upload").click()

    header = "employee_code,email,first_name,last_name,job_title,manager_code,hire_date"
    wrong = f"{header}\nN1,nia@yourcompany.com,Nia,New,Analyst,NOBODY,2026-10-01\n"
    box = hr.get_by_label("File:")
    box.set_input_files({"name": "people.csv", "mimeType": "text/csv", "buffer": wrong.encode()})
    hr.get_by_role("button", name="Check file").click()  # every column known: no matching page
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
    hr.get_by_role("button", name="Check file").click()  # Shoe size: the matching page first
    expect(hr.locator("#import-preview")).to_contain_text("will create 1, update 0")
    expect(hr.locator("#ignored-columns")).to_contain_text("Shoe size")
    assert not Employee.objects.filter(employee_code="N1").exists()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Imported: 1 created, 0 updated").first).to_be_visible()
    expect(hr.locator("#card-employees")).to_contain_text("Imported: 1 created")
    assert Employee.objects.get(employee_code="N1").email == "nia@yourcompany.com"

    hr.goto(reverse("admin:directory_employee_import_kind", args=["projects"]))
    projects = b"name,code,allowed_tasks\nExample,i-4711,DEV\nNo code yet,,DEV\n"
    hr.get_by_label("File:").set_input_files(
        {"name": "projects.csv", "mimeType": "text/csv", "buffer": projects}
    )
    hr.get_by_role("button", name="Check file").click()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Projects imported: 2 created").first).to_be_visible()
    assert Project.objects.get(name="Example").code == "I-4711"  # the company's code (D-221)
    assert Project.objects.get(name="No code yet").code is None  # Code pending


def test_hr_imports_the_company_file_as_it_is(e2e_org, open_as):
    """T-443: E2E HR downloads the example company file as Excel, uploads it unchanged, sees each
    of its columns matched to a field (the shoe size ignored), checks it without being asked
    about dates (real date cells), confirms, and finds the people; the next upload uses the
    same matching — straight to the check — and "Change column matching" shows it (D-210,
    D-229)."""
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
    expect(hr.get_by_text("Imported: 6 created").first).to_be_visible()
    assert Employee.objects.get(employee_code="CX-210").last_name == "van Sample"

    hr.goto(reverse("admin:directory_employee_import"))
    hr.get_by_label("File:").set_input_files(
        {"name": "company.xlsx", "mimeType": "", "buffer": data}
    )
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#import-preview")).to_contain_text("will create 0, update 0")
    hr.get_by_role("button", name="Change column matching").click()
    expect(hr.get_by_label("Office")).to_have_value("location")  # the saved matching


def test_hr_checks_a_big_change_before_importing(e2e_org, open_as):
    """T-489: E2E HR uploads a people file with the company's own column names that ends two
    people's employment: the matching page, then the check lists who leaves and warns that more
    than 10 % of the people would end; Confirm import waits for "I have checked this"; ticked,
    the file is imported, and Upload history shows it with the warning and the tick (D-229,
    D-233, D-232)."""
    people = [e2e_org.dev1, e2e_org.dev2]
    lines = ["User ID,E-mail,First,Last,Start,Leaving date"]
    lines += [f"{p.employee_code},{p.email},{p.first_name},{p.last_name},"
              f"{p.hire_date.isoformat()},2026-10-16" for p in people]  # fmt: skip
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:data_upload", args=["employees"]))
    hr.get_by_label("File:").set_input_files(
        {"name": "leavers.csv", "mimeType": "text/csv", "buffer": "\n".join(lines).encode()}
    )
    hr.get_by_role("button", name="Check file").click()
    expect(hr.get_by_label("Leaving date")).to_have_value("end_date")  # a usual name
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#import-ending")).to_contain_text("DEV1")
    warnings = hr.locator("#upload-warnings")
    expect(warnings).to_contain_text("(22 %) would end their employment")
    hr.get_by_role("button", name="Confirm import").click()  # the browser asks for the tick
    expect(warnings).to_be_visible()
    assert Employee.objects.get(pk=e2e_org.dev1.pk).status == "ACTIVE"
    hr.get_by_label("I have checked this").check()
    hr.get_by_role("button", name="Confirm import").click()
    expect(hr.get_by_text("Imported: 0 created, 2 updated").first).to_be_visible()
    assert Employee.objects.get(pk=e2e_org.dev1.pk).status == "INACTIVE"
    hr.get_by_role("link", name="Upload history").click()
    row = hr.locator("#upload-history tbody tr").first
    expect(row).to_contain_text("leavers.csv")
    expect(row).to_contain_text("would end their employment")
    expect(row).to_contain_text('"I have checked this" ticked')


def test_a_download_uploaded_back_changes_nothing(e2e_org, open_as):
    """T-490: E2E HR downloads Projects with Download current data and uploads the file back: it
    goes straight to the check, which says the app already has exactly this, and nothing can be
    imported; on a phone the Data uploads page never scrolls sideways (D-231, D-228)."""
    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:data_uploads"))
    with hr.expect_download() as download:
        hr.locator("#download-projects").click()
    data = download.value.path().read_bytes()
    hr.locator("#upload-projects").click()
    file = {"name": "projects.xlsx", "mimeType": "", "buffer": data}
    hr.get_by_label("File:").set_input_files(file)
    hr.get_by_role("button", name="Check file").click()
    expect(hr.locator("#nothing-changes")).to_contain_text("The app already has exactly this")
    expect(hr.get_by_role("button", name="Confirm import")).to_be_disabled()
    hr.set_viewport_size({"width": 390, "height": 844})
    hr.goto(reverse("admin:data_uploads"))
    expect(hr.locator("#card-pay")).to_be_visible()
    assert hr.evaluate("document.documentElement.scrollWidth") <= 390
