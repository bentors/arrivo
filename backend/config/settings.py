import os
from pathlib import Path

import sentry_sdk
from celery.schedules import crontab
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY is required when DJANGO_DEBUG is not 1")
    SECRET_KEY = "dev-only-insecure-key"  # noqa: S105

FERNET_KEY = os.environ.get("ARRIVO_FERNET_KEY", "")
if not FERNET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("ARRIVO_FERNET_KEY is required when DJANGO_DEBUG is not 1")
    FERNET_KEY = "xlp9jASZVgkBFTivBXMS9jXX3rmu3mEWnDZlmK8PUao="  # noqa: S105
if not DEBUG:
    try:
        Fernet(FERNET_KEY)
    except ValueError as exc:  # binascii.Error is a ValueError
        raise ImproperlyConfigured("ARRIVO_FERNET_KEY is not a valid Fernet key") from exc

ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "accounts",
    "tenancy",
    "stores",
    "ingestion",
    "orders",
    "sla",
    "alerts",
    "rest_framework",
    "drf_spectacular",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]

STATIC_URL = "static/"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DB_CREDENTIALS = {
    "owner": {
        "USER": os.environ.get("POSTGRES_OWNER_USER", "arrivo_owner"),
        "PASSWORD": os.environ.get("POSTGRES_OWNER_PASSWORD", "arrivo_owner"),
    },
    "app": {
        "USER": os.environ.get("POSTGRES_APP_USER", "arrivo_app"),
        "PASSWORD": os.environ.get("POSTGRES_APP_PASSWORD", "arrivo_app"),
    },
}

# The owner role migrates (make migrate sets DB_ROLE=owner); the app role serves requests.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_APP_DB", "arrivo"),
        **DB_CREDENTIALS[os.environ.get("DB_ROLE", "app")],
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "ATOMIC_REQUESTS": True,
        "OPTIONS": {"connect_timeout": 5},
    }
}

AUTH_USER_MODEL = "accounts.User"

FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173").rstrip("/")

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")

CELERY_BROKER_URL = REDIS_URL

# Shared by all gunicorn workers (throttle counters); db 1, the Celery broker uses db 0.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": os.environ.get("REDIS_CACHE_URL", "redis://redis:6379/1"),
    }
}
DEMO_RESET = os.environ.get("ARRIVO_DEMO_RESET", "0") == "1"
CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "0") == "1"

SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 3600
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]

EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
EMAIL_TIMEOUT = 20
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
DEFAULT_FROM_EMAIL = os.environ.get("DJANGO_DEFAULT_FROM_EMAIL", "Arrivo <no-reply@arrivo.local>")

_V = "django.contrib.auth.password_validation"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"{_V}.UserAttributeSimilarityValidator"},
    {"NAME": f"{_V}.MinimumLengthValidator"},
    {"NAME": f"{_V}.CommonPasswordValidator"},
    {"NAME": f"{_V}.NumericPasswordValidator"},
]

NUM_PROXIES = int(os.environ.get("DJANGO_NUM_PROXIES") or "0")
if not DEBUG and not NUM_PROXIES:
    # without it X-Forwarded-For is client-controlled and the per-IP throttles can be bypassed
    raise ImproperlyConfigured("DJANGO_NUM_PROXIES must be >= 1 when DJANGO_DEBUG is not 1")

REST_FRAMEWORK = {
    # Behind the reverse proxy; None keeps dev (no proxy) reading REMOTE_ADDR.
    "NUM_PROXIES": NUM_PROXIES or None,
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "password_reset": "5/min",
        "invite": "10/min",
        "events": "600/min",
        "events_auth_fail": "20/min",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "requeue-pending-events": {
        "task": "ingestion.tasks.requeue_pending_events",
        "schedule": crontab(minute="*/10"),
    },
    "purge-old-events": {
        "task": "ingestion.tasks.purge_old_events",
        "schedule": crontab(hour=3, minute=30),
    },
    "refresh-open-clocks": {
        "task": "sla.tasks.refresh_open_clocks",
        "schedule": crontab(minute="*/15"),
    },
    "send-alert-emails": {
        "task": "alerts.tasks.send_alert_emails",
        "schedule": crontab(minute=5),
    },
    "reset-demo": {"task": "accounts.tasks.reset_demo", "schedule": crontab(hour=4, minute=0)},
}
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SPECTACULAR_SETTINGS = {
    "TITLE": "Arrivo API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "HealthStateEnum": "config.health.STATES",
        "ClockStatusEnum": "sla.models.ClockStatus",
    },
}

if os.environ.get("SENTRY_DSN"):
    sentry_sdk.init(
        dsn=os.environ["SENTRY_DSN"],
        integrations=[DjangoIntegration(), CeleryIntegration()],
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "stack_frame_variables": False,
        },
        traces_sample_rate=0.05,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
    )
