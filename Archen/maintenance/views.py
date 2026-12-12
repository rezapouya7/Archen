# PATH: /Archen/maintenance/views.py
# Archen/Archen/maintenance/views.py
"""
Views for the maintenance app.

This module centralizes potentially destructive actions such as purging
production logs, zeroing inventory counts and rebuilding stocks.  It also
provides simple backup and restore endpoints for administrators.  All
views in this module are restricted to authenticated managers via
runtime checks using the shared ``get_user_role`` helper from the
production_line app.
"""

from django.apps import apps
from django.conf import settings
from django.db import connection
from django.db.models import AutoField, BigAutoField, SmallAutoField
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.views.decorators.http import require_POST
from django.db import transaction
from django.core import management
from django_jalali.db import models as jmodels
import tempfile
import os
import json
import re
import subprocess
import logging
import threading
from pathlib import Path

from production_line.utils import get_user_role
from production_line.models import ProductionLog, ProductStock
from inventory.models import Part, Material, Product


logger = logging.getLogger(__name__)
MAX_BACKUP_UPLOAD_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_INSPECTOR_BYTES = 50 * 1024 * 1024
MAX_ARCHIVE_INSPECTOR_EXTRACTED_BYTES = 100 * 1024 * 1024
MAX_ARCHIVE_INSPECTOR_RECORDS = 250000
ARCHIVE_INSPECTOR_PG_RESTORE_TIMEOUT_SECONDS = 60
POSTGRES_COPY_ESCAPES = {
    ord("\\"): b"\\",
    ord("b"): b"\b",
    ord("f"): b"\f",
    ord("n"): b"\n",
    ord("r"): b"\r",
    ord("t"): b"\t",
    ord("v"): b"\v",
}

ARCHIVE_INSPECTOR_MODELS = {
    'accounting.financerecord': {
        'title': 'حسابداری',
        'date_field': 'created_at',
    },
    'inventory.material': {
        'title': 'مواد اولیه',
        'date_field': 'created_at',
    },
    'inventory.part': {
        'title': 'قطعات',
        'date_field': 'created_at',
    },
    'inventory.product': {
        'title': 'محصولات',
        'date_field': 'created_at',
    },
    'inventory.productcomponent': {
        'title': 'قطعات تشکیل‌دهنده محصولات',
    },
    'inventory.productmaterial': {
        'title': 'مواد تشکیل‌دهنده محصولات',
    },
    'inventory.productmodel': {
        'title': 'مدل‌های محصول',
    },
    'jobs.productionjob': {
        'title': 'کارهای تولید',
        'date_field': 'created_at',
    },
    'orders.order': {
        'title': 'سفارش‌ها',
        'date_field': 'order_date',
    },
    'orders.orderitem': {
        'title': 'اقلام سفارش',
        'date_relation': {
            'model': 'orders.order',
            'field': 'order',
        },
    },
    'production_line.productionline': {
        'title': 'خطوط تولید',
    },
    'production_line.productstock': {
        'title': 'موجودی محصولات',
    },
    'production_line.productionlog': {
        'title': 'گزارش تولید',
        'date_field': 'jdate',
    },
    'users.customuser': {
        'title': 'کاربران',
        'date_field': 'date_joined',
    },
}


# Shared model sets for per-app backup/restore
INVENTORY_MODELS = [
    'inventory.ProductModel',
    'inventory.Product',
    'inventory.Part',
    'inventory.Material',
    'inventory.ProductComponent',
    'inventory.ProductMaterial',
]
ACCOUNTING_MODELS = ['accounting.FinanceRecord']
PRODUCTION_MODELS = [
    'production_line.ProductionLine',
    'production_line.ProductStock',
    'production_line.ProductionLog',
]
JOBS_MODELS = ['jobs.ProductionJob']
ORDERS_MODELS = ['orders.Order', 'orders.OrderItem']
USERS_MODELS = ['users.CustomUser']


def _user_is_manager_or_superuser(user) -> bool:
    """Allow managers or Django superusers to access view-only maintenance UI."""
    return bool(user and (user.is_superuser or get_user_role(user) == "manager"))


@login_required
def maintenance_view(request):
    """Render the maintenance dashboard for managers only."""
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return render(request, "maintenance/maintenance.html", {
        "is_superuser": request.user.is_superuser,
    })


def _archive_inspector_model_config() -> dict:
    """Build safe display metadata for supported archived application models."""
    config = {}
    for label, spec in ARCHIVE_INSPECTOR_MODELS.items():
        model = apps.get_model(label)
        fields = []
        for field in model._meta.get_fields():
            if not (field.concrete or field.many_to_many):
                continue
            if field.name in {"password", "user_permissions"}:
                continue
            fields.append({
                "name": field.name,
                "label": str(field.verbose_name),
            })
        config[label] = {
            **spec,
            "fields": fields,
            "primary_key_label": "شناسه",
        }
    return config


