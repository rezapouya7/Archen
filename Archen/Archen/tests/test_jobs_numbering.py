from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inventory.models import Product, ProductModel
from jobs.models import ProductionJob
from jobs.services import next_available_job_number


class JobNumberingTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username='job-numbering-test',
            password='test-password',
            full_name='Job Numbering Test',
            role='manager',
        )
        self.client.force_login(user)
        self.product_model = ProductModel.objects.create(name='Numbering Model')
        self.product = Product.objects.create(
            name='Numbering Product',
            product_model=self.product_model,
        )

    def test_next_number_is_the_lowest_unused_positive_integer(self):
        self.assertEqual(next_available_job_number(), '1')
        ProductionJob.objects.create(job_number='1')
        ProductionJob.objects.create(job_number='3')

        self.assertEqual(next_available_job_number(), '2')

    def test_create_form_prefills_number_and_selects_it_on_click(self):
        ProductionJob.objects.create(job_number='1')
        ProductionJob.objects.create(job_number='3')

        response = self.client.get(reverse('jobs:job_add'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form']['job_number'].value(), '2')
        self.assertContains(response, "jobNumberInput.addEventListener('click'", html=False)
        self.assertContains(response, 'this.select();', html=False)

    def test_user_can_change_number_and_duplicate_is_rejected(self):
        data = {
            'job_number': '42',
            'model': self.product_model.name,
            'product': str(self.product.pk),
            'allowed_sections': ['assembly'],
            'job_label': 'completed',
        }
        response = self.client.post(reverse('jobs:job_add'), data)

        self.assertEqual(response.status_code, 302)
        self.assertTrue(ProductionJob.objects.filter(job_number='42').exists())

        duplicate_response = self.client.post(reverse('jobs:job_add'), data)

        self.assertEqual(duplicate_response.status_code, 200)
        self.assertIn('job_number', duplicate_response.context['form'].errors)
        self.assertEqual(
            ProductionJob.objects.filter(job_number='42').count(),
            1,
        )
