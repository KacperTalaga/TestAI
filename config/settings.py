"""Ustawienia projektu-sandboxa hurtowni materiałów budowlanych.

Konfiguracja środowiskowa pochodzi z pliku .env (wzorzec: .env.example).
Wartości domyślne pozwalają uruchomić sandbox bez żadnego .env.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def zmienna_logiczna(nazwa, domyslna):
    """Odczytuje zmienną środowiskową jako wartość logiczną."""
    return os.environ.get(nazwa, domyslna).strip().lower() in {"1", "true", "yes", "on"}


def zmienna_listowa(nazwa, domyslna):
    """Odczytuje zmienną środowiskową jako listę rozdzieloną przecinkami."""
    return [
        element.strip()
        for element in os.environ.get(nazwa, domyslna).split(",")
        if element.strip()
    ]


# Fallback pozwala odpalić sandbox bez .env — poza sandboxem ustaw DJANGO_SECRET_KEY.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY", "django-insecure-sandbox-hurtownia-key-do-testow"
)
DEBUG = zmienna_logiczna("DJANGO_DEBUG", "true")
ALLOWED_HOSTS = zmienna_listowa("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "sklep",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / os.environ.get("DJANGO_DB_NAME", "db.sqlite3"),
    }
}

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "pl"
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
