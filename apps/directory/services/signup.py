"""Sign-up by invitation (FR-2; Change 16, D-198): who may get an account, and making it.

An account is made only through a valid invitation link (services/invitations.py), or with the
createsuperuser command for the first admin.
"""

from dataclasses import dataclass
from enum import StrEnum

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee

INACTIVE = "This person is not an active employee."
ACCOUNT_EXISTS = "An account already exists — please log in."


class Refusal(StrEnum):
    WRONG_DOMAIN = "WRONG_DOMAIN"
    INACTIVE = "INACTIVE"
    ACCOUNT_EXISTS = "ACCOUNT_EXISTS"


def company_domain():
    domain = settings.COMPANY_EMAIL_DOMAIN.strip().lower()
    return domain if domain.startswith("@") else f"@{domain}"


def normalize_email(raw):
    return (raw or "").strip().lower()


@dataclass(frozen=True)
class Eligibility:
    employee: Employee
    refusal: Refusal | None = None

    @property
    def ok(self):
        return self.refusal is None

    @property
    def message(self):
        if self.refusal == Refusal.WRONG_DOMAIN:
            return f"Not a company address (it must end in {company_domain()})."
        if self.refusal == Refusal.INACTIVE:
            return INACTIVE
        if self.refusal == Refusal.ACCOUNT_EXISTS:
            return ACCOUNT_EXISTS
        return ""


def check_eligibility(employee):
    """May this employee get an account: company domain, ACTIVE, none yet (FR-2)."""
    if not normalize_email(employee.email).endswith(company_domain()):
        return Eligibility(employee, Refusal.WRONG_DOMAIN)
    if employee.status != Employee.Status.ACTIVE:
        return Eligibility(employee, Refusal.INACTIVE)
    if get_user_model().objects.filter(employee=employee).exists():
        return Eligibility(employee, Refusal.ACCOUNT_EXISTS)
    return Eligibility(employee)


def create_account(employee, password):
    """Create the account (Argon2 hash) linked to the directory record and audit it.

    Returns (user, None), or (None, Eligibility) when the employee may not have one, or when
    someone else created it meanwhile.
    """
    eligibility = check_eligibility(employee)
    if not eligibility.ok:
        return None, eligibility
    try:
        with transaction.atomic():
            user = get_user_model().objects.create_user(password=password, employee=employee)
            record(
                AuditLog.Action.CREATE,
                "User",
                user.email,
                actor=employee,
                after={"email": user.email, "via": "invitation"},
            )
    except IntegrityError:
        return None, Eligibility(employee, Refusal.ACCOUNT_EXISTS)
    return user, None
