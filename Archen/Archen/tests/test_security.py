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