def _read_archive_inspector_fixture(uploaded_file) -> list[dict]:
    """Read and validate a supported JSON fixture without restoring it."""
    if not uploaded_file:
        raise ValueError("فایل پشتیبان انتخاب نشده است.")
    if not uploaded_file.name.lower().endswith(".json"):
        raise ValueError("فقط فایل‌های پشتیبان JSON تفکیکی قابل بررسی هستند.")
    if uploaded_file.size > MAX_ARCHIVE_INSPECTOR_BYTES:
        raise ValueError("حجم فایل از سقف ۵۰ مگابایت بیشتر است.")

    raw_data = uploaded_file.read(MAX_ARCHIVE_INSPECTOR_BYTES + 1)
    if len(raw_data) > MAX_ARCHIVE_INSPECTOR_BYTES:
        raise ValueError("حجم فایل از سقف ۵۰ مگابایت بیشتر است.")
    try:
        records = json.loads(raw_data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("محتوای فایل JSON معتبر نیست.") from exc

    if not isinstance(records, list):
        raise ValueError("ساختار فایل پشتیبان باید فهرست استاندارد Django باشد.")
    if len(records) > MAX_ARCHIVE_INSPECTOR_RECORDS:
        raise ValueError("تعداد رکوردهای فایل از حد مجاز بیشتر است.")

    supported_models = ARCHIVE_INSPECTOR_MODELS
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("ساختار یکی از رکوردهای فایل معتبر نیست.")
        model_label = record.get("model")
        if not isinstance(model_label, str) or model_label not in supported_models:
            display_label = model_label[:120] if isinstance(model_label, str) else "نامعتبر"
            raise ValueError(
                f"مدل «{display_label}» در این ابزار پشتیبانی نمی‌شود."
            )
        if not isinstance(record.get("fields"), dict):
            raise ValueError("ساختار فیلدهای یکی از رکوردهای فایل معتبر نیست.")
    return records


def _decode_postgres_copy_field(value: bytes) -> str | None:
    if value == b"\\N":
        return None

    decoded = bytearray()
    index = 0
    while index < len(value):
        character = value[index]
        if character != ord("\\"):
            decoded.append(character)
            index += 1
            continue

        index += 1
        if index >= len(value):
            raise ValueError("ساختار دادهٔ فایل .dump معتبر نیست.")
        character = value[index]
        if character in POSTGRES_COPY_ESCAPES:
            decoded.extend(POSTGRES_COPY_ESCAPES[character])
            index += 1
        elif character == ord("x"):
            index += 1
            start = index
            while index < len(value) and index - start < 2:
                if value[index] not in b"0123456789abcdefABCDEF":
                    break
                index += 1
            if index == start:
                raise ValueError("ساختار دادهٔ فایل .dump معتبر نیست.")
            decoded.append(int(value[start:index], 16))
        elif character in b"01234567":
            start = index
            while index < len(value) and index - start < 3 and value[index] in b"01234567":
                index += 1
            octal_value = int(value[start:index], 8)
            if octal_value > 255:
                raise ValueError("ساختار دادهٔ فایل .dump معتبر نیست.")
            decoded.append(octal_value)
        else:
            decoded.append(character)
            index += 1

    try:
        return decoded.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("فایل .dump باید با کدگذاری UTF-8 قابل خواندن باشد.") from exc


def _read_archive_inspector_dump(uploaded_file) -> list[dict]:
    """Extract allowlisted table data from a custom PostgreSQL dump without restoring it."""
    if not uploaded_file:
        raise ValueError("فایل پشتیبان انتخاب نشده است.")
    if not uploaded_file.name.lower().endswith(".dump"):
        raise ValueError("فقط فایل کامل PostgreSQL با پسوند .dump در این مسیر پذیرفته می‌شود.")
    if uploaded_file.size > MAX_ARCHIVE_INSPECTOR_BYTES:
        raise ValueError("حجم فایل از سقف ۵۰ مگابایت بیشتر است.")

    config = _archive_inspector_model_config()
    table_models = {}
    table_relations = {}
    for label, spec in config.items():
        model = apps.get_model(label)
        visible_fields = {field["name"] for field in spec["fields"]}
        table_models[model._meta.db_table] = {
            "label": label,
            "pk_column": model._meta.pk.column,
            "columns": {
                field.column: {
                    "name": field.name,
                    "jalali_date": isinstance(field, jmodels.jDateField),
                    "field": field,
                }
                for field in model._meta.concrete_fields
                if field.name in visible_fields
            },
        }
        for field in model._meta.many_to_many:
            if field.name not in visible_fields:
                continue
            through = field.remote_field.through
            source_field = through._meta.get_field(field.m2m_field_name())
            target_field = through._meta.get_field(field.m2m_reverse_field_name())
            table_relations[through._meta.db_table] = {
                "label": label,
                "field_name": field.name,
                "source_column": source_field.column,
                "target_column": target_field.column,
            }

    archive_path = None
    process = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".dump",
            delete=False,
            dir=getattr(settings, "FILE_UPLOAD_TEMP_DIR", None),
        ) as archive_file:
            archive_path = archive_file.name
            uploaded_bytes = 0
            for chunk in uploaded_file.chunks():
                uploaded_bytes += len(chunk)
                if uploaded_bytes > MAX_ARCHIVE_INSPECTOR_BYTES:
                    raise ValueError("حجم فایل از سقف ۵۰ مگابایت بیشتر است.")
                archive_file.write(chunk)

        command = [
            "pg_restore",
            "--data-only",
            "--no-owner",
            "--no-privileges",
            "--no-comments",
            "--schema=public",
            "--file=-",
        ]
        for table_name in (*table_models, *table_relations):
            command.extend(["--table", table_name])
        command.append(archive_path)

        environment = os.environ.copy()
        environment["PGCLIENTENCODING"] = "UTF8"
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=environment,
            )
        except FileNotFoundError as exc:
            raise ArchiveInspectorUnavailable(
                "ابزار pg_restore روی سرور نصب نیست؛ فایل .dump قابل بررسی نیست."
            ) from exc

        if process.stdout is None:
            raise RuntimeError("pg_restore did not provide an output stream")

        timed_out = threading.Event()

        def stop_after_timeout():
            timed_out.set()
            try:
                process.kill()
            except OSError:
                pass

        timer = threading.Timer(
            ARCHIVE_INSPECTOR_PG_RESTORE_TIMEOUT_SECONDS,
            stop_after_timeout,
        )
        timer.daemon = True
        timer.start()

        copy_header = re.compile(
            rb'^COPY (?:(?:"(?P<quoted_schema>[^"]+)"|(?P<schema>[A-Za-z_][A-Za-z0-9_]*))\.)?'
            rb'(?:"(?P<quoted_table>[^"]+)"|(?P<table>[A-Za-z_][A-Za-z0-9_]*)) '
            rb'\((?P<columns>.+)\) FROM stdin;$'
        )
        records = []
        many_to_many_values = {}
        copy_state = None
        extracted_bytes = 0
        pending = bytearray()

        def process_line(line: bytes):
            nonlocal copy_state
            line = line.rstrip(b"\r")
            if copy_state is None:
                match = copy_header.fullmatch(line)
                if not match:
                    return
                schema = match.group("quoted_schema") or match.group("schema") or b"public"
                table_name = match.group("quoted_table") or match.group("table")
                try:
                    schema = schema.decode("ascii")
                    table_name = table_name.decode("ascii")
                except UnicodeDecodeError:
                    return
                if schema != "public":
                    return
                if table_name in table_models:
                    copy_state = {
                        "kind": "model",
                        **table_models[table_name],
                    }
                elif table_name in table_relations:
                    copy_state = {
                        "kind": "relation",
                        **table_relations[table_name],
                    }
                else:
                    return
                columns = [
                    column.strip().strip(b'"').decode("ascii")
                    for column in match.group("columns").split(b",")
                ]
                copy_state["copy_columns"] = columns
                return

            if line == b"\\.":
                copy_state = None
                return

            values = line.split(b"\t")
            if len(values) != len(copy_state["copy_columns"]):
                raise ValueError("ساختار دادهٔ فایل .dump معتبر نیست.")
            row = {
                column: _decode_postgres_copy_field(value)
                for column, value in zip(copy_state["copy_columns"], values)
            }
            if copy_state["kind"] == "relation":
                source_pk = row.get(copy_state["source_column"])
                target_pk = row.get(copy_state["target_column"])
                if source_pk is not None and target_pk is not None:
                    key = (
                        copy_state["label"],
                        str(source_pk),
                        copy_state["field_name"],
                    )
                    many_to_many_values.setdefault(key, []).append(target_pk)
                return

            primary_key = row.get(copy_state["pk_column"])
            if primary_key is None:
                raise ValueError("رکوردی بدون شناسه در فایل .dump پیدا شد.")
            fields = {}
            for column, field_config in copy_state["columns"].items():
                if column not in row:
                    continue
                value = row[column]
                if value is not None and field_config["jalali_date"]:
                    value = field_config["field"].to_python(value).isoformat()
                fields[field_config["name"]] = value
            records.append({
                "model": copy_state["label"],
                "pk": primary_key,
                "fields": fields,
            })
            if len(records) > MAX_ARCHIVE_INSPECTOR_RECORDS:
                raise ValueError("تعداد رکوردهای فایل از حد مجاز بیشتر است.")

        try:
            stdout = process.stdout
            while True:
                chunk = stdout.read1(64 * 1024)
                if not chunk:
                    break
                extracted_bytes += len(chunk)
                if extracted_bytes > MAX_ARCHIVE_INSPECTOR_EXTRACTED_BYTES:
                    raise ValueError("حجم دادهٔ استخراج‌شده از حد مجاز بیشتر است.")

                pending.extend(chunk)
                while True:
                    newline = pending.find(b"\n")
                    if newline < 0:
                        break
                    process_line(bytes(pending[:newline]))
                    del pending[:newline + 1]

            if pending and copy_state is not None:
                process_line(bytes(pending))
            return_code = process.wait()
            if timed_out.is_set():
                raise ValueError("بررسی فایل .dump بیش از زمان مجاز طول کشید.")
            if return_code != 0:
                raise ValueError("فایل .dump معتبر نیست یا قالب PostgreSQL آن پشتیبانی نمی‌شود.")
        except Exception:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise
        finally:
            timer.cancel()
            stdout.close()

        if not records:
            raise ValueError("هیچ دادهٔ قابل‌نمایشی از فهرست‌های پشتیبانی‌شده پیدا نشد.")
        record_index = {}
        for record in records:
            record_index[(record["model"], str(record["pk"]))] = record
            for relation in table_relations.values():
                if relation["label"] == record["model"]:
                    record["fields"][relation["field_name"]] = []
        for (label, source_pk, field_name), related_pks in many_to_many_values.items():
            record = record_index.get((label, source_pk))
            if record is not None:
                record["fields"][field_name] = related_pks
        return records
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        if archive_path and os.path.exists(archive_path):
            os.unlink(archive_path)


