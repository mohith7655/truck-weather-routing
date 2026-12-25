"""
Settings for the whole Django project.

The app has no user accounts and saves nothing between visits, so the database,
login, session and admin parts that Django normally adds are left out.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Secrets come from environment variables, never from the code. On your own PC
# they are kept in backend/.env, which git ignores.
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "rest_framework",
    "trips",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # sends the built React page
    "django.middleware.gzip.GZipMiddleware",  # compresses answers, so they arrive faster
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# On a public server, Django also sends the finished React page, which "npm run build" makes.
WHITENOISE_ROOT = BASE_DIR.parent / "frontend" / "dist"
WHITENOISE_INDEX_FILE = True  # the address / opens index.html
WHITENOISE_IMMUTABLE_FILE_TEST = "^/assets/"  # browsers may keep these files forever

# Nothing is stored, so there is no database.
DATABASES = {}

# Weather and places are remembered in the server's own memory for a while.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# Truck routes come from TomTom when there is a key. Without one, they come from a free
# service that needs no key.
TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")
VALHALLA_URL = os.environ.get("VALHALLA_URL") or "https://valhalla1.openstreetmap.de/route"

REST_FRAMEWORK = {
    # Requests and answers are always JSON, the format React works with.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # There are no logins, so every visitor is treated the same.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    # Each address may ask 120 times a minute, so nobody can use up the free services behind
    # this app. On a hosting service, all visitors can share one address and so this limit.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "120/min"},
}

# Print every problem, so it ends up in the log of the hosting service.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django": {"handlers": []}},
    "root": {"handlers": ["console"]},
}

# All times are worked out in UTC and turned into local time only for display.
TIME_ZONE = "UTC"
USE_TZ = True
