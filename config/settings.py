import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


BASE_DIR = Path(__file__).resolve().parent.parent


def required_env(name):
    value = os.getenv(name)
    if not value:
        raise ImproperlyConfigured(f"{name} must be set")
    return value


def explicit_list(name, default=""):
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


SECRET_KEY = required_env("DJANGO_SECRET_KEY")
DEBUG = os.getenv("DJANGO_DEBUG") == "1"
CLAMAV_HOST = os.getenv("CLAMAV_HOST", "")
CLAMAV_PORT = int(os.getenv("CLAMAV_PORT", "3310"))
ADMIN_ENTRY_PATH = os.getenv("ADMIN_ENTRY_PATH", "")
ALLOWED_HOSTS = explicit_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = explicit_list("DJANGO_CSRF_TRUSTED_ORIGINS")
SECURE_COOKIES = os.getenv("DJANGO_SECURE_COOKIES", "1") != "0"
TRUST_PROXY = os.getenv("DJANGO_TRUST_PROXY") == "1"
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "apps.accounts.admin_views.csrf_failure"
DEFAULT_EXCEPTION_REPORTER_FILTER = "config.logging_filters.SafeTicketingReporterFilter"
if TRUST_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django_daisy",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.forms",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "apps.accounts",
    "apps.faq",
    "apps.directory",
    "apps.tickets",
    "apps.notifications",
    "apps.audit",
]
AUTH_USER_MODEL = "accounts.User"
DEFAULT_ADMIN_SITE_CLASS = "config.admin_site.TicketingAdminSite"

MIDDLEWARE = [
    "apps.accounts.admin_entry.MaskAdminEntry",
    "config.response_security.PrivateApiResponses",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.admin_entry.GateDjangoAdmin",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact_entry": {"()": "config.logging_filters.RedactAdminEntry"}},
    "handlers": {
        "redacted_console": {"class": "logging.StreamHandler", "filters": ["redact_entry"]},
    },
    "loggers": {
        "django": {"handlers": ["redacted_console"], "level": "INFO", "propagate": False},
        "django.server": {"handlers": ["redacted_console"], "level": "INFO", "propagate": False},
    },
}

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "config" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "ticketing"),
        "USER": os.getenv("POSTGRES_USER", "ticketing"),
        "PASSWORD": required_env("POSTGRES_PASSWORD"),
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
        "OPTIONS": {"connect_timeout": 5},
    },
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{validator}"}
    for validator in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DAISY_SETTINGS = {
    "SITE_TITLE": "مدیریت پشتیبانی",
    "SITE_HEADER": "سامانهٔ پشتیبانی دانشگاه",
    "SITE_LOGO": "",
    "DEFAULT_THEME": "light",
    "DEFAULT_THEME_DARK": "dark",
    "THEME_LIST": [{"name": "روشن", "value": "light"}, {"name": "تیره", "value": "dark"}],
    "EXTRA_STYLES": [f"{STATIC_URL}accounts/admin-theme.css"],
    "DONT_SUPPORT_ME": True,
    "X_FRAME_OPTIONS": "DENY",
    "APPS_REORDER": {
        "token_blacklist": {"name": "مدیریت توکن‌ها", "icon": "fa-solid fa-key"},
        "tickets": {"name": "تیکت‌ها", "icon": "fa-solid fa-ticket", "priority": 60},
        "faq": {"name": "پایگاه دانش", "icon": "fa-solid fa-book-open", "priority": 50},
        "directory": {"name": "ساختار پشتیبانی", "icon": "fa-solid fa-sitemap", "priority": 40},
        "accounts": {"name": "حساب‌ها", "icon": "fa-solid fa-users", "priority": 30},
        "notifications": {"name": "اعلان‌ها", "icon": "fa-solid fa-bell", "priority": 20},
        "audit": {"name": "گزارش عملیات", "icon": "fa-solid fa-clipboard-list", "priority": 10},
    },
}
MEDIA_ROOT = BASE_DIR / "media"
FAQ_MAX_ATTACHMENT_BYTES = int(os.getenv("FAQ_MAX_ATTACHMENT_BYTES", "10485760"))
FAQ_MAX_ATTACHMENTS = int(os.getenv("FAQ_MAX_ATTACHMENTS", "4"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.staticfiles.TicketingStaticFilesStorage"},
}
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.authentication.AccountJWTAuthentication"],
    "EXCEPTION_HANDLER": "config.api_errors.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}
SIMPLE_JWT = {
    "SIGNING_KEY": required_env("DJANGO_JWT_SECRET"),
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "CHECK_REVOKE_TOKEN": True,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "University Ticketing API",
    "DESCRIPTION": (
        "Interactive documentation for the university ticketing system. To try the API without signing in, "
        "run `GET /api/v1/health/` or `GET /api/v1/faq/posts/featured/`.\n\n"
        "For protected endpoints, enter a JWT access token under **Authorize**. "
        "Cookie-based requests may also require the `X-CSRFToken` header.\n\n"
        "Paginated responses return records in `results`, the total in `count`, and page links in "
        "`next` and `previous`. Use `multipart/form-data` to upload attachments."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["apps.accounts.permissions.CanReadApiSchema"],
    "SERVE_AUTHENTICATION": [
        "rest_framework.authentication.SessionAuthentication",
        "apps.accounts.authentication.AccountJWTAuthentication",
    ],
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "config.schema_docs.document_operations",
    ],
    "ENUM_NAME_OVERRIDES": {
        "AccountRole": "apps.accounts.models.Role",
        "TicketPriority": "apps.tickets.models.Priority",
        "TicketStatus": "apps.tickets.models.Status",
        "StudentLoginType": [("STUDENT", "Student")],
        "SupporterLoginType": [("SUPPORTER", "Supporter")],
    },
}
