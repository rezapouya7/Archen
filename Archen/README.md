# PATH: /Archen/README.md
# Archen — Django Project
Archen is a modular **Django** application tailored for a Persian (fa) locale and the **Asia/Tehran** timezone.  
The codebase follows **PEP 8**, the standard Django project layout, and modern frontend conventions (RTL-friendly).
> **Architecture note:** The **`jobs`** app is now a fully **standalone** application exposed on the dashboard.  
---
## 1) Tech Stack & Requirements
- Python 3.10–3.12
- Django 5.2 LTS (pinned in `requirements.txt`; see the migration note below)
- Database: PostgreSQL by default, SQLite for tests and local work
  (`DB_ENGINE=sqlite`). MySQL is not tested.
- Node.js 18+ (only if you rebuild the Tailwind bundle)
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

# 3) Configure environment variables
cp .env.example .env      # then edit it; .env is git-ignored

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

# Run the test suite (hermetic: uses SQLite automatically)
python manage.py test

# Run with SQLite locally instead of PostgreSQL
DB_ENGINE=sqlite python manage.py migrate
DB_ENGINE=sqlite python manage.py runserver

# Lint (config lives in ruff.toml)
pip install -r requirements-dev.txt
ruff check .

# Type-check (config lives in mypy.ini; run from this directory)
mypy --config-file mypy.ini .

# Production configuration gate — must be warning-free
DEBUG=0 SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(64))')" \
  python manage.py check --deploy --fail-level WARNING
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
## 8) Testing

```bash
python manage.py test
```

The suite runs hermetically on SQLite — no PostgreSQL server required.

| Test module | Guards against |
| --- | --- |
| `Archen/tests/test_authorization.py` | A view shipping without a role check (privilege escalation) |
| `Archen/tests/test_read_only_requests.py` | GET requests writing to business data |
| `Archen/tests/test_maintenance_restore.py` | A failed backup restore deleting rows |
| `Archen/tests/test_security_settings.py` | CSP / HTTPS / password-validator regressions |
| `Archen/tests/test_login_privacy.py` | The login page enumerating user accounts |
| `Archen/tests/test_qr_endpoint.py` | Markup injection through the public QR endpoint |
| `Archen/tests/test_production_stock.py` | Atomic stock increments and rollbacks |
| `Archen/tests/test_inventory_bom.py` | BOM creation/update semantics |
| `Archen/tests/test_smoke.py` | Main pages rendering for a manager |

Run the production configuration gate separately, because it needs
`DEBUG=0`:

```bash
DEBUG=0 SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(64))')" \
  python manage.py test Archen.tests.test_security_settings
```

## 9) Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- `ruff check .`
- `manage.py check`
- `makemigrations --check --dry-run` (schema drift)
- the full test suite on Python 3.10, 3.11 and 3.12
- a `DEBUG=0` job running `manage.py check --deploy --fail-level WARNING`
  plus the security tests
- a guard that fails if private keys or hosting directories become tracked

## 10) Known gaps / follow-ups

Known and deliberate, so they are not rediscovered as surprises:

- **CSP still allows `'unsafe-inline'`.** Templates contain inline `<script>`
  and `<style>` blocks. Removing the allowance requires moving those into
  static files and switching to a `nonce`-based policy from django-csp.
  `'unsafe-eval'` has already been removed — nothing in the codebase used it.
- **The order status is derived on read, persisted by a command.** Statuses are
  computed with `effective_status(..., persist=False)`; run
  `python manage.py sync_order_status` on a schedule so the stored column does
  not drift. Read paths deliberately never write (see
  `test_read_only_requests`).
- **Session length is 14 days.** `SESSION_COOKIE_AGE` is unchanged; consider
  shortening it for accounts that only operate the workshop line.
- **`except Exception` is still used heavily** (orders 67×, production_line
  41×). Most wrap a single risky call, but they hide real bugs. Narrow them as
  the surrounding code is touched.
- **`inventory` list views build `parts_by_model` by looping models.** It is
  one query per model; use `prefetch_related` plus a single aggregate if
  catalogues grow.

## 11) License

MIT — see `LICENSE` at the repository root.

---

**Maintainers’ note:**
This README intentionally omits historical change logs; keep future comments
succinct and purpose-driven.
