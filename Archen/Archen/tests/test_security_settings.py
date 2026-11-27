# PATH: /Archen/Archen/tests/test_security_settings.py
"""
Security-configuration assertions.

These run in CI twice: as normal tests (DEBUG=True defaults) and via the
"production security gates" job, which sets ``DEBUG=0``. They must therefore
pass in both modes and assert the *effective* values.

Rationale: the project previously disabled its enforcing CSP header entirely
in development and kept two divergent policy dictionaries, so nothing verified
what production actually sent.
"""

import os

from django.conf import settings
from django.test import Client, TestCase


class ContentSecurityPolicyTests(TestCase):
    def test_policy_is_defined(self):
        self.assertTrue(settings.CONTENT_SECURITY_POLICY,
                        'CONTENT_SECURITY_POLICY must never be read as None')

    def test_directives_are_present(self):
        directives = settings.CONTENT_SECURITY_POLICY['DIRECTIVES']
        for name in ('default-src', 'script-src', 'style-src', 'img-src',
                     'object-src', 'base-uri', 'frame-ancestors'):
            with self.subTest(directive=name):
                self.assertIn(name, directives)

    def test_no_unsafe_eval(self):
        joined = str(settings.CONTENT_SECURITY_POLICY)
        self.assertNotIn('unsafe-eval', joined,
                         "'unsafe-eval' is not needed: no template uses eval()")

    def test_no_third_party_cdn_hosts(self):
        joined = str(settings.CONTENT_SECURITY_POLICY)
        for host in ('cdn.tailwindcss.com', 'code.jquery.com', 'cdn.jsdelivr.net'):
            with self.subTest(host=host):
                self.assertNotIn(host, joined)

    def test_object_src_locked_down(self):
        self.assertEqual(
            settings.CONTENT_SECURITY_POLICY['DIRECTIVES']['object-src'], ["'none'"])

    def _get_login_page(self):
        # When SECURE_SSL_REDIRECT is on (production), a plain-HTTP test
        # client would be redirected before reaching the view.
        client = Client()
        return client.get('/users/login/?next=/', secure=True)

    def test_response_carries_enforcing_header(self):
        """The header must be present in dev too, not only report-only."""
        response = self._get_login_page()
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(
            response.headers.get('Content-Security-Policy'),
            'No enforcing CSP header was sent; report-only is not enough',
        )

    def test_header_has_no_unsafe_eval(self):
        response = self._get_login_page()
        header = response.headers.get('Content-Security-Policy', '')
        self.assertNotIn('unsafe-eval', header)


class PasswordValidatorTests(TestCase):
    def test_validators_are_configured(self):
        names = [v['NAME'].rsplit('.', 1)[-1] for v in settings.AUTH_PASSWORD_VALIDATORS]
        for expected in ('MinimumLengthValidator', 'CommonPasswordValidator',
                         'NumericPasswordValidator', 'UserAttributeSimilarityValidator'):
            with self.subTest(validator=expected):
                self.assertIn(expected, names)

    def test_weak_password_is_rejected(self):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError

        for weak in ('12345678', 'password', 'aaaaaaaa'):
            with self.subTest(password=weak):
                with self.assertRaises(ValidationError):
                    validate_password(weak)


# Django's test runner forces settings.DEBUG to False, so DEBUG cannot be used
# to tell the two configurations apart. settings.py sets an explicit marker
# inside the hardening block instead.
HARDENING_APPLIED = getattr(settings, 'PRODUCTION_HARDENING_APPLIED', False)


class ProductionHardeningTests(TestCase):
    """
    Assertions that only make sense with DEBUG disabled.

    CI runs this class in the "production security gates" job with DEBUG=0.
    In a normal local run the hardening block is skipped rather than silently
    passing, so the distinction stays visible.
    """

    def setUp(self):
        if not HARDENING_APPLIED:
            self.skipTest('settings.py hardening block not active (DEBUG=1)')

    def test_https_enforcement_is_on(self):
        self.assertTrue(settings.SECURE_SSL_REDIRECT)

    def test_secure_cookies(self):
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
        self.assertTrue(settings.CSRF_COOKIE_SECURE)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)

    def test_hsts_enabled(self):
        self.assertGreater(settings.SECURE_HSTS_SECONDS, 0)

    def test_trycloudflare_is_not_trusted(self):
        for origin in settings.CSRF_TRUSTED_ORIGINS:
            with self.subTest(origin=origin):
                self.assertNotIn('trycloudflare', origin)

    def test_default_allowed_hosts_are_locked_down(self):
        self.assertNotIn('*', settings.ALLOWED_HOSTS)


class WeakSecretKeyStartupTests(TestCase):
    """
    settings.py must abort startup with a weak SECRET_KEY under DEBUG=0.

    Run as a subprocess so that a failure cannot leave this process's settings
    module in a broken state.
    """

    def test_weak_secret_key_aborts_startup(self):
        import subprocess
        import sys
        from pathlib import Path

        project_root = Path(settings.BASE_DIR)
        env = dict(os.environ)
        env.update({
            'DEBUG': '0',
            'SECRET_KEY': 'django-insecure-archen-key',
            'DB_ENGINE': 'sqlite',
            'DJANGO_SETTINGS_MODULE': 'Archen.settings',
        })
        result = subprocess.run(
            [sys.executable, '-c', 'import django; django.setup()'],
            cwd=str(project_root), env=env,
            capture_output=True, text=True, timeout=120,
        )
        self.assertNotEqual(result.returncode, 0,
                            'weak SECRET_KEY was accepted in production mode')
        self.assertIn('SECRET_KEY', result.stderr)
