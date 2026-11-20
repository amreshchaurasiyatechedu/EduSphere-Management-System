import os

os.environ.setdefault("SECRET_KEY", "test-only-key-not-for-production")

from .settings import *

import os

SECRET_KEY = "test-only-key-not-for-production"
DEBUG = True
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("EDUSPHERE_TEST_DB_PATH", ":memory:"),
    }
}
