import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("SECRET_KEY", "rodic-demo-insecure-key-change-me")
DEBUG = os.getenv("DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.humanize",
    "helpdesk",          # mature ticketing core (django-helpdesk, BSD-3)
    "rest_framework",
    "sla",               # Rodic SLA / escalation / privacy layer
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: sqlite by default; Postgres when DATABASE_URL=postgres://user:pass@host:port/db
DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres"):
    from urllib.parse import urlparse
    u = urlparse(DATABASE_URL)
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": u.path.lstrip("/"),
        "USER": u.username,
        "PASSWORD": u.password,
        "HOST": u.hostname,
        "PORT": u.port or 5432,
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }}

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("TIME_ZONE", "Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SITE_ID = 1
LOGIN_URL = "/helpdesk/login/"

# ---- django-helpdesk configuration ----
HELPDESK_DEFAULT_SETTINGS = {
    "use_email_as_submitter": True,
    "email_on_ticket_assign": False,
    "email_on_ticket_change": False,
    "login_view_ticketlist": True,
    "tickets_per_page": 25,
}
HELPDESK_VIEW_A_TICKET_PUBLIC = True
HELPDESK_SUBMIT_A_TICKET_PUBLIC = True
HELPDESK_KB_ENABLED = True
HELPDESK_NAVIGATION_ENABLED = False
HELPDESK_SHOW_EDIT_BUTTON_FOLLOW_UP = True

# Rodic workflow statuses. 6 = Awaiting contractor (SLA clock pauses).
AWAITING_CONTRACTOR_STATUS = 6
HELPDESK_TICKET_STATUS_CHOICES = (
    (1, "Open"),
    (2, "Reopened"),
    (6, "Awaiting Contractor"),
    (3, "Resolved"),
    (4, "Closed"),
    (5, "Duplicate"),
)
HELPDESK_TICKET_OPEN_STATUSES = (1, 2, 6)
HELPDESK_TICKET_STATUS_CHOICES_FLOW = {
    1: (1, 6, 3, 4, 5),
    2: (2, 6, 3, 4, 5),
    6: (6, 2, 3, 4),
    3: (2, 3, 4),
    4: (2, 4),
    5: (2, 5),
}
HELPDESK_TICKET_STATUS_CSS_CLASSES = {
    1: "danger", 2: "warning", 6: "info",
    3: "success", 4: "success", 5: "secondary",
}

# ---- Rodic SLA configuration ----
RODIC_SLA = {
    "WORK_START_HOUR": 9,          # working window 09:00-18:00
    "WORK_END_HOUR": 18,
    # acknowledgement / resolution limits, in working days, per level
    "LEVELS": {
        "L1": {"ack_days": 2, "resolve_days": 7},
        "L2": {"ack_days": 5, "resolve_days": 5},
        "L3": {"ack_days": 5, "resolve_days": 5},
    },
    "DEFAULT_LEVEL": "L1",
    "LEVEL_ORDER": ["L1", "L2", "L3"],
    "ESCALATION_INTERVAL_SECONDS": 60,
}

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

HELPDESK_TEAMS_MODE_ENABLED = False
