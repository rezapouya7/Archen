# PATH: /Archen/Archen/settings.py
import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse_lazy  # type: ignore

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean environment variable, accepting 1/true/yes/on."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {'1', 'true', 'yes', 'on'}


def _load_env_file() -> None:
    """
    English: Load optional KEY=VALUE overrides from BASE_DIR/.env (git-ignored).

    Secrets (DB password, SECRET_KEY, ...) must not live in the repository.
    Values are only injected when the real environment does not already
    define the variable, so production env vars always win over .env.
    """
    env_path = BASE_DIR / '.env'
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding='utf-8').splitlines():
            line = raw_line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        # Never block startup because of an unreadable .env file.
        pass


_load_env_file()

# ---------------------------------------------------------------------------
# Test-mode detection
#
# Previously this used ``'test' in sys.argv``, which silently broke every
# entry point except ``manage.py test``: ``manage.py check``, pytest and IDE
# runners all fell through to the PostgreSQL branch and crashed with
# "Error loading psycopg2". Detect the test runner properly instead.
# ---------------------------------------------------------------------------
TESTING = (
    'test' in sys.argv
    or 'pytest' in sys.argv[0]
    or 'PYTEST_CURRENT_TEST' in os.environ
    or _env_bool('DJANGO_TESTING')
)

# ---------------------------------------------------------------------------
# Core security settings
# ---------------------------------------------------------------------------
DEBUG = _env_bool('DEBUG', default=True)

# English: the fallback key is for local development only. Production refuses
# to start with it (see the hardening block below).
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-archen-key')

_env_allowed = os.environ.get('ALLOWED_HOSTS')
ALLOWED_HOSTS: list[str] = [h for h in (_env_allowed.split() if _env_allowed else []) if h] or ['*']

# Trust HTTPS scheme from reverse proxies like Cloudflare Tunnel.
# This ensures Django sees requests as secure when X-Forwarded-Proto: https.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# ---------------------------------------------------------------------------
# CSRF trusted origins
#
# The public trycloudflare.com wildcard is a *development tunnel* convenience
# and is therefore only registered when DEBUG is on. In production the list is
# limited to the real domains plus anything supplied via csrf_trusted_origins.
# ---------------------------------------------------------------------------
CSRF_TRUSTED_ORIGINS = [
    'https://archenmobl.com',
    'https://www.archenmobl.com',
]
if DEBUG:
    CSRF_TRUSTED_ORIGINS.append('https://*.trycloudflare.com')

CSRF_TRUSTED_ORIGINS += [o for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split() if o]

# ---------------------------------------------------------------------------
# Production hardening
#
# Applied only when DEBUG is disabled. Fails closed: HTTPS enforcement is on
# unless explicitly opted out for a proxy that cannot send
# X-Forwarded-Proto.
# ---------------------------------------------------------------------------
if not DEBUG:
    # Explicit marker so tests can tell whether the hardening block ran.
    # (Django's test runner forces settings.DEBUG to False, so DEBUG cannot be
    # used as the discriminator.)
    PRODUCTION_HARDENING_APPLIED = True

    # English: fail fast instead of silently running with a weak/generic key.
    if SECRET_KEY.startswith('django-insecure-') or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured(
            "SECRET_KEY is missing or insecure. Set a strong SECRET_KEY "
            "environment variable (or .env entry) in production."
        )

    # English: lock hosts to the known domains unless explicitly provided.
    if not _env_allowed:
        ALLOWED_HOSTS = ['archenmobl.com', 'www.archenmobl.com']

    # English: force HTTPS. This site sits behind a proxy that sends
    # X-Forwarded-Proto (see SECURE_PROXY_SSL_HEADER). Only set
    # SECURE_SSL_REDIRECT=0 if your proxy does NOT send that header,
    # otherwise you get a redirect loop.
    SECURE_SSL_REDIRECT = _env_bool('SECURE_SSL_REDIRECT', default=True)
    # English: start HSTS conservatively (1 day); raise to 31536000 once the
    # HTTPS flow is verified end-to-end.
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '86400'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # HSTS preload stays OFF by default, and this is deliberate: submitting a
    # domain to the preload list is close to irreversible, and it must only
    # happen after HTTPS (including every subdomain) is proven to work.
    # Django 5.1+ raises security.W021 for this, so the check is silenced here
    # rather than in CI, keeping the reason next to the setting.
    SECURE_HSTS_PRELOAD = _env_bool('SECURE_HSTS_PRELOAD', default=False)
    SILENCED_SYSTEM_CHECKS = ['security.W021']
    # English: secure cookies (env override exists only for local plain-HTTP tests).
    SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', default=True)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    CSRF_COOKIE_SECURE = _env_bool('CSRF_COOKIE_SECURE', default=True)
    CSRF_COOKIE_SAMESITE = 'Lax'
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'
    X_FRAME_OPTIONS = 'DENY'
    SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'pwa',
    'users.apps.AccountsConfig',
    'orders',
    'inventory',
    'production_line',
    'jobs',
    'reports',
    'maintenance',
    'accounting',
    'widget_tweaks',
    'django_jalali',
    'csp',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'users.middleware.UserActivityMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'csp.middleware.CSPMiddleware',
]

