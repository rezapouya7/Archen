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

import logging
import os
import subprocess
import tempfile
from pathlib import Path

from django.apps import apps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import management
from django.core.management.color import no_style
from django.db import connection, transaction
from django.db.models import AutoField, BigAutoField, SmallAutoField
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

logger = logging.getLogger(__name__)

from inventory.models import Material, Part, Product
from production_line.models import ProductionLog, ProductStock
from production_line.utils import get_user_role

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
        from django.conf import settings

        # English: read the connection parameters from the active DATABASES
        # configuration so the backup always targets the same database the
        # application uses.  Environment variables (DB_*) take precedence,
        # mirroring settings.py.  No credentials are hard-coded here.
        db_conf = getattr(settings, "DATABASES", {}).get("default", {})
        db_name = os.environ.get("DB_NAME") or db_conf.get("NAME") or ""
        db_user = os.environ.get("DB_USER") or db_conf.get("USER") or ""
        db_host = os.environ.get("DB_HOST") or db_conf.get("HOST") or "127.0.0.1"
        db_port = os.environ.get("DB_PORT") or str(db_conf.get("PORT") or "5432")
        db_password = os.environ.get("DB_PASSWORD") or db_conf.get("PASSWORD") or ""

        if not db_name:
            return HttpResponse(
                "تنظیمات اتصال به پایگاه‌داده یافت نشد؛ ابتدا DB_NAME را تنظیم کنید.",
                status=500,
                content_type="text/plain; charset=utf-8",
            )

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
            capture_output=True,
            env=env,
        )
        if result.returncode != 0:
            err = result.stderr.decode("utf-8", errors="ignore")
            return HttpResponse(
                f"خطا در تولید پشتیبان پایگاه‌داده:\n{err}",
                status=500,
                content_type="text/plain; charset=utf-8",
            )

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
    except Exception as exc:
        return HttpResponse(
            f"خطا در تولید پشتیبان پایگاه‌داده: {exc}",
            status=500,
            content_type="text/plain; charset=utf-8",
        )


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

    try:
        # Persist uploaded dump to a temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.dump') as tmp:
            for chunk in uploaded_file.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name

        try:
            from django.conf import settings

            # English: same DATABASES-driven configuration as the backup view.
            db_conf = getattr(settings, "DATABASES", {}).get("default", {})
            db_name = os.environ.get("DB_NAME") or db_conf.get("NAME") or ""
            db_user = os.environ.get("DB_USER") or db_conf.get("USER") or ""
            db_host = os.environ.get("DB_HOST") or db_conf.get("HOST") or "127.0.0.1"
            db_port = os.environ.get("DB_PORT") or str(db_conf.get("PORT") or "5432")
            db_password = os.environ.get("DB_PASSWORD") or db_conf.get("PASSWORD") or ""

            env = os.environ.copy()
            if db_password:
                env["PGPASSWORD"] = db_password

            # Simple text status file next to the uploaded dump for operators.
            status_path = f"{tmp_path}.status.txt"
            try:
                with open(status_path, "a", encoding="utf-8") as sf:
                    sf.write("شروع بازگردانی پشتیبان پایگاه‌داده...\n")
            except Exception:
                status_path = None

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
                "--no-owner",
                "--no-privileges",
                "-v",
                tmp_path,
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                env=env,
            )
            # IMPORTANT:
            # Do NOT touch the Django session (messages framework) after pg_restore,
            # because the restore may have dropped/recreated the session tables.
            # Any attempt to save the current session would then raise
            # SessionInterrupted. We intentionally avoid setting messages here.
            err_text = result.stderr.decode("utf-8", errors="ignore")
            # Append final status to the sidecar text file (if we could open it)
            if status_path is not None:
                try:
                    with open(status_path, "a", encoding="utf-8") as sf:
                        if result.returncode == 0:
                            sf.write("بازگردانی با موفقیت انجام شد.\n")
                        else:
                            sf.write("خطا در بازگردانی پشتیبان پایگاه‌داده:\n")
                            if err_text:
                                sf.write(err_text)
                                if not err_text.endswith("\n"):
                                    sf.write("\n")
                except Exception:
                    pass

            if result.returncode != 0:
                # Surface the error via server logs; user will see a generic failure.
                try:
                    import logging
                    logging.getLogger(__name__).error(
                        "PostgreSQL restore failed: %s", err_text
                    )
                except Exception:
                    pass
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
    except Exception as exc:
        messages.error(request, f"خطا در ذخیره فایل پشتیبان: {exc}")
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
    except Exception as e:
        return HttpResponse(f"خطا در تولید پشتیبان: {e}", status=500)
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
    """
    Align database sequences with the current max PK to avoid collisions.

    English: this used to call PostgreSQL-only functions (pg_get_serial_sequence
    / setval) unconditionally, which raised OperationalError on SQLite and
    MySQL. Django's ``sequence_reset_sql`` does the right thing per backend and
    is a no-op on databases that do not use sequences (SQLite), so delegate to
    it and skip work we cannot perform.
    """
    if not model_labels:
        return
    models = []
    for label in model_labels:
        model = apps.get_model(label)
        if isinstance(model._meta.pk, AutoField | BigAutoField | SmallAutoField):
            models.append(model)

    if not models:
        return

    statements = connection.ops.sequence_reset_sql(no_style(), models)
    if not statements:
        # Backend does not use sequences (e.g. SQLite AUTOINCREMENT via rowid).
        return

    with connection.cursor() as cursor:
        for sql in statements:
            cursor.execute(sql)


def _restore_from_upload(
    request,
    success_message: str,
    models: list[str] | None = None,
) -> tuple[bool, str | None]:
    """Common restore flow using Django loaddata. Returns (ok, error_message)."""
    uploaded_file = request.FILES.get('file') or request.FILES.get('backup_file')
    if not uploaded_file:
        return False, "هیچ فایلی برای بارگذاری انتخاب نشده است."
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
        except Exception as e:
            # IMPORTANT: mark the surrounding @transaction.atomic block for
            # rollback before returning. Swallowing the exception here without
            # this used to let the caller COMMIT, so a malformed upload deleted
            # every row that _clear_models_for_restore had just removed.
            transaction.set_rollback(True)
            logging.getLogger(__name__).exception(
                "Per-app restore failed; rolled back: %s", e
            )
            return False, f"خطا در بارگذاری پشتیبان: {e}"
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass
    except Exception as exc:
        transaction.set_rollback(True)
        logging.getLogger(__name__).exception("Restore upload failed: %s", exc)
        return False, f"خطا در ذخیره فایل پشتیبان: {exc}"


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
