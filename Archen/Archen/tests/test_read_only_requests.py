# PATH: /Archen/Archen/tests/test_read_only_requests.py
"""
GET requests must not write to the database.

``OrderListView.get_queryset`` used to call ``sync_orders_status()``, which
persisted one UPDATE per order. A single ``GET /orders/`` with 40 orders
produced 41 write statements. Besides the latency, it meant read-only
accounts held row locks and any crawler could mutate production data.

These tests assert the invariant directly rather than counting total queries,
so they stay meaningful as the view evolves.
"""

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from inventory.models import Product, ProductModel
from orders.models import Order, OrderItem

WRITE_PREFIXES = ('UPDATE', 'INSERT', 'DELETE')

# Tables that are *supposed* to receive writes on every request: the audit
# trail in users.middleware.UserActivityMiddleware. Everything else is
# business data that a GET must never mutate.
AUDIT_TABLES = ('users_useractivitylog', 'users_usersessionlog')


def _writes_in(queries) -> list[str]:
    """Return business-data write statements issued during the request."""
    writes = []
    for query in queries:
        sql = query['sql']
        if not sql.lstrip().upper().startswith(WRITE_PREFIXES):
            continue
        if any(table in sql for table in AUDIT_TABLES):
            continue
        writes.append(sql)
    return writes


class OrdersListReadOnlyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.manager = User.objects.create_user(
            username='mgr', password='pw-manager-1', full_name='مدیر', role='manager')

        pm = ProductModel.objects.create(name='مدل')
        products = [Product.objects.create(name=f'محصول {i}', product_model=pm) for i in range(5)]
        for i in range(30):
            # Deliberately STALE status: these orders have no jobs, so the
            # derived status is 'در انتظار' while the stored value is
            # 'در حال ساخت'. The old read path "helpfully" fixed that on GET,
            # which is exactly what produced one UPDATE per order.
            order = Order.objects.create(
                customer_name=f'مشتری {i}',
                badge_number=f'B-{i}',
                status='در حال ساخت',
            )
            OrderItem.objects.create(order=order, product=products[i % 5], quantity=1)

    def setUp(self):
        self.client.login(username='mgr', password='pw-manager-1')

    def _assert_no_writes(self, method: str, url: str, **kwargs) -> None:
        with CaptureQueriesContext(connection) as ctx:
            response = getattr(self.client, method)(url, **kwargs)
        self.assertEqual(response.status_code, 200, f'{method.upper()} {url} failed')
        writes = _writes_in(ctx.captured_queries)
        self.assertEqual(
            writes, [],
            f'{method.upper()} {url} issued {len(writes)} write statement(s); '
            f'first: {writes[0] if writes else ""}',
        )

    def test_orders_list_get_is_read_only(self):
        self._assert_no_writes('get', '/orders/')

    def test_orders_list_search_get_is_read_only(self):
        self._assert_no_writes('get', '/orders/?search=مشتری')

    def test_orders_list_filtered_get_is_read_only(self):
        self._assert_no_writes('get', '/orders/?status=در حال ساخت')

    def test_stale_status_is_not_repaired_by_a_get(self):
        # The stored status must survive a page view untouched; only the
        # rendering layer is allowed to show the derived value.
        Order.objects.all().update(status='در حال ساخت')
        self.client.get('/orders/')
        self.assertEqual(
            set(Order.objects.values_list('status', flat=True)), {'در حال ساخت'},
            'a GET must not rewrite stored order statuses',
        )

    def test_orders_xlsx_export_is_read_only(self):
        """An export must not mutate data either."""
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get('/orders/export/list/xlsx/')
        self.assertEqual(response.status_code, 200)
        writes = _writes_in(ctx.captured_queries)
        self.assertEqual(writes, [], f'XLSX export issued {len(writes)} write statement(s)')

    def test_dashboard_get_is_read_only(self):
        self._assert_no_writes('get', '/')


class SyncCommandStillPersistsTests(TestCase):
    """The management command remains the single place that persists status."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        User.objects.create_user(
            username='mgr', password='pw-manager-1', full_name='مدیر', role='manager')
        pm = ProductModel.objects.create(name='مدل')
        product = Product.objects.create(name='محصول', product_model=pm)
        order = Order.objects.create(customer_name='مشتری', badge_number='B-1',
                                     status='در حال ساخت')
        OrderItem.objects.create(order=order, product=product, quantity=1)

    def test_command_updates_stale_status(self):
        from io import StringIO

        from django.core.management import call_command

        order = Order.objects.get()
        self.assertEqual(order.status, 'در حال ساخت')

        out = StringIO()
        call_command('sync_order_status', stdout=out)

        order.refresh_from_db()
        # No jobs are attached, so the derived status is "در انتظار".
        self.assertEqual(order.status, 'در انتظار')
        self.assertIn('updated', out.getvalue())
