from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import Product, ProductModel
from jobs.models import ProductionJob
from orders.models import Order


class OrderBadgeLabelTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username="badge-label-test",
            password="test-password",
            full_name="Badge Label Test",
            role="manager",
        )
        self.client.force_login(user)

        product_model = ProductModel.objects.create(name="Badge Label Model")
        self.product_a = Product.objects.create(
            name="محصول یک",
            product_model=product_model,
        )
        self.product_b = Product.objects.create(
            name="محصول دو",
            product_model=product_model,
        )
        self.order = Order.objects.create(
            badge_number="B-104",
            customer_name="مشتری آزمون",
            status="در انتظار",
        )
        ProductionJob.objects.create(
            job_number="JOB-101",
            product=self.product_a,
            order=self.order,
        )
        ProductionJob.objects.create(
            job_number="JOB-102",
            product=self.product_b,
            order=self.order,
        )
        ProductionJob.objects.create(
            job_number="JOB-UNASSIGNED",
            product=self.product_a,
        )

    def test_badge_labels_show_one_label_per_assigned_product_job(self):
        url = reverse("orders:badge_label", args=[self.order.pk])
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "--badge-label-width: 40mm")
        self.assertContains(response, "--badge-label-height: 30mm")
        self.assertContains(response, "size: 40mm 30mm;")
        self.assertContains(response, "line-height: 1.4;")
        self.assertNotContains(response, "translateY(-2mm)")
        self.assertContains(response, 'id="badge-label-select-all"', html=False)
        self.assertEqual(
            response.content.decode("utf-8").count(
                'class="badge-label-checkbox'
            ),
            2,
        )
        self.assertContains(response, 'onclick="window.print()"', html=False)
        self.assertNotContains(response, "چاپ لیبل‌ها")
        self.assertContains(response, "JOB-101")
        self.assertContains(response, "JOB-102")
        self.assertContains(response, "محصول یک")
        self.assertContains(response, "محصول دو")
        self.assertNotContains(response, "JOB-UNASSIGNED")
        self.assertEqual(
            response.content.decode("utf-8").count(
                'aria-label="لیبل شماره کار'
            ),
            2,
        )

        edit_response = self.client.get(
            reverse("orders:edit", args=[self.order.pk])
        )
        self.assertContains(edit_response, 'id="btn-print-badge-label"', html=False)
        self.assertContains(
            edit_response,
            reverse("orders:badge_label", args=[self.order.pk]),
            html=False,
        )

        alternate_response = self.client.get(url, {"size": "5x4"})
        self.assertEqual(alternate_response.status_code, 200)
        self.assertContains(alternate_response, "--badge-label-width: 50mm")
        self.assertContains(alternate_response, "--badge-label-height: 40mm")
        self.assertContains(alternate_response, "size: 50mm 40mm;")
