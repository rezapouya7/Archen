# PATH: /Archen/Archen/tests/test_inventory_bom.py
"""Tests for the atomic product + BOM creation/edit views.

Covers the single-transaction product creation with bulk-inserted BOM
rows, threshold persistence and the edit diffing behaviour.
"""
import json
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import Material, Part, Product, ProductComponent, ProductMaterial, ProductModel
from production_line.models import ProductStock


class ProductBomViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(
            username='manager',
            password='x123456789',
            full_name='مدیر تست',
            role='manager',
            is_staff=True,
            is_superuser=True,
        )
        cls.pm = ProductModel.objects.create(name='مدل اصلی')
        cls.part = Part.objects.create(name='قطعه اصلی', product_model=cls.pm)
        cls.material = Material.objects.create(name='چوب تست', quantity=100)

    def setUp(self):
        self.client.login(username='manager', password='x123456789')

    def test_products_add_creates_product_with_bom_atomically(self):
        response = self.client.post(reverse('inventory:products_add'), {
            'name': 'مبل تست',
            'product_model': str(self.pm.pk),
            'description': '',
            'threshold': '5',
            'components_data': json.dumps([{'part_id': self.part.pk, 'qty': 2}]),
            'materials_data': json.dumps([{'material_id': self.material.pk, 'qty': '1.5'}]),
        })
        self.assertRedirects(response, reverse('inventory:products_list'))

        product = Product.objects.get(name='مبل تست')
        self.assertEqual(product.bom_items.count(), 1)
        self.assertEqual(product.bom_items.first().part_id, self.part.pk)
        self.assertEqual(product.bom_items.first().qty, 2)
        self.assertEqual(product.material_bom_items.count(), 1)
        self.assertEqual(product.material_bom_items.first().qty, Decimal('1.5'))
        stock = ProductStock.objects.get(product=product)
        self.assertEqual(stock.threshold, 5)

    def test_products_edit_updates_bom_diff_without_duplicates(self):
        product = Product.objects.create(name='مبل ویرایش', product_model=self.pm)
        ProductComponent.objects.create(product=product, part=self.part, qty=2)
        ProductMaterial.objects.create(product=product, material=self.material, qty=3)

        other_part = Part.objects.create(name='قطعه دوم', product_model=self.pm)
        response = self.client.post(reverse('inventory:products_edit', args=[product.pk]), {
            'name': product.name,
            'product_model': str(self.pm.pk),
            'threshold': '7',
            'components_data': json.dumps([
                {'part_id': self.part.pk, 'qty': 9},       # qty update
                {'part_id': other_part.pk, 'qty': 1},      # new row
            ]),
            'materials_data': json.dumps([]),              # removes the material row
        })
        self.assertRedirects(response, reverse('inventory:products_list'))

        self.assertEqual(product.bom_items.count(), 2)
        row = ProductComponent.objects.get(product=product, part=self.part)
        self.assertEqual(row.qty, 9)
        self.assertTrue(ProductComponent.objects.filter(product=product, part=other_part).exists())
        self.assertEqual(product.material_bom_items.count(), 0)
        self.assertEqual(ProductStock.objects.get(product=product).threshold, 7)

    def test_products_add_rejects_invalid_part_rows(self):
        response = self.client.post(reverse('inventory:products_add'), {
            'name': 'مبل بدون قطعه',
            'product_model': str(self.pm.pk),
            'threshold': '',
            'components_data': json.dumps([{'part_id': 999999, 'qty': 3}]),
            'materials_data': json.dumps([]),
        })
        self.assertRedirects(response, reverse('inventory:products_list'))
        product = Product.objects.get(name='مبل بدون قطعه')
        # Unknown part ids are skipped silently, as before the refactor.
        self.assertEqual(product.bom_items.count(), 0)
