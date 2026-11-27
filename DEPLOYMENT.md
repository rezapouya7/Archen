# DEPLOYMENT.md — Archen

Operational notes for the cPanel/CloudLinux + Passenger deployment at
`archenmobl.com`. These notes live in the repository so the next person does
not have to reverse-engineer the hosting layout.

---

## 1. CRITICAL: rotate the leaked TLS keys first

This repository previously tracked the account home directory, including:

```
ssl/keys/b5f9d_*.key
ssl/keys/be368_*.key
ssl/certs/*.crt
mail/, logs/, access-logs/, tmp/, passenger.log
```

Two RSA **private keys** for the `*.archenmobl.com` wildcard certificate were
committed to a **public** GitHub repository. Removing the files from the
working tree does not help anyone: the keys were public and must be treated as
compromised.

Do this in order:

1. **Reissue the certificates** in cPanel (SSL/TLS Status → Run AutoSSL, or
   install a fresh certificate). This generates a new key pair.
2. **Confirm the old keys are no longer referenced.** In cPanel, check
   SSL/TLS → Installed SSL/TLS certificates, and verify
   `ssl/ssl.db` points at the new certificate.
3. **Then** purge the files from Git history. Because `main` is public, the
   history rewrite is not optional if you also want the secrets gone from
   clones and forks:

   ```bash
   pip install git-filter-repo
   git filter-repo --invert-paths \
       --path ssl --path mail --path logs --path access-logs \
       --path tmp --path etc --path public_html --path www \
       --path passenger.log \
       --path Archen/node_modules --path Archen/staticfiles
   git push --force-with-lease origin main
   ```

4. **Invalidate anything else those credentials could reach.** The mailbox
   metadata and access logs were also public; consider whether any passwords
   appeared in `logs/` or `access-logs/` query strings.
5. Rotate `SECRET_KEY`, the database password and any API tokens that were
   ever stored in `.env` on that host.

Until step 1 is done, treat the domain as impersonatable.

---

## 2. Why the home directory is not in Git

`/home/archenmo` is a cPanel account home. It contains Dovecot mail indexes,
Passenger logs, web-analytics HTML, PHP session files (`tmp/sess_*` — which
hold live phpMyAdmin tokens) and the SSL private keys above.

Only the Django project belongs in version control:

```
Archen/                <- the Django project (manage.py lives here)
```

The hosting directories are now listed in `.gitignore` and must stay out.
If you need to version the deployment configuration (`.htaccess`,
Passenger settings), copy the *relevant lines* into this document or a small
`deploy/` folder — never the whole account tree.

### Passenger configuration (for reference)

`public_html/.htaccess` currently contains:

```apache
PassengerAppRoot "/home/archenmo/Archen"
PassengerBaseURI "/"
PassengerPython "/home/archenmo/virtualenv/Archen/3.11/bin/python"
PassengerAppLogFile "/home/archenmo/passenger.log"
```

`passenger_wsgi.py` delegates to `Archen/wsgi.py` so there is a single WSGI
entry point.

---

## 3. Deploying a release

```bash
cd ~/Archen

# 1) Activate the virtualenv Passenger uses
source ~/virtualenv/Archen/3.11/bin/activate

# 2) Install dependencies
pip install -r requirements.txt

# 3) Apply migrations and collect static files
python manage.py migrate --noinput
python manage.py collectstatic --noinput

# 4) Restart the app
mkdir -p ~/tmp
touch ~/tmp/restart.txt
```

`staticfiles/` and `node_modules/` are build artifacts and are git-ignored;
generate them on the server (or in CI) rather than committing them.

### Required environment variables

Set these in cPanel → Setup Python App → Environment variables (or in
`~/Archen/.env`, which loads at startup but must be `chmod 600`):

| Variable | Required | Notes |
| --- | --- | --- |
| `DEBUG` | yes | `0` in production |
| `SECRET_KEY` | yes | Must be ≥ 50 chars and not start with `django-insecure-`; startup aborts otherwise |
| `ALLOWED_HOSTS` | no | Defaults to `archenmobl.com www.archenmobl.com` |
| `DB_NAME` / `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` | yes | PostgreSQL |
| `DJANGO_ADMIN_PASSWORD` | first deploy | Password for the bootstrap `Administrator` account |
| `SECURE_SSL_REDIRECT` | no | Defaults to `1`; set `0` **only** if the proxy does not send `X-Forwarded-Proto` |
| `SECURE_HSTS_SECONDS` | no | Defaults to `86400`; raise to `31536000` after verifying HTTPS |

---

## 4. Post-deploy verification

Run these after every deploy. They catch the failure modes that this
repository has actually hit.

```bash
# 1) Production configuration is warning-free
DEBUG=0 python manage.py check --deploy --fail-level WARNING

# 2) No schema drift
python manage.py makemigrations --check --dry-run

# 3) Test suite
python manage.py test

# 4) Watch the log while hitting the site
tail -f ~/passenger.log
```

Manual checks:

- [ ] `https://archenmobl.com/users/login/` shows a **username text box**, not
      a dropdown of user names.
- [ ] A workshop account (`painting_master`) gets **403** on `/orders/`.
- [ ] Response headers include `Content-Security-Policy` with no
      `unsafe-eval`, and `Strict-Transport-Security`.
- [ ] `git ls-files | grep -E '\.(key|pem)$'` prints nothing.

---

## 5. Backups

The maintenance app offers two mechanisms, with different risk profiles:

| Mechanism | Endpoint | Notes |
| --- | --- | --- |
| Full PostgreSQL dump | `/maintenance/backup/` | Uses `pg_dump`; restore with `/maintenance/restore/` (`pg_restore --clean`) |
| Per-app JSON dump | `/maintenance/backup/<app>/` | Uses Django `dumpdata`; restore with `/maintenance/restore/<app>/` |

Both are restricted to the superuser account. Per-app restores run inside a
transaction and roll back on failure (a malformed upload must never leave a
table emptied) — this is covered by `Archen/tests/test_maintenance_restore.py`.

Take a full `pg_dump` before any per-app restore. The per-app restore deletes
rows in the target app when `clear_before=1` is submitted.

---

## 6. Known operational gaps

- `staticfiles/` is served by WhiteNoise in production. After changing CSS you
  must re-run `collectstatic`, otherwise clients keep the old bundle.
- The PWA service worker caches aggressively. Bump `CACHE_NAME` in
  `static/serviceworker.js` whenever you ship asset changes that must appear
  immediately.
- `node_modules/` is not deployed; `static/css/app.min.css` must be committed
  (it is) or rebuilt on the server with `npm ci && npm run build:css`.
