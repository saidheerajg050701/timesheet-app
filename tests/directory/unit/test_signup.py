import pytest
from django.urls import reverse

from apps.directory.models import Employee, User
from apps.directory.services.signup import Refusal, check_eligibility, company_domain
from tests.factories import EmployeeFactory, UserFactory


@pytest.mark.django_db
def test_wrong_domain_is_refused():
    """T-01: someone whose address has the wrong domain can't get an account."""
    result = check_eligibility(EmployeeFactory(email="dev1@gmail.com"))
    assert not result.ok and result.refusal == Refusal.WRONG_DOMAIN
    assert "@yourcompany.com" in result.message
    # A look-alike domain is also refused.
    lookalike = EmployeeFactory(email="dev1@yourcompany.com.evil.io")
    assert check_eligibility(lookalike).refusal == Refusal.WRONG_DOMAIN


@pytest.mark.django_db
def test_signing_up_without_a_link_is_refused(client, employee):
    """T-02: without a link the sign-up page asks only for the company email ("Create your
    login", D-215) and has no password form; a password form sent by hand, for an unknown
    address or a real employee's, creates nothing (D-198)."""
    page = client.get(reverse("signup")).content.decode()
    assert "Create your login" in page and "password1" not in page
    for email in ("nobody@yourcompany.com", employee.email):
        data = {
            "email": email,
            "password1": "Long-Enough-Pass-1",
            "password2": "Long-Enough-Pass-1",
        }
        answer = client.post(reverse("signup"), data)
        assert "password1" not in answer.content.decode()
    assert not User.objects.exists() and "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_inactive_employee_is_refused():
    """T-03: an INACTIVE employee can't get an account."""
    former = EmployeeFactory(email="former@yourcompany.com", status=Employee.Status.INACTIVE)
    assert check_eligibility(former).refusal == Refusal.INACTIVE


@pytest.mark.django_db
def test_existing_account_is_refused():
    """T-04: an employee who already has an account gets "already exists"."""
    result = check_eligibility(UserFactory().employee)
    assert result.refusal == Refusal.ACCOUNT_EXISTS
    assert result.message == "An account already exists — please log in."


@pytest.mark.django_db
def test_an_active_employee_without_account_is_eligible(employee):
    """Helper check: the ordinary case."""
    result = check_eligibility(employee)
    assert result.ok and result.message == "" and result.employee == employee


def test_company_domain_always_starts_with_at(settings):
    """Helper check: COMPANY_EMAIL_DOMAIN works with or without the leading @."""
    settings.COMPANY_EMAIL_DOMAIN = "YourCompany.com"
    assert company_domain() == "@yourcompany.com"
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"
    assert company_domain() == "@yourcompany.com"
