"""Development settings for local engineering and testing."""

import dj_database_url
from decouple import Csv, config

from mysite.settings import *  # noqa: F401, F403

SECRET_KEY = config(
    "SECRET_KEY",
    default="django-insecure-local-dev-key-change-me-before-production",
)
DEBUG = config("DEBUG", default=True, cast=bool)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="127.0.0.1,localhost", cast=Csv())

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=0,
    )
}

EMAIL_BACKEND = config(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.console.EmailBackend",
)

WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
