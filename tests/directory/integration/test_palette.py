"""The command palette's search (Change 15, D-185): it finds only what the person may already
open. The clock is fixed_now: Wednesday 2026-10-21 10:00."""

import re
from datetime import date

import pytest
from django.urls import reverse

from apps.directory.services.navigation import sidebar
from apps.directory.services.palette import search
from apps.directory.services.permissions import menu_for
from tests.factories import ProjectFactory

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

WEEK = date(2026, 10, 18)


def found(viewer, text, now):
    return {group: [r.label for r in results] for group, results in search(viewer, text, now)}


def links(html):
    """[(address, label)] of the results the palette shows."""
    pattern = r'<a class="palette-option"[^>]*href="([^"]+)"[^>]*>.*?palette-label">([^<]+)<'
    return [
        (address.replace("&amp;", "&"), label) for address, label in re.findall(pattern, html, re.S)
    ]


def test_palette_finds_only_what_a_person_may_open(org, project, make_week, fixed_now):
    """T-331: the palette's pages are exactly the person's sidebar plus Profile; it finds their
    own recent weeks and projects by I-code or name; people only for those who may open a page
    about them — a manager their reporting tree, an admin everyone, payroll everyone through
    the pay register — never the viewer, never anyone for an employee, and never pay; projects
    and people need two letters (D-185)."""
    ProjectFactory(code="I-002", name="Mobile App")
    for person in (org.dev1, org.manager, org.director, org.hr, org.payroll, org.finance):
        shown = [i["label"] for g in sidebar(menu_for(person))["groups"] for i in g["items"]]
        assert found(person, "", fixed_now) == {"Pages": [*shown, "Profile"]}, person
    assert "Team" not in found(org.dev1, "", fixed_now)["Pages"]
    assert found(org.dev1, "appro", fixed_now) == {}  # not theirs: not found
    assert found(org.manager, "appro", fixed_now)["Pages"] == ["Approvals"]
    assert found(org.payroll, "pay", fixed_now)["Pages"] == [
        "Pay periods", "Pending approvals", "Corrections",
    ]  # fmt: skip

    weeks = found(org.dev1, "oct 18", fixed_now)
    assert weeks == {"My weeks": ["Week of Oct 18, 2026"]}
    make_week(org.dev1, date(2026, 10, 11))
    assert found(org.dev1, "submitted", fixed_now)["My weeks"] == ["Week of Oct 11, 2026"]

    assert found(org.dev1, "i-00", fixed_now)["Projects"] == [
        "I-001 Customer Portal", "I-002 Mobile App",
    ]  # fmt: skip
    assert found(org.dev1, "mobile", fixed_now) == {"Projects": ["I-002 Mobile App"]}
    assert "Projects" not in found(org.dev1, "i", fixed_now)  # one letter: not yet

    everyone = ("john", "sara", "lena", "priya", "paul", "asha")
    for name in everyone:  # an employee finds nobody — not even colleagues
        assert "People" not in found(org.dev1, name, fixed_now), name
    people = {name: found(org.manager, name, fixed_now).get("People") for name in everyone}
    assert people == {  # Priya's tree is John and Sara
        "john": ["John Kim"], "sara": ["Sara Ng"], "lena": None, "priya": None, "paul": None,
        "asha": None,
    }  # fmt: skip
    assert found(org.director, "priya", fixed_now)["People"] == ["Priya Shah"]  # indirect too
    assert found(org.director, "lena", fixed_now).get("People") is None  # another branch
    assert found(org.hr, "lena", fixed_now)["People"] == ["Lena Park"]  # an admin: everyone
    assert found(org.hr, "OPS1", fixed_now)["People"] == ["Lena Park"]  # by Employee ID
    assert found(org.hr, "hana", fixed_now).get("People") is None  # never yourself
    assert found(org.payroll, "kim john", fixed_now)["People"] == ["John Kim"]
    assert "People" not in found(org.manager, "j", fixed_now)

    def person_link(viewer, text):
        (result,) = dict(search(viewer, text, fixed_now))["People"]
        return result.detail, result.url

    team_page = reverse("team_member", args=["DEV1"])
    assert person_link(org.manager, "john") == ("DEV1 · Team", team_page)
    register = reverse("payroll_period", args=[date(2026, 9, 27)])  # the latest finished one
    assert person_link(org.payroll, "john") == ("DEV1 · Pay register", f"{register}?employee=DEV1")
    # Fay is payroll and Paul's manager: her own report through Team, everyone else the register.
    assert person_link(org.finance, "paul")[0] == "PAYROLL · Team"
    assert person_link(org.finance, "john")[0] == "DEV1 · Pay register"
    for viewer in (org.manager, org.hr, org.payroll):
        for group, results in search(viewer, "john", fixed_now):
            for result in results:
                text = f"{result.label} {result.detail}".lower()
                assert not re.search(r"\$|salary|rate|per hour", text), (group, text)


def test_every_palette_result_opens_for_the_person_who_found_it(
    org, project, make_week, login_as, client, fixed_now
):
    """T-332: every link the palette shows — for an employee, a manager, a director, HR,
    payroll and a payroll manager, for several searches — opens (200) for that person: it
    never offers a page the page itself would refuse. The search needs a login, is GET only,
    and shows "Nothing found" when there is nothing (D-185)."""
    make_week(org.dev1, date(2026, 10, 11))
    url = reverse("search")
    opened = 0
    for person in (org.dev1, org.manager, org.director, org.hr, org.payroll, org.finance):
        browser = login_as(person)
        for text in ("", "week", "i-001", "john", "sara", "paul", "lena", "pay", "team", "a"):
            html = browser.get(url, {"q": text}).content.decode()
            for address, label in links(html):
                response = browser.get(address)
                assert response.status_code == 200, (person.employee_code, text, label, address)
                opened += 1
    assert opened > 150

    dev = login_as(org.dev1)
    html = dev.get(url, {"q": "sara"}).content.decode()
    assert links(html) == [] and "Nothing found for “sara”." in html
    assert "Sara" not in html.replace("“sara”", "")
    assert dev.post(url, {"q": "x"}).status_code == 405
    admin = login_as(org.hr).get(url, {"q": "admin"}).content.decode()
    assert re.search(r'href="/admin/" hx-boost="false"', admin)  # the Admin loads a whole page
    client.logout()
    anonymous = client.get(url, {"q": "john"})
    assert anonymous.status_code == 302 and anonymous.url.startswith(reverse("login"))