class ArchiveInspectorUnavailable(Exception):
    """Raised when a required system utility is not installed."""


def _read_archive_inspector_upload(uploaded_file) -> list[dict]:
    if not uploaded_file:
        raise ValueError("فایل پشتیبان انتخاب نشده است.")
    filename = uploaded_file.name.lower()
    if filename.endswith(".json"):
        return _read_archive_inspector_fixture(uploaded_file)
    if filename.endswith(".dump"):
        return _read_archive_inspector_dump(uploaded_file)
    raise ValueError("فقط فایل JSON تفکیکی یا فایل PostgreSQL با پسوند .dump پشتیبانی می‌شود.")


def _archive_date_only(value) -> str | None:
    """Return a fixture date as YYYY-MM-DD for lexical range comparison."""
    if not isinstance(value, str):
        return None
    match = re.match(r"^(\d{4}-\d{2}-\d{2})", value)
    return match.group(1) if match else None


def _archive_order_dates(records: list[dict]) -> dict[str, str]:
    """Index order dates so order-item backups can use their parent order date."""
    order_dates = {}
    for record in records:
        if record.get("model") != "orders.order":
            continue
        order_date = _archive_date_only(record.get("fields", {}).get("order_date"))
        if order_date is not None and record.get("pk") is not None:
            order_dates[str(record["pk"])] = order_date
    return order_dates


def _archive_record_date(
    record: dict,
    config: dict,
    order_dates: dict[str, str],
) -> str | None:
    spec = config[record["model"]]
    date_field = spec.get("date_field")
    if date_field:
        return _archive_date_only(record["fields"].get(date_field))

    relation = spec.get("date_relation")
    if relation:
        related_pk = record["fields"].get(relation["field"])
        if related_pk is not None:
            return order_dates.get(str(related_pk))
    return None


def _filter_archive_inspector_records(
    records: list[dict],
    config: dict,
    *,
    model_filter: str = "",
    search_query: str = "",
    start_date: str = "",
    end_date: str = "",
) -> list[dict]:
    order_dates = _archive_order_dates(records)
    search_query = search_query.strip().casefold()
    filtered = []

    for record in records:
        label = record["model"]
        if model_filter and label != model_filter:
            continue

        spec = config[label]
        date_is_available = bool(spec.get("date_field") or spec.get("date_relation"))
        if (start_date or end_date) and date_is_available:
            record_date = _archive_record_date(record, config, order_dates)
            if record_date is None:
                continue
            if start_date and record_date < start_date:
                continue
            if end_date and record_date > end_date:
                continue

        if search_query:
            searchable = {
                field["name"]: record["fields"].get(field["name"])
                for field in spec["fields"]
            }
            searchable["شناسه"] = record.get("pk")
            search_text = json.dumps(
                searchable,
                ensure_ascii=False,
                default=str,
            ).casefold()
            if search_query not in search_text:
                continue

        filtered.append(record)
    return filtered


def _archive_excel_value(value):
    """Keep uploaded text inert when it is opened in spreadsheet software."""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    if not isinstance(value, str):
        return value

    value = value.encode("utf-8", errors="replace").decode("utf-8")
    stripped = value.lstrip()
    if stripped.startswith(("=", "+", "@")):
        return "'" + value
    if stripped.startswith("-") and not re.fullmatch(r"-\d+(?:\.\d+)?", stripped):
        return "'" + value
    return value


def _build_archive_inspector_xlsx(
    records: list[dict],
    config: dict,
    *,
    start_date: str,
    end_date: str,
) -> bytes:
    """Build a titled, read-only workbook with one sheet per fixture model."""
    from io import BytesIO
    from openpyxl import Workbook
    from utils.xlsx import base_styles, write_table

    grouped = {}
    for record in records:
        grouped.setdefault(record["model"], []).append(record)

    workbook = Workbook()
    workbook.remove(workbook.active)
    styles = base_styles()

    for index, (label, spec) in enumerate(config.items(), start=1):
        model_records = grouped.get(label)
        if not model_records:
            continue

        worksheet = workbook.create_sheet(title=spec["title"][:31])
        worksheet.sheet_view.rightToLeft = True
        fields = spec["fields"]
        headers = [spec["primary_key_label"]] + [field["label"] for field in fields]

        worksheet.merge_cells(
            start_row=1,
            start_column=1,
            end_row=1,
            end_column=len(headers),
        )
        title_cell = worksheet.cell(row=1, column=1, value=spec["title"])
        title_cell.font = styles["title_font"]
        title_cell.alignment = styles["center_header"]

        if spec.get("date_field") or spec.get("date_relation"):
            range_label = f"بازهٔ تاریخ: {start_date or 'ابتدا'} تا {end_date or 'انتها'}"
        else:
            range_label = "این فهرست تاریخ ندارد؛ همهٔ رکوردها درج شده‌اند."
        subtitle = f"{range_label} | تعداد رکورد: {len(model_records)}"
        worksheet.merge_cells(
            start_row=2,
            start_column=1,
            end_row=2,
            end_column=len(headers),
        )
        subtitle_cell = worksheet.cell(row=2, column=1, value=subtitle)
        subtitle_cell.font = styles["cell_font"]
        subtitle_cell.alignment = styles["right_cell"]

        rows = []
        for record in model_records:
            row = [_archive_excel_value(record.get("pk"))]
            row.extend(
                _archive_excel_value(record["fields"].get(field["name"]))
                for field in fields
            )
            rows.append(row)

        write_table(
            worksheet,
            headers=headers,
            rows=rows,
            start_row=3,
            table_name=f"ArchiveList{index}",
        )

    if not workbook.sheetnames:
        raise ValueError("در بازه یا جستجوی انتخاب‌شده رکوردی برای خروجی وجود ندارد.")

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


@login_required
def archive_inspector_view(request):
    """Show the browser-only archive inspector to authorized maintenance users."""
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return render(request, "maintenance/archive_inspector.html", {
        "archive_model_config": _archive_inspector_model_config(),
    })


