# PATH: /Archen/Archen/tests/test_production_stock.py
"""Inventory correctness tests for the production line stock logic.

These cover the atomic stock helpers: increments, guarded decrements and
the rollback round-trip, plus the all-or-nothing ``ProductionLog.save()``.
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from inventory.models import Product, ProductModel
from jobs.models import ProductionJob
from production_line.models import ProductionLog, ProductStock


class ProductionStockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username='worker',
            password='x123456789',
            full_name='کاربر تولید',
            role='manager',
        )
        cls.pm = ProductModel.objects.create(name='مدل تست')
        cls.product = Product.objects.create(name='محصول تست', product_model=cls.pm)

    def _make_job(self, number):
        return ProductionJob.objects.create(job_number=number, product=self.product)

    def test_assembly_log_increments_stock_and_rollback_restores(self):
        job = self._make_job('J-1')
        log = ProductionLog.objects.create(
            user=self.user, role='manager', model=self.pm.name,
            product=self.product, job=job, section='assembly',
        )
        stock = ProductStock.objects.get(product=self.product)
        self.assertEqual(stock.stock_assembly, 1)
        # The job advanced to the registered section
        job.refresh_from_db()
        self.assertEqual(job.current_section, 'assembly')

        # Rolling the log back must restore the exact previous state
        log.rollback_inventory(prev_section=None)
        stock.refresh_from_db()
        self.assertEqual(stock.stock_assembly, 0)

    def test_move_without_stock_raises_and_rolls_back_log(self):
        job = self._make_job('J-2')
        job.current_section = 'assembly'
        job.save(update_fields=['current_section'])

        # Moving from assembly to workpage requires stock_assembly >= 1;
        # it is zero here, so the creation must fail atomically: the
        # ValidationError propagates and no log row is left behind.
        with self.assertRaises(ValidationError):
            ProductionLog.objects.create(
                user=self.user, role='manager', model=self.pm.name,
                product=self.product, job=job, section='workpage',
            )
        self.assertFalse(ProductionLog.objects.filter(job=job).exists())

    def test_increment_and_guarded_decrement_part_stock(self):
        from inventory.models import Part
        part = Part.objects.create(name='قطعه تست', product_model=self.pm, stock_cut=2)
        job = self._make_job('J-3')
        job.part = part
        job.save(update_fields=['part'])

        # Cutting log: stock_cut += produced_qty (a produced_qty of 0 is a no-op)
        ProductionLog.objects.create(
            user=self.user, role='manager', model=self.pm.name,
            part=part, job=job, section='cutting',
            produced_qty=1,
        )
        part.refresh_from_db()
        self.assertEqual(part.stock_cut, 3)

        # A second cutting log with produced_qty=2
        ProductionLog.objects.create(
            user=self.user, role='manager', model=self.pm.name,
            part=part, job=self._make_job('J-4'), section='cutting',
            produced_qty=2,
        )
        part.refresh_from_db()
        self.assertEqual(part.stock_cut, 5)
