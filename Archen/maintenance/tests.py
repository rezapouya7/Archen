import json
import os
import tempfile
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook

from orders.models import Order


class FakePgRestoreProcess:
    def __init__(self, output):
        self.stdout = BytesIO(output)
        self.returncode = 0

    def poll(self):
        return self.returncode

    def wait(self):
        return self.returncode

    def kill(self):
        self.returncode = -9


class ArchiveInspectorTests(TestCase):
    def setUp(self):
        self.manager = get_user_model().objects.create_user(
            username="archive-inspector-manager",
            password="test-password",
            full_name="Archive Inspector Manager",
            role="manager",
        )
        self.client.force_login(self.manager)
        self.inspector_url = reverse("maintenance:archive_inspector")
        self.read_url = reverse("maintenance:archive_inspector_read")
        self.export_url = reverse("maintenance:archive_inspector_export")

    def test_maintenance_page_links_to_archive_inspector(self):
        response = self.client.get(reverse("maintenance:maintenance"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.inspector_url)
        self.assertContains(response, "بررسی فایل پشتیبان آرشیوی")

    def test_inspector_page_explains_json_and_dump_read_only_behavior(self):
        response = self.client.get(self.inspector_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "هیچ داده‌ای در پایگاه‌دادهٔ برنامه ثبت یا جایگزین نمی‌شود")
        self.assertContains(response, "پشتیبان کامل PostgreSQL")
        self.assertContains(response, "archive_inspector.js?v=20261212a")

    def test_inspector_is_restricted_to_maintenance_managers(self):
        seller = get_user_model().objects.create_user(
            username="archive-inspector-seller",
            password="test-password",
            full_name="Archive Inspector Seller",
            role="seller",
        )
        self.client.force_login(seller)

        self.assertEqual(self.client.get(self.inspector_url).status_code, 403)
        self.assertEqual(self.client.post(self.read_url).status_code, 403)
        self.assertEqual(
            self.client.post(self.export_url).status_code,
            403,
        )

    def test_export_filters_fixture_by_date_without_changing_live_data(self):
        fixture = [
            {
                "model": "orders.order",
                "pk": 101,
                "fields": {
                    "order_date": "1404-01-15",
                    "customer_name": "سفارش قدیمی",
                },
            },
            {
                "model": "orders.order",
                "pk": 102,
                "fields": {
                    "order_date": "1404-03-15",
                    "customer_name": "سفارش جدید",
                },
            },
        ]
        uploaded_file = SimpleUploadedFile(
            "orders-backup.json",
            json.dumps(fixture, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
        )

        response = self.client.post(
            self.export_url,
            {
                "backup_file": uploaded_file,
                "start_date": "1404-02-01",
                "end_date": "1404-04-01",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        worksheet = workbook["سفارش‌ها"]
        exported_values = [
            cell.value
            for row in worksheet.iter_rows(min_row=4)
            for cell in row
        ]
        self.assertIn("سفارش جدید", exported_values)
        self.assertNotIn("سفارش قدیمی", exported_values)
        self.assertEqual(Order.objects.count(), 0)

    def test_dump_reader_extracts_only_display_safe_data_without_restoring(self):
        pg_restore_output = (
            b"COPY public.orders_order (id, customer_name, order_date) FROM stdin;\n"
            b"401\tArchive Order\t2025-06-05\n"
            b"\\.\n"
            b"COPY public.users_customuser (id, username, password, full_name) FROM stdin;\n"
            b"501\tarchived-user\tsecret-hash\tArchive User\n"
            b"\\.\n"
            b"COPY public.users_customuser_groups (id, customuser_id, group_id) FROM stdin;\n"
            b"1\t501\t7\n"
            b"\\.\n"
        )
        fake_process = FakePgRestoreProcess(pg_restore_output)

        with tempfile.TemporaryDirectory() as upload_dir:
            with override_settings(FILE_UPLOAD_TEMP_DIR=upload_dir):
                with patch(
                    "maintenance.views.subprocess.Popen",
                    return_value=fake_process,
                ) as pg_restore:
                    response = self.client.post(
                        self.read_url,
                        {
                            "backup_file": SimpleUploadedFile(
                                "full-backup.dump",
                                b"test archive",
                                content_type="application/octet-stream",
                            ),
                        },
                    )
            self.assertEqual(os.listdir(upload_dir), [])

        self.assertEqual(response.status_code, 200)
        records = response.json()["records"]
        order_record = next(record for record in records if record["model"] == "orders.order")
        user_record = next(record for record in records if record["model"] == "users.customuser")
        self.assertEqual(order_record["pk"], "401")
        self.assertEqual(order_record["fields"]["customer_name"], "Archive Order")
        self.assertEqual(order_record["fields"]["order_date"], "1404-03-15")
        self.assertNotIn("password", user_record["fields"])
        self.assertEqual(user_record["fields"]["groups"], ["7"])
        self.assertNotIn("secret-hash", response.content.decode("utf-8"))
        command = pg_restore.call_args.args[0]
        self.assertIn("--data-only", command)
        self.assertIn("--file=-", command)
        self.assertNotIn("--dbname", command)
        self.assertIn("orders_order", command)
        self.assertIn("users_customuser_groups", command)
        self.assertEqual(Order.objects.count(), 0)

    def test_dump_export_applies_date_filter_without_changing_live_data(self):
        pg_restore_output = (
            b"COPY public.orders_order (id, customer_name, order_date) FROM stdin;\n"
            b"601\tArchive Old\t2025-03-01\n"
            b"602\tArchive New\t2025-06-05\n"
            b"\\.\n"
        )

        with patch(
            "maintenance.views.subprocess.Popen",
            return_value=FakePgRestoreProcess(pg_restore_output),
        ):
            response = self.client.post(
                self.export_url,
                {
                    "backup_file": SimpleUploadedFile(
                        "full-backup.dump",
                        b"test archive",
                        content_type="application/octet-stream",
                    ),
                    "start_date": "1404-02-01",
                },
            )

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        exported_values = [
            cell.value
            for row in workbook["سفارش‌ها"].iter_rows(min_row=4)
            for cell in row
        ]
        self.assertIn("Archive New", exported_values)
        self.assertNotIn("Archive Old", exported_values)
        self.assertEqual(Order.objects.count(), 0)

    def test_user_backup_export_never_includes_password_hashes(self):
        password_hash = "pbkdf2_sha256$untrusted-archived-hash"
        fixture = [{
            "model": "users.customuser",
            "pk": 201,
            "fields": {
                "username": "archived-user",
                "password": password_hash,
                "full_name": "کاربر آرشیوی",
            },
        }]
        uploaded_file = SimpleUploadedFile(
            "users-backup.json",
            json.dumps(fixture, ensure_ascii=False).encode("utf-8"),
            content_type="application/json",
        )

        response = self.client.post(
            self.export_url,
            {"backup_file": uploaded_file},
        )

        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        exported_values = [
            cell.value
            for row in workbook["کاربران"].iter_rows()
            for cell in row
        ]
        self.assertNotIn(password_hash, exported_values)

    def test_temporary_upload_file_is_removed_after_export(self):
        fixture = [{
            "model": "orders.order",
            "pk": 301,
            "fields": {
                "order_date": "1404-03-15",
                "customer_name": "سفارش آرشیوی",
            },
        }]
        contents = json.dumps(fixture, ensure_ascii=False).encode("utf-8")
        contents += b" " * (64 * 1024)

        with tempfile.TemporaryDirectory() as upload_dir:
            with override_settings(
                FILE_UPLOAD_TEMP_DIR=upload_dir,
                FILE_UPLOAD_MAX_MEMORY_SIZE=1,
            ):
                response = self.client.post(
                    self.export_url,
                    {
                        "backup_file": SimpleUploadedFile(
                            "orders-backup.json",
                            contents,
                            content_type="application/json",
                        ),
                    },
                )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(os.listdir(upload_dir), [])
