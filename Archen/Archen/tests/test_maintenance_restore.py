# PATH: /Archen/Archen/tests/test_maintenance_restore.py
"""
Backup/restore safety tests.

Bug covered: ``maintenance._restore_from_upload`` ran ``_clear_models_for_restore``
and ``loaddata`` inside a ``try/except Exception`` that returned *normally* on
failure. Because the exception never propagated, the surrounding
``@transaction.atomic`` decorator COMMITTED the deletion — a malformed upload
silently wiped the table it was supposed to restore.

The tests below assert that a failed restore leaves the database untouched.
"""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase

from inventory.models import Material, Product, ProductModel


class RestoreRollbackTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin, _ = User.objects.get_or_create(
            username='Administrator',
            defaults={'full_name': 'ادمین', 'role': 'admin',
                      'is_superuser': True, 'is_staff': True},
        )
        cls.admin.is_superuser = True
        cls.admin.is_staff = True
        cls.admin.set_password('pw-admin-1')
        cls.admin.save()

        pm = ProductModel.objects.create(name='مدل')
        cls.products = [Product.objects.create(name=f'محصول {i}', product_model=pm) for i in range(3)]
        cls.material = Material.objects.create(name='چوب', unit='m', quantity=10)

    def setUp(self):
        self.client = Client()
        self.assertTrue(self.client.login(username='Administrator', password='pw-admin-1'))

    def _post_restore(self, url: str, payload: bytes, clear: bool = True):
        upload = SimpleUploadedFile('backup.json', payload, content_type='application/json')
        data = {'file': upload}
        if clear:
            data['clear_before'] = '1'
        return self.client.post(url, data)

    def test_malformed_fixture_does_not_delete_inventory(self):
        """THE regression: a bad upload must not destroy the table."""
        before_products = Product.objects.count()
        before_models = ProductModel.objects.count()

        response = self._post_restore('/maintenance/restore/inventory/', b'{ this is not json')

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Product.objects.count(), before_products,
                         'a failed restore deleted products!')
        self.assertEqual(ProductModel.objects.count(), before_models,
                         'a failed restore deleted product models!')

    def test_fixture_referencing_missing_fk_does_not_delete_inventory(self):
        """Valid JSON that fails on load (dangling FK) must also roll back."""
        before = Product.objects.count()
        payload = (
            b'[{"model": "inventory.product", "pk": 9999, "fields": '
            b'{"name": "x", "product_model": 123456, "description": null}}]'
        )
        self._post_restore('/maintenance/restore/inventory/', payload)
        self.assertEqual(Product.objects.count(), before)

    def test_valid_round_trip_restores_rows(self):
        """A good backup actually restores (the fix must not block happy path)."""
        out = StringIO()
        call_command('dumpdata', 'inventory.Material', stdout=out, indent=2)
        payload = out.getvalue().encode('utf-8')

        Material.objects.all().delete()
        self.assertEqual(Material.objects.count(), 0)

        response = self._post_restore('/maintenance/restore/inventory/', payload, clear=True)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Material.objects.count(), 1)
        self.assertEqual(Material.objects.get().name, 'چوب')

    def test_non_superuser_manager_cannot_restore(self):
        User = get_user_model()
        User.objects.create_user(username='mgr', password='pw-manager-1',
                                 full_name='مدیر', role='manager')
        client = Client()
        client.login(username='mgr', password='pw-manager-1')

        upload = SimpleUploadedFile('backup.json', b'[]', content_type='application/json')
        response = client.post('/maintenance/restore/inventory/', {'file': upload})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Product.objects.count(), 3)


class SequenceResetTests(TestCase):
    """_reset_sequences_for_models must not use PostgreSQL-only SQL."""

    def test_runs_on_the_configured_backend(self):
        from maintenance.views import INVENTORY_MODELS, _reset_sequences_for_models

        # Must not raise OperationalError on SQLite/MySQL.
        _reset_sequences_for_models(INVENTORY_MODELS)

    def test_accepts_empty_list(self):
        from maintenance.views import _reset_sequences_for_models

        _reset_sequences_for_models([])
