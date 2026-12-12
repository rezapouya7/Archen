# PATH: /Archen/README.md
# Archen — Django Project
Archen is a modular **Django** application tailored for a Persian (fa) locale and the **Asia/Tehran** timezone.  
The codebase follows **PEP 8**, the standard Django project layout, and modern frontend conventions (RTL-friendly).
> **Architecture note:** The **`jobs`** app is now a fully **standalone** application exposed on the dashboard.  
---
## 1) Tech Stack & Requirements
- Python 3.10+
- Django (see requirements.txt)
- Database: SQLite by default (switchable to Postgres/MySQL)
- Node.js (optional, if you manage frontend assets)
---
## 2) Configuration
```bash
# 1) Create & activate a virtual environment
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
# .venv\Scripts\activate

# 2) Install dependencies
pip install -r requirements.txt

# 3) Optional local database overrides
# The project .venv defaults to SQLite; no environment file is required.
# For PostgreSQL overrides, create the ignored .env.local file (never commit it).

# 4) Apply database migrations
python manage.py migrate

# 5) Create an admin user
python manage.py createsuperuser

# 6) Run the development server
python manage.py runserver
```
---
## 3) Quick Start

Key settings to double‑check in `settings.py`:

- `LANGUAGE_CODE = "fa"`
- `TIME_ZONE = "Asia/Tehran"`
- Database (`DATABASES`)
- Static/Media roots if you deploy behind a web server
- `ALLOWED_HOSTS` and security settings for production

If you use a `.env`, ensure the file is **not** committed and is loaded early (via `python-dotenv` or similar).
---
## 4) Project Structure & Apps

Discovered Django apps:

- `accounting`
- `inventory`
- `jobs`
- `maintenance`
- `orders`
- `production_line`
- `reports`
- `users`

---
## 5) Development Tasks

```bash
# Collect static files (if configured)
python manage.py collectstatic --noinput

# Run tests
python manage.py test

# Run linting/formatting (configure to your liking)
# e.g., ruff / flake8 / black
```

**Coding conventions**
- Keep comments **in English** and focused on _what/why_, not on historical change logs.
- Prefer small, well‑named functions and clear separation of concerns inside each app.
---
## 6) Internationalization & RTL

- Default language is Persian (`fa`), templates/components should be **RTL‑friendly**.
- Use Django’s i18n utilities where applicable (`ugettext_lazy`, template `{{% trans %}}`) if you plan for multi‑language.
---
## 7) Deployment Notes (Checklist)

- Set a strong `SECRET_KEY` and never commit it.
- Configure `DEBUG = False` and `ALLOWED_HOSTS`.
- Set proper `STATIC_ROOT`/`MEDIA_ROOT` and serve them via a web server/CDN.
- Use a robust database (e.g., PostgreSQL) and run migrations on deploy.
- Put reverse proxy / HTTPS termination in front (Nginx/Traefik/…).

### Production (Gunicorn + WhiteNoise)

```bash
# Install dependencies
pip install -r requirements.txt

# Migrate and collect static
python manage.py migrate --noinput
python manage.py collectstatic --noinput

# Run Gunicorn (WSGI)
bash scripts/serve_gunicorn.sh 0.0.0.0 8000 3
# Or with Cloudflare Quick Tunnel (no public IP/port needed)
bash scripts/serve_gunicorn_with_tunnel.sh 8000
```

Environment variables for production:
- `DEBUG=0`
- `SECRET_KEY=<strong-secret>` (required — startup fails fast if missing/weak when `DEBUG=0`)
- `ALLOWED_HOSTS="your.domain another.domain"` (defaults to `archenmobl.com www.archenmobl.com` when unset)

Additional production-hardening switches (all applied only when `DEBUG=0`):

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECURE_HSTS_SECONDS` | `86400` | HSTS duration; raise to `31536000` after verifying HTTPS |
| `SECURE_SSL_REDIRECT` | `0` | Set `1` only if your proxy sends `X-Forwarded-Proto` (otherwise the edge/Cloudflare should force HTTPS) |
| `SESSION_COOKIE_SECURE` | `1` | Secure-only session cookie |
| `CSRF_COOKIE_SECURE` | `1` | Secure-only CSRF cookie |

### cPanel / Passenger (Python App)

cPanel creates a server-side virtual environment for the Python application. Use
that environment rather than uploading or reusing the local `.venv`; activate
the path shown by **Setup Python App** in cPanel and install dependencies there.
The host Python version should match the application's configured version.

Set these variables in the cPanel Python application's environment before
restarting it:

```text
DEBUG=0
SECRET_KEY=<fresh strong Django secret>
ALLOWED_HOSTS=archenmobl.com www.archenmobl.com
CSRF_TRUSTED_ORIGINS=https://archenmobl.com https://www.archenmobl.com
DB_ENGINE=django.db.backends.postgresql
DB_NAME=<production database name>
DB_USER=<production database user>
DB_PASSWORD=<production database password>
DB_HOST=<database host>
DB_PORT=5432
SECURE_SSL_REDIRECT=0
SECURE_HSTS_SECONDS=86400
SESSION_COOKIE_SECURE=1
CSRF_COOKIE_SECURE=1
```

Use the actual database values from the host, not local `.env.local` values.
Back up the production database before applying migrations. From the
application root in cPanel Terminal, activate the virtual environment path
shown by cPanel, then run:

```bash
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py migrate --noinput
python manage.py collectstatic --noinput
mkdir -p tmp && touch tmp/restart.txt
```

With TLS terminated by a hosting proxy, `check --deploy` may report W008 while
`SECURE_SSL_REDIRECT=0`; confirm the proxy itself enforces HTTPS. HSTS preload is
intentionally disabled until the domain and all subdomains are verified.

Verify the environment variables point to the existing production database
before running `migrate`; do not run production migrations against the local
SQLite file. In `public_html/.htaccess`, remove any stale
`PassengerAppEnv development` and `PassengerFriendlyErrorPages on` directives.
Finally, restart the application from cPanel and verify login, static assets,
and database-backed pages. These are deployment steps, not proof that the
current cPanel configuration is already correct.

### Tests

```bash
# Runs hermetically on an in-memory SQLite database (no PostgreSQL needed)
python manage.py test
```

### Offline (PWA)
- First online visit installs the Service Worker and precaches essential assets.
- Navigations are network‑first with offline fallback page `/offline/`.
- Local static files are cache‑first; chart assets use network‑first with cached fallback.
- A minimal CSS fallback exists at `static/css/fallback.css` if Tailwind CDN is unavailable.
---
## 8) License

If a `LICENSE` file is present at the repository root, follow its terms.

---

**Maintainers’ note:**  
This README intentionally omits historical change logs; keep future comments succinct and purpose‑driven.
