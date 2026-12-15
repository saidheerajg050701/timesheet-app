"""The pictures of the HR guide (Change 22, D-234): docs/runbooks/maintaining-data.md shows them,
on GitHub and inside the Admin. Not part of test_all.sh; run when the pages change:

    GUIDE_PICTURES=1 uv run pytest scripts/visual_review/test_guide_pictures.py

Builds the demo company on the TEST databases (made-up people only), logs in as HR in the light
theme and saves five pictures into apps/directory/static/directory/guide/.
"""

import os
from datetime import date
from io import StringIO
from pathlib import Path

import pytest
import time_machine
from django.core.management import call_command
from django.urls import reverse

from apps.directory.models import Employee
from apps.directory.services.importer import COLUMNS, current_rows

from .test_screenshots import NOW, PASSWORD

OUT = Path(__file__).parents[2] / "apps/directory/static/directory/guide"
VIEWPORT = {"width": 1280, "height": 860}


def _csv(columns, rows):
    lines = [",".join(columns)]
    lines += [",".join("" if row.get(c) is None else str(row[c]) for c in columns) for row in rows]
    return ("\n".join(lines) + "\n").encode()


def _people_with_changes():
    """The demo's people file with one new joiner, and leavers: everyone reporting to the manager
    with the fewest people, so the check warns."""
    rows = current_rows()
    reports = {}
    for person in Employee.objects.filter(status="ACTIVE").exclude(manager__isnull=True):
        reports.setdefault(person.manager.employee_code, []).append(person.employee_code)
    leavers = min(sorted(reports.items()), key=lambda item: len(item[1]))[1]
    for row in rows:
        if row["employee_code"] in leavers:
            row.update(end_date=date(2026, 10, 16), status="")
    rows.append({
        "employee_code": "EMP-0999", "email": "nadia.new@yourcompany.com", "first_name": "Nadia",
        "last_name": "New", "hire_date": date(2026, 11, 2), "job_title": "Analyst",
        "team": rows[0]["team"], "department": rows[0]["department"],
        "manager_code": rows[0]["manager_code"], "status": "active",
    })  # fmt: skip
    return _csv(COLUMNS, rows)


def _upload(page, key, name, data):
    page.goto(reverse("admin:data_upload", args=[key]))
    page.set_input_files("input[type=file]", files=[
        {"name": name, "mimeType": "text/csv", "buffer": data},
    ])  # fmt: skip
    page.get_by_role("button", name="Check file").click()
    page.wait_for_load_state("networkidle")


@pytest.mark.skipif(not os.environ.get("GUIDE_PICTURES"), reason="set GUIDE_PICTURES=1")
@pytest.mark.django_db(transaction=True, databases=["default", "payroll"])
def test_guide_pictures(live_server, browser, settings):
    settings.DEMO_PASSWORD = PASSWORD
    settings.PAY_PERIOD_ANCHOR = date(2026, 1, 4)
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"
    OUT.mkdir(parents=True, exist_ok=True)
    with time_machine.travel(NOW, tick=True):
        call_command("seed_demo", stdout=StringIO())
        context = browser.new_context(
            base_url=live_server.url, viewport=VIEWPORT, color_scheme="light"
        )
        page = context.new_page()
        page.goto(reverse("login"))
        page.get_by_label("Email").fill("hr@yourcompany.com")
        page.get_by_label("Password").fill(PASSWORD)
        page.get_by_role("button", name="Log in").click()
        page.wait_for_url(lambda u: "/login/" not in u)

        projects = b"Project,Project Code,Budget USD\nWarehouse audit,I-7781,25000\n"
        _upload(page, "projects", "our-projects.csv", projects)
        page.screenshot(path=OUT / "upload-match.png", animations="disabled")

        refused = b"name,code\nSite visits,S-1\nSite visits,SV\n"
        _upload(page, "tasks", "tasks.csv", refused)
        page.locator("#content").screenshot(path=OUT / "upload-refused.png")

        _upload(page, "employees", "people.csv", _people_with_changes())
        page.locator("#import-preview").screenshot(path=OUT / "upload-check.png")
        page.get_by_label("I have checked this").check()
        page.get_by_role("button", name="Confirm import").click()
        page.wait_for_load_state("networkidle")

        page.goto(reverse("admin:data_uploads"))
        page.screenshot(path=OUT / "data-uploads.png", animations="disabled")
        page.goto(reverse("admin:data_upload_history"))
        page.locator("#content").screenshot(path=OUT / "upload-history.png")
        context.close()
