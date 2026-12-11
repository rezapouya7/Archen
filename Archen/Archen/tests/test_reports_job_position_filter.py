from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from jobs.models import ProductionJob


class ReportsJobPositionFilterTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(
            username='reports-position-filter-test',
            password='test-password',
            full_name='Reports Position Filter Test',
            role='manager',
        )
        self.client.force_login(user)

    def test_dashboard_offers_process_position_filter(self):
        response = self.client.get(reverse('reports:list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="job_process_section_filter"', html=False)
        self.assertContains(response, 'value="assembly">مونتاژ', html=False)
        self.assertContains(response, 'value="__unassigned__">بدون بخش فعلی', html=False)
        self.assertContains(response, 'id="job_list_count_status"', html=False)
        self.assertContains(response, 'نمایش کل لیست', html=False)

    def test_job_row_endpoint_respects_process_position_filter(self):
        ProductionJob.objects.create(job_number='POS-1', current_section='assembly')
        ProductionJob.objects.create(job_number='POS-2', current_section='packaging')
        ProductionJob.objects.create(job_number='POS-3')
        endpoint = reverse('reports:job_list_row_api')

        matching = self.client.get(
            endpoint,
            {'job_number': 'POS-1', 'section': 'assembly'},
        )
        other_section = self.client.get(
            endpoint,
            {'job_number': 'POS-1', 'section': 'packaging'},
        )
        unassigned = self.client.get(
            endpoint,
            {'job_number': 'POS-3', 'section': '__unassigned__'},
        )
        assigned = self.client.get(
            endpoint,
            {'job_number': 'POS-2', 'section': '__unassigned__'},
        )

        self.assertTrue(matching.json()['ok'])
        self.assertIn('data-current-section="assembly"', matching.json()['html'])
        self.assertFalse(other_section.json()['ok'])
        self.assertTrue(unassigned.json()['ok'])
        self.assertFalse(assigned.json()['ok'])

    def test_excel_export_is_valid_and_includes_filtered_rows_and_status_summary(self):
        ProductionJob.objects.create(
            job_number='۱۲۳',
            job_label='in_progress',
            current_section='assembly',
        )
        ProductionJob.objects.create(
            job_number='POS-2',
            job_label='in_progress',
            current_section='packaging',
        )
        ProductionJob.objects.create(
            job_number='POS-3',
            job_label='completed',
            current_section='assembly',
        )
        ProductionJob.objects.create(
            job_number='POS-4',
            job_label='in_progress',
            current_section='assembly',
        )

        response = self.client.get(
            reverse('reports:job_list_export_xlsx'),
            {
                'q': '123',
                'status': 'in_progress',
                'section': 'assembly',
                'limit': 'all',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        workbook = load_workbook(BytesIO(response.content), data_only=True)
        worksheet = workbook.active
        self.assertTrue(worksheet['A1'].value.startswith('لیست شماره کارها'))
        self.assertIn('جستجو: 123', worksheet['A1'].value)
        self.assertIn('وضعیت: در حال ساخت', worksheet['A1'].value)
        self.assertIn('بخش: مونتاژ', worksheet['A1'].value)
        self.assertEqual(worksheet['A4'].value, 'شماره کار')
        self.assertEqual(worksheet['A5'].value, '۱۲۳')
        self.assertEqual(worksheet['A7'].value, 'خلاصه وضعیت کارها')
        self.assertEqual(worksheet['A8'].value, 'وضعیت')
        self.assertEqual(worksheet['B8'].value, 'تعداد')
        self.assertIn('ReportsJobList', worksheet.tables)
        self.assertIn('ReportsJobStatusSummary', worksheet.tables)
        status_rows = {
            worksheet.cell(row=row, column=1).value: worksheet.cell(row=row, column=2).value
            for row in range(9, worksheet.max_row + 1)
        }
        self.assertEqual(status_rows['در حال ساخت'], 1)
        self.assertEqual(status_rows['تولید شده'], 0)

    def test_job_details_panel_uses_persian_excel_label(self):
        ProductionJob.objects.create(job_number='DETAIL-1')

        response = self.client.get(
            reverse('reports:job_details_panel'),
            {'job_number': 'DETAIL-1'},
        )

        self.assertTrue(response.json()['ok'])
        self.assertIn('>خروجی اکسل</a>', response.json()['html'])
        self.assertNotIn('خروجی XLSX', response.json()['html'])