# ---------------------------------------------------------------------------
# Password validation
#
# Django's defaults are dropped whenever a project sets AUTH_USER_MODEL and
# forgets this setting, which is what happened here. Explicit is better.
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ---------------------------------------------------------------------------
# Content Security Policy (django-csp >= 4.0)
#
# Single policy for both environments. The previous code kept two divergent
# dictionaries and, in DEBUG, swapped them so that NO enforcing header was
# sent at all; the development policy additionally whitelisted CDNs that the
# application never uses and that test_smoke.py asserts are absent.
#
# The audit confirmed there is no eval()/new Function() and no third-party
# CDN reference anywhere in templates/ or static/. 'unsafe-inline' is still
# required because templates currently contain inline <script>/<style>
# blocks; removing it is a separate refactor (see README "Known gaps").
# ---------------------------------------------------------------------------
CONTENT_SECURITY_POLICY = {
    'DIRECTIVES': {
        'default-src': ["'self'"],
        'script-src': ["'self'", "'unsafe-inline'"],
        'style-src': ["'self'", "'unsafe-inline'"],
        'img-src': ["'self'", 'data:', 'blob:'],
        'font-src': ["'self'"],
        'connect-src': ["'self'"],
        'worker-src': ["'self'"],
        'manifest-src': ["'self'"],
        'object-src': ["'none'"],
        'base-uri': ["'self'"],
        'frame-ancestors': ["'none'"],
        'form-action': ["'self'"],
    }
}

# In development, additionally emit a report-only copy so that violations can
# be observed without breaking the local workflow. The enforcing header above
# is still sent, so dev matches production behaviour.
if DEBUG:
    CONTENT_SECURITY_POLICY_REPORT_ONLY = CONTENT_SECURITY_POLICY

ROOT_URLCONF = 'Archen.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'Archen.context_processors.full_name_context',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    }
]

WSGI_APPLICATION = 'Archen.wsgi.application'
ASGI_APPLICATION = 'Archen.asgi.application'

AUTH_USER_MODEL = 'users.CustomUser'

# ---------------------------------------------------------------------------
# Database
#
# Default is PostgreSQL. The test runner and any developer without a local
# PostgreSQL server can force SQLite with DB_ENGINE=sqlite, or simply rely on
# the test-mode detection above.
# ---------------------------------------------------------------------------
_db_engine = os.environ.get('DB_ENGINE', '').strip()
if _db_engine in ('sqlite', 'sqlite3', 'django.db.backends.sqlite3'):
    _db_engine = 'django.db.backends.sqlite3'
elif not _db_engine:
    _db_engine = 'django.db.backends.sqlite3' if TESTING else 'django.db.backends.postgresql'

if _db_engine == 'django.db.backends.sqlite3':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.environ.get('DJANGO_DB_NAME', str(BASE_DIR / 'db.sqlite3')),
        }
    }
else:
    # English comment: generic RDBMS config (PostgreSQL/MySQL) from environment.
    DATABASES = {
        'default': {
            'ENGINE': _db_engine,
            'NAME': os.environ.get('DB_NAME', 'archenmo_db'),
            'USER': os.environ.get('DB_USER', 'archenmo_archenmo'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
            'PORT': os.environ.get('DB_PORT', '5432'),
            # English comment: for managed SSL DBs, allow optional connection options.
            # 'OPTIONS': json.loads(os.environ.get('DB_OPTIONS', '{}')) if needed
        }
    }

LANGUAGE_CODE = 'fa'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
USE_TZ = True

LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

# English: STATIC_URL must be absolute to avoid broken links on nested URLs.
STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files (used in DEBUG for local development and by servers in prod).
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 days

PWA_APP_NAME = 'صنایع چوبی آرچن'
PWA_APP_DESCRIPTION = 'سیستم مدیریت تولید و سفارش‌ها مبلمان'
PWA_APP_THEME_COLOR = '#2365D1'
PWA_APP_BACKGROUND_COLOR = '#92E2DE'
PWA_APP_DISPLAY = 'standalone'
PWA_APP_SCOPE = '/'
PWA_APP_ORIENTATION = 'portrait'
PWA_APP_OFFLINE_PAGE = 'offline.html'  # Offline page template
PWA_SERVICE_WORKER_PATH = BASE_DIR / 'static' / 'serviceworker.js'

PWA_APP_START_URL = '/'
PWA_APP_ICONS = [
    {
        'src': '/static/icons/icon-192x192.png',
        'sizes': '192x192',
        'purpose': 'any maskable',  # prefer maskable; supply transparent assets
    },
    {
        'src': '/static/icons/icon-512x512.png',
        'sizes': '512x512',
        'purpose': 'any maskable',
    },
]
PWA_APP_LANG = 'fa'

LOGIN_URL = reverse_lazy('login')
LOGIN_REDIRECT_URL = reverse_lazy('dashboard')
LOGOUT_REDIRECT_URL = reverse_lazy('login')

# ---------------------------------------------------------------------------
# Logging
#
# Previously nothing was configured, so ``except Exception: pass`` blocks and
# subprocess failures were only visible if someone happened to be watching
# stderr. Errors now reach stderr in every environment.
# ---------------------------------------------------------------------------
_LOG_LEVEL = os.environ.get('DJANGO_LOG_LEVEL', 'INFO').upper()

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{asctime} {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': _LOG_LEVEL,
    },
    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}

# --- Static files: enable WhiteNoise in production for robust static serving ---
# We add the middleware dynamically in production to keep dev friction low.
if not DEBUG:
    # Insert WhiteNoise right after SecurityMiddleware.
    try:
        idx = MIDDLEWARE.index('django.middleware.security.SecurityMiddleware')
        MIDDLEWARE.insert(idx + 1, 'whitenoise.middleware.WhiteNoiseMiddleware')
    except ValueError:
        # Fallback: append if SecurityMiddleware not found (should not happen).
        MIDDLEWARE.append('whitenoise.middleware.WhiteNoiseMiddleware')
    # English: use non-manifest storage to avoid hashed path mismatches on
    # shared hosts and to keep URLs predictable (/static/...).
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {
            'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
        },
    }
else:
    # Keep Django's defaults explicit in development.
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }
