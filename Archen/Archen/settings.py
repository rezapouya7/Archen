# PATH: /Archen/Archen/settings.py
import os
import sys
from pathlib import Path
from django.urls import reverse_lazy  # type: ignore
# import locale
# import jdatetime

BASE_DIR = Path(__file__).resolve().parent.parent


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

# NOTE: In production, SECRET_KEY must come from environment for security.
# English comment: Prefer to set SECRET_KEY via environment; fallback is for local dev only.
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-archen-key')

# English comment: DEBUG defaults to True for dev; set DEBUG=0/false in production.
DEBUG = str(os.environ.get('DEBUG', '1')).lower() in {'1', 'true', 'yes'}

# English comment: Allow all in dev; in production set ALLOWED_HOSTS from env.
_env_allowed = os.environ.get('ALLOWED_HOSTS')
ALLOWED_HOSTS: list[str] = (
    [h for h in (_env_allowed.split() if _env_allowed else ['*']) if h]
)
# Trust HTTPS scheme from reverse proxies like Cloudflare Tunnel
# This ensures Django sees requests as secure when X-Forwarded-Proto: https
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
# Allow CSRF for Cloudflare Quick Tunnel URLs
# (e.g., https://<rand>.trycloudflare.com)
# NOTE: Keep this broad only for development; restrict in production.
CSRF_TRUSTED_ORIGINS = [
    'https://*.trycloudflare.com',
    'https://archenmobl.com',
    'https://www.archenmobl.com',
]
# CSRF_TRUSTED_ORIGINS = ['http://192.168.31.114:8000']  # Actual computer IP

# ---------------------------------------------------------------------------
# Production hardening — applied only when DEBUG is explicitly disabled.
# ---------------------------------------------------------------------------
if not DEBUG:
    from django.core.exceptions import ImproperlyConfigured

    # English: Fail fast instead of silently running with a weak/generic key.
    if SECRET_KEY.startswith('django-insecure-') or len(SECRET_KEY) < 50:
        raise ImproperlyConfigured(
            "SECRET_KEY is missing or insecure. Set a strong SECRET_KEY "
            "environment variable (or .env entry) in production."
        )

    # English: Lock hosts to the known domains unless explicitly provided
    # via the ALLOWED_HOSTS environment variable.
    if not _env_allowed:
        ALLOWED_HOSTS = ['archenmobl.com', 'www.archenmobl.com']

    # English: Force HTTPS in production. The site sits behind a proxy that
    # sends X-Forwarded-Proto (see SECURE_PROXY_SSL_HEADER above). If your
    # proxy does NOT send that header, set SECURE_SSL_REDIRECT=0 to avoid a
    # redirect loop. Default is off (opt-in) because a misconfigured proxy
    # would otherwise loop; Cloudflare/edge can already force HTTPS.
    SECURE_SSL_REDIRECT = str(os.environ.get('SECURE_SSL_REDIRECT', '0')).lower() in {'1', 'true', 'yes'}
    # English: Start HSTS conservatively (1 day); raise to 31536000 once the
    # HTTPS flow is verified end-to-end. Enable preload only later.
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '86400'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False
    # English: Secure cookies (env override exists only for local plain-HTTP tests).
    SESSION_COOKIE_SECURE = str(os.environ.get('SESSION_COOKIE_SECURE', '1')).lower() in {'1', 'true', 'yes'}
    SESSION_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SECURE = str(os.environ.get('CSRF_COOKIE_SECURE', '1')).lower() in {'1', 'true', 'yes'}
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'
    X_FRAME_OPTIONS = 'DENY'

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

# Content Security Policy settings for django-csp >= 4.0
CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        # Allow inline/eval in DEBUG for Tailwind CDN convenience (not for strict prod)
        # NOTE: We keep the two CDN hosts here so first-run can populate SW cache.
        "script-src": ["'self'", "'unsafe-inline'", "'unsafe-eval'", "cdn.tailwindcss.com", "code.jquery.com"],
        "style-src": ["'self'", "'unsafe-inline'", "code.jquery.com"],
        "img-src":    ["'self'", "data:", "blob:"],
        "connect-src": ["'self'"],
        "worker-src": ["'self'"],       # For the service worker
        "manifest-src": ["'self'"],     # For manifest.json
    }
}

# django-csp 3.x/4.x compatible explicit settings (keeps current behavior)
# Removed legacy CSP_* variables to comply with django-csp >= 4.0

ROOT_URLCONF = 'Archen.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / "templates"],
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

# English comment: Default DB is PostgreSQL. Can be overridden with env vars for SQLite/MySQL.
# English: Tests default to SQLite so `manage.py test` runs hermetically on
# any machine without a PostgreSQL server available.
if os.environ.get('DB_ENGINE'):
    _db_engine = os.environ['DB_ENGINE']
elif 'test' in sys.argv:
    _db_engine = 'django.db.backends.sqlite3'
else:
    _db_engine = 'django.db.backends.postgresql'
if _db_engine == 'django.db.backends.sqlite3':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': os.environ.get('DJANGO_DB_NAME', str(BASE_DIR / 'db.sqlite3')),
        }
    }
else:
    # English comment: Generic RDBMS config (PostgreSQL/MySQL) from environment.
    DATABASES = {
        'default': {
            'ENGINE': _db_engine, 
            'NAME': os.environ.get('DB_NAME','archenmo_db'),
            'USER': os.environ.get('DB_USER','archenmo_archenmo'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST','127.0.0.1'),
            'PORT': os.environ.get('DB_PORT','5432'),
            # English comment: For managed SSL DBs, allow optional connection options.
            # 'OPTIONS': json.loads(os.environ.get('DB_OPTIONS', '{}')) if needed
        }
    }

LANGUAGE_CODE = 'fa'
TIME_ZONE = 'Asia/Tehran'
USE_I18N = True
# NOTE: USE_L10N was removed — deprecated since Django 4.0 and always enabled
# (localized formatting is on whenever USE_I18N is True).
USE_TZ = True

LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

# English: STATIC_URL must be absolute to avoid broken links on nested URLs
STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / "static",
]
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files (used in DEBUG for local development and by servers in prod)
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 days

PWA_APP_NAME = 'صنایع چوبی آرچن'
PWA_APP_DESCRIPTION = "سیستم مدیریت تولید و سفارش‌ها مبلمان"
PWA_APP_THEME_COLOR = '#2365D1'
PWA_APP_BACKGROUND_COLOR = "#92E2DE"
PWA_APP_DISPLAY = 'standalone'
PWA_APP_SCOPE = '/'
PWA_APP_ORIENTATION = 'portrait'
PWA_APP_OFFLINE_PAGE = 'offline.html'  # Offline page template
PWA_SERVICE_WORKER_PATH = BASE_DIR / "static" / "serviceworker.js"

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
    }
]
PWA_APP_LANG = 'fa'

LOGIN_URL = reverse_lazy("login")          
LOGIN_REDIRECT_URL = reverse_lazy("dashboard")
LOGOUT_REDIRECT_URL = reverse_lazy("login")


# In production, tighten CSP (drop unsafe-inline/eval and external CDNs).
# In DEBUG, send report-only header using new v4 setting name.
if DEBUG:
    # Use report-only so development isn't blocked by CSP
    CONTENT_SECURITY_POLICY_REPORT_ONLY = CONTENT_SECURITY_POLICY
    CONTENT_SECURITY_POLICY = None
else:
    # Production: allow inline for compatibility with current templates and jQuery UI
    # English: If you later refactor to external JS/CSS files, you can tighten CSP.
    CONTENT_SECURITY_POLICY = {
        "DIRECTIVES": {
            "default-src": ["'self'"],
            "script-src": ["'self'", "'unsafe-inline'", "'unsafe-eval'"],
            "style-src": ["'self'", "'unsafe-inline'"],
            "img-src":    ["'self'", "data:"],
            "connect-src": ["'self'"],
            "worker-src": ["'self'"],
            "manifest-src": ["'self'"],
        }
    }

# --- Static files: enable WhiteNoise in production for robust static serving ---
# We add the middleware dynamically in production to keep dev friction low.
if not DEBUG:
    # Insert WhiteNoise right after SecurityMiddleware
    try:
        idx = MIDDLEWARE.index('django.middleware.security.SecurityMiddleware')
        MIDDLEWARE.insert(idx + 1, 'whitenoise.middleware.WhiteNoiseMiddleware')
    except ValueError:
        # Fallback: append if SecurityMiddleware not found (should not happen)
        MIDDLEWARE.append('whitenoise.middleware.WhiteNoiseMiddleware')
    # English: Use non-manifest storage to avoid hashed path mismatches on shared hosts
    # and to keep URLs predictable (/static/...). Enable gzip/brotli via WhiteNoise.
    # Modern Django >= 4.2 STORAGES setting (replaces deprecated STATICFILES_STORAGE).
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }
else:
    # Keep Django's defaults explicit in development.
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
