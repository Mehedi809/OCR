"""Django settings. Everything environment-specific comes from environment variables."""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, "1" if default else "0").strip().lower() in ("1", "true", "yes", "on")


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


DEBUG = env_bool("DEBUG")

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"
    else:
        raise ImproperlyConfigured("Set the SECRET_KEY environment variable (or DEBUG=1 for local development).")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1,.onrender.com")
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "medicines",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
APPEND_SLASH = False  # every API URL is written without a trailing slash

# The frontend proxies /api/* to this service, so CORS is only needed when calling it from another origin.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAdminUser"],  # locked unless a view opens it
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_PAGINATION_CLASS": "medicines.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_THROTTLE_RATES": {
        "scan": os.environ.get("SCAN_RATE", "60/min"),
        "login": os.environ.get("LOGIN_RATE", "10/min"),
    },
}

# ---- Prescription scanner settings ----
MATCH_THRESHOLD = int(os.environ.get("MATCH_THRESHOLD", "75"))  # 0-100, higher = stricter
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
OCR_CONCURRENCY = int(os.environ.get("OCR_CONCURRENCY", "1"))  # simultaneous Tesseract runs (memory!)
# Optional "AI" engine: a vision LLM behind an OpenAI-compatible API (default: Google Gemini's free tier).
# Leave LLM_API_KEY empty to switch it off. The key is a secret: set it only in Render's Environment tab.
LLM_API_KEY = os.environ.get("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").strip()
LLM_MODEL = os.environ.get("LLM_MODEL", "gemini-3.6-flash").strip()
LLM_FALLBACK_MODEL = os.environ.get("LLM_FALLBACK_MODEL", "").strip()  # optional backup model when the main one is overloaded
LLM_RETRIES = int(os.environ.get("LLM_RETRIES", "2"))  # extra tries when the provider says "busy" (503)
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "60"))  # seconds
LLM_MAX_SIDE = int(os.environ.get("LLM_MAX_SIDE", "1600"))  # longest image side sent to the LLM
DATA_UPLOAD_MAX_MEMORY_SIZE =(MAX_UPLOAD_MB + 2) * 1024 * 1024

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}
