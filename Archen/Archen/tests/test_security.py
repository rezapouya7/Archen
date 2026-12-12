import sys
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from inventory.models import ProductModel
from orders.views import qr_image_svg


class SecurityHardeningTests(TestCase):
    def test_job_search_requires_authentication(self):
        response = self.client.get(reverse('production_line:api_job_search'), {'term': '1'})

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith('/users/login/'))

    def test_authenticated_job_search_keeps_json_response(self):
        user = get_user_model().objects.create_user(
            username='security-test',
            password='test-password',
            full_name='Security Test',
            role='manager',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('production_line:api_job_search'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'results': []})

    def test_sales_role_can_read_orders_but_not_reports(self):
        user = get_user_model().objects.create_user(
            username='seller-security-test',
            password='test-password',
            full_name='Seller Security Test',
            role='seller',
        )
        self.client.force_login(user)

        self.assertEqual(self.client.get(reverse('orders:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('reports:list')).status_code, 403)

    def test_accountant_can_read_reports_but_cannot_change_order_stage(self):
        user = get_user_model().objects.create_user(
            username='accountant-security-test',
            password='test-password',
            full_name='Accountant Security Test',
            role='accountant',
        )
        self.client.force_login(user)

        self.assertEqual(self.client.get(reverse('reports:list')).status_code, 200)
        response = self.client.post(
            reverse('orders:stage_update', args=[999]),
            data={'stage': 'production'},
        )
        self.assertEqual(response.status_code, 403)

    def test_qr_svg_placeholder_escapes_untrusted_code(self):
        payload = '<script>alert(1)</script>'
        request = RequestFactory().get('/orders/qr/')

        with patch.dict(sys.modules, {'qrcode': None}):
            response = qr_image_svg(request, payload)

        body = response.content.decode('utf-8')
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', body)
        self.assertNotIn(payload, body)

    def test_inventory_form_embeds_database_strings_as_safe_json(self):
        user = get_user_model().objects.create_user(
            username='inventory-security-test',
            password='test-password',
            full_name='Inventory Security Test',
            role='manager',
        )
        self.client.force_login(user)
        ProductModel.objects.create(name='</script><script>alert(1)</script>')

        response = self.client.get(reverse('inventory:products_add'))

        self.assertEqual(response.status_code, 200)
        body = response.content.decode('utf-8')
        self.assertIn(r'\u003C/script\u003E\u003Cscript\u003Ealert(1)\u003C/script\u003E', body)
        self.assertNotIn('</script><script>alert(1)</script>', body)


class PasswordChangeFlowTests(TestCase):
    def setUp(self):
        self.user, _ = get_user_model().objects.get_or_create(
            username='Administrator',
            defaults={
                'full_name': 'Administrator',
                'role': 'admin',
                'is_superuser': True,
                'is_staff': True,
            },
        )
        self.user.set_password('Current-Secure-Password-123!')
        self.user.save()
        self.password_change_url = reverse('users:password_change')

    def test_password_change_requires_authentication(self):
        response = self.client.get(self.password_change_url)

        self.assertEqual(response.status_code, 302)
        self.assertIn('/users/login/', response['Location'])

    def test_administrator_can_open_password_change_from_dashboard(self):
        self.client.force_login(self.user)

        dashboard_response = self.client.get(reverse('dashboard'))
        password_response = self.client.get(self.password_change_url)

        self.assertContains(dashboard_response, self.password_change_url)
        self.assertEqual(password_response.status_code, 200)
        self.assertContains(password_response, 'رمز عبور فعلی')

    def test_other_authenticated_users_cannot_see_or_open_password_change(self):
        user = get_user_model().objects.create_user(
            username='password-change-test',
            password='Current-Secure-Password-123!',
            full_name='Password Change Test',
            role='manager',
        )
        self.client.force_login(user)

        dashboard_response = self.client.get(reverse('dashboard'))
        password_response = self.client.get(self.password_change_url)

        self.assertNotContains(dashboard_response, self.password_change_url)
        self.assertEqual(password_response.status_code, 403)

    def test_incorrect_current_password_does_not_change_password(self):
        self.client.force_login(self.user)

        response = self.client.post(self.password_change_url, {
            'old_password': 'incorrect-password',
            'new_password1': 'New-Secure-Password-456!',
            'new_password2': 'New-Secure-Password-456!',
        })

        self.user.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.user.check_password('Current-Secure-Password-123!'))
        self.assertFalse(self.user.check_password('New-Secure-Password-456!'))

    def test_weak_password_is_rejected(self):
        self.client.force_login(self.user)

        response = self.client.post(self.password_change_url, {
            'old_password': 'Current-Secure-Password-123!',
            'new_password1': '12345678',
            'new_password2': '12345678',
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors)

    def test_password_confirmation_must_match(self):
        self.client.force_login(self.user)

        response = self.client.post(self.password_change_url, {
            'old_password': 'Current-Secure-Password-123!',
            'new_password1': 'New-Secure-Password-456!',
            'new_password2': 'Different-Secure-Password-789!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('new_password2', response.context['form'].errors)

    def test_successful_password_change_keeps_current_session(self):
        self.client.force_login(self.user)

        response = self.client.post(self.password_change_url, {
            'old_password': 'Current-Secure-Password-123!',
            'new_password1': 'New-Secure-Password-456!',
            'new_password2': 'New-Secure-Password-456!',
        })

        self.user.refresh_from_db()
        self.assertRedirects(
            response,
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.assertTrue(self.user.check_password('New-Secure-Password-456!'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
