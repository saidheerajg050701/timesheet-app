"""Django settings shared by every environment (D-173). Values come from .env (see
.env.example). local.py (your Mac, the default), test.py (pytest) and production.py (a skeleton,
not used yet) start from these."""

from datetime import date, time, timedelta
from pathlib import Path

import environ

from .databases import two_databases

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # the project folder

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["127.0.0.1", "localhost"]),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")  # required, no default
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")  # D-03

# Company settings (B.1)
COMPANY_EMAIL_DOMAIN = env("COMPANY_EMAIL_DOMAIN", default="@yourcompany.com")
COMPANY_TZ = env("COMPANY_TZ", default="America/Chicago")
# A Sunday: pay periods start on the first day of a week (D-113, checked by timesheets.E001).
PAY_PERIOD_ANCHOR = date.fromisoformat(env("PAY_PERIOD_ANCHOR", default="2026-01-04"))
# Managers approve a pay period by this many days after its last day (Saturday), at this time
# company time: Monday 12:00 by default (D-133).
APPROVAL_DEADLINE_DAYS = env.int("APPROVAL_DEADLINE_DAYS", default=2)
APPROVAL_DEADLINE_TIME = time.fromisoformat(env("APPROVAL_DEADLINE_TIME", default="12:00"))
# Project budget status (Change 12, D-169): At risk from this % of the budget used, Over budget
# above the second one
BUDGET_AT_RISK_PERCENT = env.int("BUDGET_AT_RISK_PERCENT", default=80)
BUDGET_OVER_PERCENT = env.int("BUDGET_OVER_PERCENT", default=100)
DEMO_PASSWORD = env("DEMO_PASSWORD", default="")
DEMO_ALLOWED = True  # production.py turns it off: no demo company next to real data (D-204)

# Email notifications (Change 13, D-175): off unless NOTIFICATIONS_ENABLED=True. By default an
# email is only printed in the Terminal (console); Mailpit on this Mac is EMAIL_BACKEND=smtp with
# EMAIL_HOST=localhost and EMAIL_PORT=1025. While EMAIL_LOCAL_ONLY is on, any other mail server
# is refused unless EMAIL_ALLOW_EXTERNAL=True (notifications/services/safety.py).
NOTIFICATIONS_ENABLED = env.bool("NOTIFICATIONS_ENABLED", default=False)
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=1025)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=5)  # seconds; a mail server never holds a page
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=f"timesheets{COMPANY_EMAIL_DOMAIN}")
SITE_URL = env("SITE_URL", default="http://127.0.0.1:8000")  # the links in emails
# The Friday reminder: from this time company time until the Saturday 12:00 deadline, to the
# people who haven't submitted ("unsubmitted") or to everyone who must submit ("all").
REMINDER_TIME = time.fromisoformat(env("REMINDER_TIME", default="09:00"))
REMINDER_AUDIENCE = env("REMINDER_AUDIENCE", default="unsubmitted")
EMAIL_LOCAL_ONLY = True  # this Mac only; production.py turns it off
EMAIL_ALLOW_EXTERNAL = env.bool("EMAIL_ALLOW_EXTERNAL", default=False)

INSTALLED_APPS = [
    # "directory" comes before django.contrib.auth so its createsuperuser command
    # (employee_code flow, D-02) replaces Django's built-in one.
    "apps.directory",
    "apps.compensation",
    "apps.directory.admin_site.CompanyAdminConfig",  # directory admins only (D-93)
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    "apps.timesheets",
    "apps.projects",
    "apps.audit",
    "apps.payroll",
    "apps.analytics",
    "apps.reports",
    "apps.notifications",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "apps.directory.middleware.NoNulCharactersMiddleware",  # PostgreSQL can't store NUL (D-188)
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.directory.middleware.SessionTimeoutMiddleware",  # idle and longest login (D-200)
    "apps.directory.middleware.NoStoreMiddleware",  # browsers keep no copy of a page (D-192)
    # Login required everywhere except views marked @login_not_required (login, sign-up).
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.directory.middleware.PasswordChangeRequiredMiddleware",  # after an HR reset (D-91)
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",  # must be last
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.directory.context_processors.current_employee",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Two PostgreSQL databases (B.6, D-206): payroll/routers.py keeps payroll and pay (the
# compensation app, D-207) in "payroll" and every other app in "default". The app runs with each
# database's app login (rows only); migrations use the owners (D-208): config/settings/databases.py.
DATABASES, DATABASE_APP_USERS, DATABASE_OWNERS, DATABASES_FROM_EXAMPLE = two_databases(env)
DATABASE_ROUTERS = ["apps.payroll.routers.PayrollRouter"]

AUTH_USER_MODEL = "directory.User"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # lockout check first (FR-1)
    "apps.directory.backends.EmployeeBackend",  # email + password; ACTIVE employees only
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

# Failed logins (FR-1, django-axes): the rules are apps/directory/services/lockout.py (D-201).
# 5 wrong passwords for one account from one network address lock it from there for 15 minutes.
AXES_HANDLER = "apps.directory.services.lockout.LockoutHandler"
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT = False  # trying while locked doesn't prolong it
AXES_CLIENT_IP_CALLABLE = "apps.directory.services.client_address.client_address"
# One address, all accounts; and one account from all addresses (browsers that never logged in).
LOCKOUT_ADDRESS_LIMIT = env.int("LOCKOUT_ADDRESS_LIMIT", default=50)
LOCKOUT_ACCOUNT_LIMIT = env.int("LOCKOUT_ACCOUNT_LIMIT", default=50)
# How many proxies of ours stand in front of the app (0: none, X-Forwarded-For is ignored).
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=0)
AXES_USERNAME_CALLABLE = "apps.directory.services.login.lockout_username"
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "registration/locked.html"

