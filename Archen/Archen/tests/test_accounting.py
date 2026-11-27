# PATH: /Archen/Archen/tests/test_accounting.py
"""
Accounting API smoke tests.

Bug covered: ``accounting.views.update_finance_record`` used ``json.loads``
without importing ``json``. The surrounding ``except Exception`` swallowed the
resulting NameError, so every "edit finance record" request returned
``{"ok": false, "error": "درخواست نامعتبر است."}`` with HTTP 400 — the feature
had never worked, and nothing failed loudly.
"""

import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from accounting.models import FinanceRecord


class UpdateFinanceRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.manager = User.objects.create_user(
            username='mgr', password='pw-manager-1', full_name='مدیر', role='manager')
        cls.worker = User.objects.create_user(
            username='painter', password='pw-worker-1', full_name='نقاش',
            role='painting_master')
        cls.record = FinanceRecord.objects.create(
            entity_name='فروشگاه الف', amount=1000,
            record_type='receivable', description='اولیه')

    def setUp(self):
        self.client.login(username='mgr', password='pw-manager-1')

    def _post(self, payload):
        return self.client.post(
            '/accounting/update-record/',
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_module_imports_json(self):
        """Direct guard against the missing import regressing."""
        import accounting.views as views

        self.assertTrue(hasattr(views, 'json'),
                        'accounting.views must import json to parse request bodies')

    def test_update_persists_changes(self):
        response = self._post({
            'id': str(self.record.pk),
            'entity_name': 'فروشگاه ب',
            'amount': '25000',
            'record_type': 'payable',
            'description': 'ویرایش شد',
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json().get('ok'), response.content)

        self.record.refresh_from_db()
        self.assertEqual(self.record.entity_name, 'فروشگاه ب')
        self.assertEqual(self.record.amount, 25000)
        self.assertEqual(self.record.record_type, 'payable')

    def test_malformed_body_returns_400_not_500(self):
        response = self.client.post(
            '/accounting/update-record/', data=b'{not json',
            content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json().get('ok'))

    def test_unknown_record_returns_404(self):
        response = self._post({
            'id': '999999', 'entity_name': 'x', 'amount': '1',
            'record_type': 'payable',
        })
        self.assertEqual(response.status_code, 404)

    def test_blank_entity_name_is_rejected(self):
        response = self._post({
            'id': str(self.record.pk), 'entity_name': '   ', 'amount': '1',
            'record_type': 'payable',
        })
        self.assertEqual(response.status_code, 400)

    def test_worker_cannot_update_records(self):
        self.client.logout()
        self.client.login(username='painter', password='pw-worker-1')
        response = self._post({
            'id': str(self.record.pk), 'entity_name': 'hacked',
            'amount': '1', 'record_type': 'payable',
        })
        self.assertEqual(response.status_code, 403)

        self.record.refresh_from_db()
        self.assertEqual(self.record.entity_name, 'فروشگاه الف')

    def test_requires_login(self):
        self.client.logout()
        response = self._post({'id': str(self.record.pk)})
        self.assertEqual(response.status_code, 302)
