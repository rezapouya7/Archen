# PATH: /Archen/Archen/tests/test_login_privacy.py
"""
The login page must not enumerate accounts.

The view used to build a <select> containing every active user's username,
full name and role, and the template additionally shipped the hidden
"Administrator" account name to JavaScript. All of it was served to anonymous
visitors, giving an attacker a complete, de-duplicated target list.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

LOGIN_URL = '/users/login/?next=/'


class LoginPagePrivacyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.manager = User.objects.create_user(
            username='ali_karimi', password='pw-manager-1',
            full_name='علی کریمی', role='manager')
        cls.accountant = User.objects.create_user(
            username='sara_h', password='pw-account-1',
            full_name='سارا حسینی', role='accountant')
        cls.inactive = User.objects.create_user(
            username='retired_user', password='pw-retired-1',
            full_name='کاربر غیرفعال', role='seller', is_active=False)

    def _anonymous_login_html(self) -> str:
        response = self.client.get(LOGIN_URL)
        self.assertEqual(response.status_code, 200)
        return response.content.decode('utf-8')

    def test_no_usernames_are_exposed(self):
        html = self._anonymous_login_html()
        for username in ('ali_karimi', 'sara_h', 'retired_user'):
            with self.subTest(username=username):
                self.assertNotIn(username, html)

    def test_no_full_names_are_exposed(self):
        html = self._anonymous_login_html()
        for name in ('علی کریمی', 'سارا حسینی'):
            with self.subTest(name=name):
                self.assertNotIn(name, html)

    def test_administrator_account_name_is_not_exposed(self):
        html = self._anonymous_login_html()
        self.assertNotIn('Administrator', html)

    def test_no_user_dropdown_is_rendered(self):
        html = self._anonymous_login_html()
        self.assertNotIn('login_user_options', html)
        self.assertNotIn('<select name="username"', html)

    def test_username_is_a_plain_text_input(self):
        html = self._anonymous_login_html()
        self.assertIn('id="id_username"', html)
        self.assertIn('name="username"', html)
        self.assertIn('type="text"', html)

    def test_login_still_works(self):
        response = self.client.post('/users/login/', {
            'username': 'ali_karimi',
            'password': 'pw-manager-1',
        })
        self.assertEqual(response.status_code, 302)

    def test_wrong_password_is_rejected(self):
        response = self.client.post('/users/login/', {
            'username': 'ali_karimi',
            'password': 'not-the-password',
        })
        self.assertEqual(response.status_code, 200)  # re-rendered form
        self.assertFalse(response.wsgi_request.user.is_authenticated)
