"""Opt-in, isolated, loopback-only training environment."""

import os
from pathlib import Path

if os.getenv("EAF_STAGE") != "0" or os.getenv("EAF_MODE") != "isolated-demo":
    raise RuntimeError("Demo settings require explicit local development mode")
from settings import *

if HOME.parent.name != "eaf-sandbox" or not (HOME / "demo-only").is_file():
    raise RuntimeError("Refusing a non-demo data directory.")
DATABASES["default"]["NAME"] = HOME / "sandbox.sqlite3"
LOCAL_PORTALS = ("localhost:8100", "127.0.0.1:8101")
SESSION_COOKIE_NAME = "eaf_training"
CSRF_COOKIE_NAME = "eaf_training_csrf"
LANGUAGE_COOKIE_NAME = "eaf_training_lang"
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DEMO = True
