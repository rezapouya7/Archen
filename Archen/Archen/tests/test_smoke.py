# PATH: /Archen/Archen/tests/test_smoke.py
"""End-to-end smoke tests: the main manager pages must render without errors."""
from django.contrib.auth import get_user_model
from django.test import TestCase


MAIN_PAGES = [
    '/',                    # dashboard
    '/orders/',
    '/inventory/',
    '/production_line/',
    '/jobs/',
    '/reports/',
    '/maintenance/',
    '/accounting/',
    '/admin/',
]


class MainPagesSmokeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username='tester',
            password='x123456789',
            full_name='کاربر تست',
            role='manager',
            is_staff=True,
            is_superuser=True,
        )

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/users/login/', response['Location'])

    def test_main_pages_render_for_manager(self):
        self.client.login(username='tester', password='x123456789')
        for url in MAIN_PAGES:
            with self.subTest(url=url):
                response = self.client.get(url, follow=True)
                self.assertEqual(response.status_code, 200)

    def test_layout_html_has_no_external_cdn_dependencies(self):
        # English: the app is offline-first (PWA); the layout must not pull
        # any script/style from third-party CDNs (they also break under the
        # production CSP, which only allows 'self').
        self.client.login(username='tester', password='x123456789')
        response = self.client.get('/')
        html = response.content.decode('utf-8')
        for marker in ('cdn.jsdelivr.net', 'cdn.tailwindcss.com', 'code.jquery.com'):
            self.assertNotIn(marker, html)