# Links sent by email (Change 16): an invitation to sign up (D-198), a password reset (D-199).
INVITATION_DAYS = env.int("INVITATION_DAYS", default=7)
PASSWORD_RESET_MINUTES = env.int("PASSWORD_RESET_MINUTES", default=60)
PASSWORD_RESET_MIN_SECONDS = 1.0  # every answer takes at least this long (D-199)

# The company's project codes (Change 20, D-217): what a typed code must look like — a regular
# expression the whole code (capitals, no spaces) must match — and the same in plain words for
# messages. Change both together when the company tells its format; existing codes are kept.
PROJECT_CODE_PATTERN = env.str("PROJECT_CODE_PATTERN", default="I[A-Z0-9-]{1,19}")
PROJECT_CODE_FORMAT = env.str(
    "PROJECT_CODE_FORMAT",
    default="starts with I, then letters, digits or dashes, at most 20 characters (e.g. I-4711)",
)  # shown as "A code <this>."
# Projects one person may add from a week grid per day (D-218); empty or 0 = no limit.
PROJECT_ADDS_PER_DAY = int(env.str("PROJECT_ADDS_PER_DAY", default="") or 0)
# Email the HR admins when someone adds a project (D-218; only while NOTIFICATIONS_ENABLED).
NOTIFY_HR_OF_NEW_PROJECTS = env.bool("NOTIFY_HR_OF_NEW_PROJECTS", default=True)

# The company's task codes (Change 21, D-223): the same for tasks. Existing codes are kept.
TASK_CODE_PATTERN = env.str("TASK_CODE_PATTERN", default="[A-Z0-9]{2,10}")
TASK_CODE_FORMAT = env.str(
    "TASK_CODE_FORMAT", default="has 2 to 10 letters or digits (e.g. DEV)"
)  # shown as "A code <this>."
# Tasks one person may add from a week grid per day (D-224); empty or 0 = no limit.
TASK_ADDS_PER_DAY = int(env.str("TASK_ADDS_PER_DAY", default="") or 0)
# Email the HR admins when someone adds a task (D-224; only while NOTIFICATIONS_ENABLED).
NOTIFY_HR_OF_NEW_TASKS = env.bool("NOTIFY_HR_OF_NEW_TASKS", default=True)

# Admin → Data uploads (Change 22): how many days an uploaded file is kept in the upload history
# (D-232), and from what share a change is big enough to need "I have checked this" (D-233).
UPLOAD_FILES_KEEP_DAYS = env.int("UPLOAD_FILES_KEEP_DAYS", default=30)
UPLOAD_WARNING_PERCENT = env.int("UPLOAD_WARNING_PERCENT", default=10)

# A login ends after this long without activity, and this long after logging in (D-200).
SESSION_IDLE_MINUTES = env.int("SESSION_IDLE_MINUTES", default=30)
SESSION_MAX_HOURS = env.int("SESSION_MAX_HOURS", default=12)
SESSION_COOKIE_AGE = SESSION_MAX_HOURS * 3600

# Argon2 first: new and changed passwords are stored as Argon2 hashes (B.10).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = COMPANY_TZ
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# A server error is written to the console with its traceback, DEBUG on or off — never the form
# that was sent, so no password and no pay (apps/directory/logs.py, D-195).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"without_links": {"()": "apps.directory.logs.WithoutLinks"}},
    "formatters": {
        "traceback": {"()": "apps.directory.logs.TracebackFormatter"},
        "server": {
            "()": "django.utils.log.ServerFormatter",
            "format": "[{server_time}] {message}",
            "style": "{",
        },
    },
    "handlers": {
        "errors": {"class": "logging.StreamHandler", "formatter": "traceback", "level": "ERROR"},
        # runserver's line per request, as Django writes it, without a one-time link's secret
        "server": {
            "class": "logging.StreamHandler",
            "formatter": "server",
            "filters": ["without_links"],
        },
    },
    "loggers": {
        "django.request": {"handlers": ["errors"]},
        "django.security": {"handlers": ["errors"]},
        "apps": {"handlers": ["errors"]},
        "django.server": {"handlers": ["server"], "level": "INFO", "propagate": False},
    },
}