@login_required
@require_POST
def archive_inspector_read(request):
    """Return display-safe data extracted from an uploaded PostgreSQL dump."""
    if not _user_is_manager_or_superuser(request.user):
        return JsonResponse({"error": "دسترسی مجاز نیست."}, status=403)

    uploaded_file = request.FILES.get("backup_file")
    try:
        records = _read_archive_inspector_dump(uploaded_file)
    except ArchiveInspectorUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception as exc:
        logger.error(
            "Archived PostgreSQL backup inspection failed (%s)",
            type(exc).__name__,
        )
        return JsonResponse(
            {"error": "خواندن فایل .dump با خطا مواجه شد."},
            status=500,
        )
    finally:
        if uploaded_file is not None:
            uploaded_file.close()

    response = JsonResponse(
        {"records": records, "count": len(records)},
        json_dumps_params={"ensure_ascii": False},
    )
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_POST
def archive_inspector_export(request):
    """Export filtered archived fixture rows without restoring or persisting them."""
    if not _user_is_manager_or_superuser(request.user):
        return JsonResponse({"error": "دسترسی مجاز نیست."}, status=403)

    uploaded_file = request.FILES.get("backup_file")
    try:
        records = _read_archive_inspector_upload(uploaded_file)
        config = _archive_inspector_model_config()

        start_date = request.POST.get("start_date", "").strip()
        end_date = request.POST.get("end_date", "").strip()
        date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
        for value in (start_date, end_date):
            if value and not date_pattern.fullmatch(value):
                raise ValueError("تاریخ را با قالب YYYY-MM-DD وارد کنید.")
        if start_date and end_date and start_date > end_date:
            raise ValueError("تاریخ شروع نباید پس از تاریخ پایان باشد.")

        model_filter = request.POST.get("model", "").strip()
        if model_filter and model_filter not in config:
            raise ValueError("فهرست انتخاب‌شده معتبر نیست.")

        filtered_records = _filter_archive_inspector_records(
            records,
            config,
            model_filter=model_filter,
            search_query=request.POST.get("search", ""),
            start_date=start_date,
            end_date=end_date,
        )
        workbook_bytes = _build_archive_inspector_xlsx(
            filtered_records,
            config,
            start_date=start_date,
            end_date=end_date,
        )
    except ArchiveInspectorUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except Exception as exc:
        logger.error(
            "Archived backup inspection export failed (%s)",
            type(exc).__name__,
        )
        return JsonResponse(
            {"error": "ساخت فایل Excel با خطا مواجه شد."},
            status=500,
        )
    finally:
        if uploaded_file is not None:
            uploaded_file.close()

    response = HttpResponse(
        workbook_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="archive-backup-report.xlsx"'
    response["Cache-Control"] = "no-store"
    return response


@require_POST
@login_required
@transaction.atomic
def maintenance_action(request):
    """Perform a selected maintenance action.  Only managers may invoke this."""
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")

    action = request.POST.get("action")
    if action == "purge_logs":
        ProductionLog.objects.all().delete()
        messages.success(request, "تمام گزارش‌ها حذف شدند. موجودی‌ها دست‌نخورده باقی ماندند.")
    elif action == "purge_logs_and_zero":
        ProductionLog.objects.all().delete()
        Part.objects.update(stock_cut=0, stock_cnc_tools=0)
        # Ensure all Products have ProductStock records (create if missing)
        # This ensures that all products will be properly zeroed
        for product in Product.objects.all():
            ProductStock.objects.get_or_create(product=product)
        ProductStock.objects.update(
            stock_workpage=0, stock_undercoating=0, stock_painting=0,
            stock_sewing=0, stock_upholstery=0, stock_assembly=0, stock_packaging=0
        )
        # Also zero warehouse raw materials quantities so the inventory list shows zeros
        # English: Ensure Materials list (dashboard › warehouse › raw materials) reflects zero quantities.
        Material.objects.update(quantity=0)
        messages.success(request, "تمام گزارش‌ها حذف و همهٔ موجودی‌ها صفر شدند.")
    elif action == "rebuild_stocks":
        Part.objects.update(stock_cut=0, stock_cnc_tools=0)
        # Ensure all Products have ProductStock records (create if missing)
        for product in Product.objects.all():
            ProductStock.objects.get_or_create(product=product)
        ProductStock.objects.update(
            stock_workpage=0, stock_undercoating=0, stock_painting=0,
            stock_sewing=0, stock_upholstery=0, stock_assembly=0, stock_packaging=0
        )
        for log in ProductionLog.objects.order_by('logged_at').all():
            log.apply_inventory()
        messages.success(request, "موجودی‌ها بر اساس گزارش‌های فعلی مجدداً محاسبه شدند.")
    elif action == "purge_passenger_log":
        from django.conf import settings

        # Truncate passenger log file (if exists) and run cleanup commands.
        log_path = Path(getattr(settings, "BASE_DIR", Path(__file__).resolve().parent)).parent / "passenger.log"
        try:
            log_path.touch(exist_ok=True)
            with open(log_path, "w", encoding="utf-8"):
                pass
        except Exception:
            messages.error(request, f"خطا در پاک کردن فایل لاگ: {log_path}")
            return redirect('maintenance:maintenance')

        commands = [
            ["find", ".", "-type", "d", "-name", ".Identifier", "-exec", "rm", "-r", "{}", "+"],
            ["find", ".", "-type", "d", "-name", ".mypy_cache", "-exec", "rm", "-r", "{}", "+"],
            ["find", ".", "-type", "d", "-name", "__pycache__", "-exec", "rm", "-r", "{}", "+"],
        ]
        base_cwd = str(getattr(settings, "BASE_DIR", Path(__file__).resolve().parent))
        for cmd in commands:
            try:
                subprocess.run(cmd, cwd=base_cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                messages.error(request, "پاک‌سازی فولدرهای موقت با خطا مواجه شد.")
                return redirect('maintenance:maintenance')

        messages.success(request, "فایل لاگ پاک شد و فولدرهای موقت حذف شدند.")
    else:
        messages.error(request, "اقدام نامعتبر.")

    return redirect('maintenance:maintenance')


@login_required
def maintenance_backup(request):
    """
    Create and download a full PostgreSQL database backup using pg_dump.

    This replaces the previous JSON dump logic and uses the server-side
    pg_dump utility to generate a binary/custom format backup.
    """
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")

    try:
        db_config = connection.settings_dict
        db_name = db_config['NAME']
        db_user = db_config.get('USER', '')
        db_host = db_config.get('HOST', '')
        db_password = db_config.get('PASSWORD', '')
        db_port = str(db_config.get('PORT') or '5432')

        env = os.environ.copy()
        if db_password:
            env["PGPASSWORD"] = db_password

        # Run pg_dump and capture output in memory
        cmd = [
            "pg_dump",
            "-U",
            db_user,
            "-h",
            db_host,
            "-p",
            db_port,
            "-F",
            "c",
            "-b",
            "-v",
            db_name,
        ]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=300,
        )
        if result.returncode != 0:
            logger.error(
                "Database backup failed: %s",
                result.stderr.decode("utf-8", errors="replace"),
            )
            return HttpResponse("خطا در تولید پشتیبان پایگاه‌داده.", status=500)

        # Build a dated filename similar to: archenmo_db_backup_1403-07-10_12-30-45.dump
        try:
            import jdatetime

            now = jdatetime.datetime.now()
            date_str = now.strftime("%Y-%m-%d_%H-%M-%S")
        except Exception:
            from django.utils import timezone

            now = timezone.localtime()
            date_str = now.strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"archenmo_db_backup_{date_str}.dump"

        data = result.stdout
        response = HttpResponse(data, content_type="application/octet-stream")
        response["Content-Length"] = str(len(data))
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
    except Exception:
        logger.exception("Database backup failed")
        return HttpResponse("خطا در تولید پشتیبان پایگاه‌داده.", status=500)


@login_required
def maintenance_restore(request):
    """
    Restore the full PostgreSQL database from an uploaded pg_dump file.

    The uploaded file must be a dump created by pg_dump. The restore is
    performed via pg_restore directly on the PostgreSQL server.

    English: no Django transaction is wrapped around this view on purpose —
    pg_restore manages its own transactions and drops/recreates tables over a
    separate connection; a surrounding atomic block would only hold a stale
    database connection while the subprocess runs.
    """
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")

    if request.method != 'POST':
        return redirect('maintenance:maintenance')

    uploaded_file = request.FILES.get('backup_file')
    if not uploaded_file:
        messages.warning(
            request,
            "هیچ فایلی برای بارگذاری انتخاب نشده است.",
        )
        return redirect('maintenance:maintenance')
    if uploaded_file.size > MAX_BACKUP_UPLOAD_BYTES:
        messages.error(request, "حجم فایل پشتیبان از حد مجاز بیشتر است.")
        return redirect('maintenance:maintenance')

    try:
        # Persist uploaded dump to a temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.dump') as tmp:
            for chunk in uploaded_file.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name

        try:
            db_config = connection.settings_dict
            db_name = db_config['NAME']
            db_user = db_config.get('USER', '')
            db_host = db_config.get('HOST', '')
            db_password = db_config.get('PASSWORD', '')
            db_port = str(db_config.get('PORT') or '5432')

            env = os.environ.copy()
            if db_password:
                env["PGPASSWORD"] = db_password

            # Run pg_restore against the target database.
            # Use --clean so existing objects from the backup are dropped
            # before being recreated, to avoid "relation already exists"
            # and duplicate key errors when restoring onto a live database.
            cmd = [
                "pg_restore",
                "-U",
                db_user,
                "-h",
                db_host,
                "-p",
                db_port,
                "-d",
                db_name,
                "--clean",
                "--if-exists",
                "--single-transaction",
                "--no-owner",
                "--no-privileges",
                "-v",
                tmp_path,
            ]
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                timeout=1800,
            )
            # IMPORTANT:
            # Do NOT touch the Django session (messages framework) after pg_restore,
            # because the restore may have dropped/recreated the session tables.
            # Any attempt to save the current session would then raise
            # SessionInterrupted. We intentionally avoid setting messages here.
            err_text = result.stderr.decode("utf-8", errors="ignore")
            if result.returncode != 0:
                logger.error("PostgreSQL restore failed: %s", err_text)
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
    except Exception:
        logger.exception("Database restore failed")
        messages.error(request, "خطا در بازگردانی پایگاه‌داده.")
    return redirect('maintenance:maintenance')


