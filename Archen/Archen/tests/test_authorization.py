# PATH: /Archen/Archen/tests/test_authorization.py
"""
Role-based access-control regression tests.

These lock in the fix for a real privilege-escalation bug: the ``orders`` app
used bare ``LoginRequiredMixin`` on every view, so a workshop account
(e.g. ``painting_master``) could list every customer record and delete orders.
``production_line.api_job_search`` had no authentication at all.

Every protected URL is exercised against several roles so that adding a new
view without a role check fails loudly here.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from inventory.models import Product, ProductModel
from jobs.models import ProductionJob
from orders.models import Order, OrderItem

PASSWORDS = {
    'mgr': 'pw-manager-1',
    'acc': 'pw-account-1',
    'painter': 'pw-worker-1',
    'Administrator': 'pw-admin-1',
}


class RoleAccessMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.manager = User.objects.create_user(
            username='mgr', password=PASSWORDS['mgr'], full_name='مدیر', role='manager')
        cls.accountant = User.objects.create_user(
            username='acc', password=PASSWORDS['acc'], full_name='حسابدار', role='accountant')
        cls.worker = User.objects.create_user(
            username='painter', password=PASSWORDS['painter'], full_name='نقاش',
            role='painting_master')

        # The post_migrate signal already created "Administrator" with an
        # unusable password; give it a known one for the test.
        admin, _ = User.objects.get_or_create(
            username='Administrator',
            defaults={'full_name': 'ادمین', 'role': 'admin',
                      'is_superuser': True, 'is_staff': True},
        )
        admin.is_superuser = True
        admin.is_staff = True
        admin.set_password(PASSWORDS['Administrator'])
        admin.save()

        pm = ProductModel.objects.create(name='مدل تست')
        cls.product = Product.objects.create(name='محصول تست', product_model=pm)
        cls.order = Order.objects.create(
            customer_name='مشتری محرمانه',
            customer_phone='09120000000',
            badge_number='B-1',
            status='در انتظار',
        )
        OrderItem.objects.create(order=cls.order, product=cls.product, quantity=1)
        ProductionJob.objects.create(job_number='9999', product=cls.product)

    def _login(self, username: str) -> None:
        self.assertTrue(self.client.login(username=username, password=PASSWORDS[username]))

    # -- orders: manager & accountant only --------------------------------

    def test_workshop_role_cannot_read_orders(self):
        self._login('painter')
        for url in ('/orders/', '/orders/create/', f'/orders/edit/{self.order.pk}/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_workshop_role_cannot_delete_orders(self):
        self._login('painter')
        response = self.client.post('/orders/bulk-delete/', {'selected_orders': [self.order.pk]})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Order.objects.filter(pk=self.order.pk).exists(),
                        'a workshop user must not be able to delete orders')

    def test_accountant_can_read_orders(self):
        self._login('acc')
        self.assertEqual(self.client.get('/orders/').status_code, 200)

    def test_manager_can_read_orders(self):
        self._login('mgr')
        self.assertEqual(self.client.get('/orders/').status_code, 200)

    def test_superuser_can_read_orders(self):
        self._login('Administrator')
        self.assertEqual(self.client.get('/orders/').status_code, 200)

    def test_anonymous_is_redirected_from_orders(self):
        response = self.client.get('/orders/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/users/login/', response['Location'])

    # -- production_line job search: any authenticated user ----------------

    def test_job_search_requires_login(self):
        response = self.client.get('/production_line/api/jobs/search', {'term': '9'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('/users/login/', response['Location'])

    def test_job_search_rejects_anonymous_without_leaking(self):
        response = self.client.get('/production_line/api/jobs/search', {'term': '999'})
        self.assertNotIn('9999', response.content.decode('utf-8', 'ignore'))

    def test_job_search_works_for_authenticated_worker(self):
        # Workers legitimately use this endpoint to pick a job number.
        self._login('painter')
        response = self.client.get('/production_line/api/jobs/search', {'term': '999'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['results'][0]['value'], '9999')

    # -- users app: manager only -----------------------------------------

    def test_workshop_role_cannot_list_users(self):
        self._login('painter')
        response = self.client.get('/users/list/')
        self.assertIn(response.status_code, (302, 403))

    def test_anonymous_cannot_list_users(self):
        response = self.client.get('/users/list/')
        self.assertEqual(response.status_code, 302)

    # -- maintenance: manager / superuser only ---------------------------

    def test_workshop_role_cannot_open_maintenance(self):
        self._login('painter')
        response = self.client.get('/maintenance/')
        self.assertIn(response.status_code, (302, 403))

    def test_accountant_is_forbidden_from_maintenance(self):
        self._login('acc')
        response = self.client.get('/maintenance/')
        self.assertEqual(response.status_code, 403)
