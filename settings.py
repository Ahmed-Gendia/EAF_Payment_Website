import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
HOME = Path(os.environ["EAF_HOME"]).resolve()
assert BASE not in HOME.parents and HOME != BASE
SECRET_KEY = (HOME / "secret").read_text().strip()
KEY = (HOME / "key").read_bytes()
STAGE = os.getenv("EAF_STAGE") == "1"
ALLOWED_HOSTS = (
    ["localhost", "127.0.0.1"]
    if not STAGE
    else [os.environ["PUBLIC_HOST"], os.environ["STAFF_HOST"]]
)
LOCAL_PORTALS = ("localhost:8000", "127.0.0.1:8001")
ROOT_URLCONF = "registry.views"
INSTALLED_APPS = [
    "django.contrib." + x
    for x in ["admin", "auth", "contenttypes", "sessions", "messages", "staticfiles"]
] + ["registry"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "registry.guard.PortalLocale",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "registry.guard.Gate",
]
TEMPLATES = [
    dict(
        BACKEND="django.template.backends.django.DjangoTemplates",
        DIRS=[BASE / "templates"],
        APP_DIRS=True,
        OPTIONS={
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "registry.guard.context",
            ]
        },
    )
]
DATABASES = {
    "default": dict(
        ENGINE="django.db.backends.sqlite3",
        NAME=HOME / "registry.sqlite3",
        OPTIONS={"transaction_mode": "IMMEDIATE", "timeout": 20},
    )
}
if STAGE:
    DATABASES["default"] = dict(
        ENGINE="django.db.backends.postgresql",
        NAME=os.environ["PGDATABASE"],
        OPTIONS={"sslmode": "verify-full"},
    )
TIME_ZONE = "Africa/Cairo"
USE_TZ = True
LANGUAGE_CODE = "ar"
LANGUAGES = [("ar", "العربية"), ("en", "English")]
STATIC_URL = "/static/"
STATIC_ROOT = HOME / "static"
STATICFILES_DIRS = [BASE / "assets"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "registry.User"
SESSION_COOKIE_AGE = 8 * 3600  # Server checks role limits on every request.
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Strict"
SECURE_SSL_REDIRECT = CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE = STAGE
SECURE_HSTS_SECONDS = 31536000 if STAGE else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + c}
    for c in [
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
        "UserAttributeSimilarityValidator",
    ]
]
DATA_UPLOAD_MAX_NUMBER_FILES = 25
FILE_UPLOAD_MAX_MEMORY_SIZE = 8388608
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("SMTP_HOST", "localhost")
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("SMTP_FROM", "")

BANK_CONFIRMED = os.getenv("EAF_BANK_CONFIRMED") == "1"
if STAGE:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_NAME = "__Host-eaf-session"
    CSRF_COOKIE_NAME = "__Host-eaf-csrf"
    SESSION_COOKIE_HTTPONLY = True
    SECURE_REFERRER_POLICY = "same-origin"
    FILE_UPLOAD_TEMP_DIR = str(HOME / "private-tmp")
    if not os.environ.get("SCANNER") or ALLOWED_HOSTS[0] == ALLOWED_HOSTS[1]:
        raise RuntimeError("Configure separate hosts and a file scanner")