# ---------------------------------------------------------------------------
# Per‑app backup/restore helpers and endpoints
# ---------------------------------------------------------------------------
def _dated_filename(prefix: str) -> str:
    """Return a Persian-dated filename like 'prefix_1403-07-10_12-30-45.json'."""
    try:
        import jdatetime
        now = jdatetime.datetime.now()
        date_str = now.strftime('%Y-%m-%d_%H-%M-%S')
    except Exception:
        from django.utils import timezone
        now = timezone.localtime()
        date_str = now.strftime('%Y-%m-%d_%H-%M-%S')
    # Keep the prefix (may contain Persian text). The filename will be
    # returned as-is; we later set Content-Disposition using RFC5987
    # encoding so non-ASCII characters are preserved for downloads.
    safe_prefix = prefix
    return f"{safe_prefix}_{date_str}.json"


def _dump_models_as_response(models: list[str], filename_prefix: str) -> HttpResponse:
    """Dump the given models via dumpdata and return as downloadable response."""
    out = None
    try:
        from io import StringIO
        out = StringIO()
        # Use natural keys for readability and portability within app boundaries
        management.call_command(
            'dumpdata',
            *models,
            stdout=out,
            indent=2,
            use_natural_foreign_keys=True,
            use_natural_primary_keys=True,
        )
    except Exception:
        logger.exception("App backup failed for models %s", models)
        return HttpResponse("خطا در تولید پشتیبان.", status=500)
    filename = _dated_filename(filename_prefix)
    data = out.getvalue()
    # Serve JSON with UTF-8 charset and provide RFC5987 filename* header
    response = HttpResponse(data, content_type='application/json; charset=utf-8')
    try:
        from urllib.parse import quote
        filename_encoded = quote(filename)
        # filename* is supported by modern browsers and preserves UTF-8 names
        response['Content-Disposition'] = f"attachment; filename*=utf-8''{filename_encoded}"
    except Exception:
        # Fallback - simple filename (may be mangled for non-ascii)
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _clear_models_for_restore(model_labels: list[str]) -> None:
    """Delete existing rows for the given model labels before restoring fixtures."""
    if not model_labels:
        return
    # Reverse order to reduce FK violations when relationships exist.
    for label in reversed(model_labels):
        model = apps.get_model(label)
        model.objects.all().delete()


def _reset_sequences_for_models(model_labels: list[str]) -> None:
    """Align database sequences with the current max PK to avoid collisions."""
    if not model_labels:
        return
    qn = connection.ops.quote_name
    for label in model_labels:
        model = apps.get_model(label)
        pk_field = model._meta.pk
        if not isinstance(pk_field, (AutoField, BigAutoField, SmallAutoField)):
            continue
        table = model._meta.db_table
        column = pk_field.column
        with connection.cursor() as cursor:
            cursor.execute("select pg_get_serial_sequence(%s, %s)", [table, column])
            seq_name = cursor.fetchone()[0]
            if not seq_name:
                continue
            table_q = qn(table)
            column_q = qn(column)
            cursor.execute(
                f"select setval(%s, (select coalesce(max({column_q}), 1) from {table_q}), true)",
                [seq_name],
            )


def _restore_from_upload(
    request,
    success_message: str,
    models: list[str] | None = None,
) -> tuple[bool, str | None]:
    """Common restore flow using Django loaddata. Returns (ok, error_message)."""
    uploaded_file = request.FILES.get('file') or request.FILES.get('backup_file')
    if not uploaded_file:
        return False, "هیچ فایلی برای بارگذاری انتخاب نشده است."
    if uploaded_file.size > MAX_BACKUP_UPLOAD_BYTES:
        return False, "حجم فایل پشتیبان از حد مجاز بیشتر است."
    if not request.user.is_superuser:
        return False, "فقط ادمین می‌تواند این عملیات را انجام دهد."
    model_labels = models or []
    clear_before = request.POST.get('clear_before') == '1'
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix='.json') as tmp:
            for chunk in uploaded_file.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name
        try:
            if clear_before and model_labels:
                _clear_models_for_restore(model_labels)
            management.call_command('loaddata', tmp_path, verbosity=0)
            if model_labels:
                _reset_sequences_for_models(model_labels)
            messages.success(request, success_message)
            return True, None
        except Exception:
            logger.exception("App restore failed for models %s", model_labels)
            return False, "خطا در بارگذاری پشتیبان."
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
    except Exception:
        logger.exception("Failed to save uploaded backup for models %s", model_labels)
        return False, "خطا در ذخیره فایل پشتیبان."


# Inventory: ProductModel, Product, Part, Material, ProductComponent, ProductMaterial
@login_required
def backup_inventory(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    # Persian filename: 'پشتیبان-انبار_YYYY-MM-DD_HH-MM-SS.json'
    return _dump_models_as_response(INVENTORY_MODELS, 'پشتیبان-انبار')


@login_required
@transaction.atomic
def restore_inventory(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان انبار با موفقیت بارگذاری شد.",
        INVENTORY_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')


# Accounting: FinanceRecord model (accounting app)
@login_required
def backup_accounting(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    # Persian filename: 'پشتیبان-حسابداری_YYYY-MM-DD_HH-MM-SS.json'
    return _dump_models_as_response(ACCOUNTING_MODELS, 'پشتیبان-حسابداری')


@login_required
@transaction.atomic
def restore_accounting(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان حسابداری با موفقیت بارگذاری شد.",
        ACCOUNTING_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')


# Production line
@login_required
def backup_production(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return _dump_models_as_response(PRODUCTION_MODELS, 'پشتیبان-خط-تولید')


@login_required
@transaction.atomic
def restore_production(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان خط تولید با موفقیت بارگذاری شد.",
        PRODUCTION_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')


# Jobs
@login_required
def backup_jobs(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return _dump_models_as_response(JOBS_MODELS, 'پشتیبان-کارها')


@login_required
@transaction.atomic
def restore_jobs(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان کارها با موفقیت بارگذاری شد.",
        JOBS_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')


# Orders
@login_required
def backup_orders(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return _dump_models_as_response(ORDERS_MODELS, 'پشتیبان-سفارش‌ها')


@login_required
@transaction.atomic
def restore_orders(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان سفارش‌ها با موفقیت بارگذاری شد.",
        ORDERS_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')


# Users
@login_required
def backup_users(request):
    if not _user_is_manager_or_superuser(request.user):
        return HttpResponseForbidden("فقط مدیر یا ادمین می‌تواند این بخش را مشاهده کند.")
    return _dump_models_as_response(USERS_MODELS, 'پشتیبان-کاربران')


@login_required
@transaction.atomic
def restore_users(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("فقط ادمین می‌تواند این بخش را انجام دهد.")
    if request.method != 'POST':
        return redirect('maintenance:maintenance')
    ok, err = _restore_from_upload(
        request,
        "پشتیبان کاربران با موفقیت بارگذاری شد.",
        USERS_MODELS,
    )
    if not ok and err:
        messages.error(request, err)
    return redirect('maintenance:maintenance')
