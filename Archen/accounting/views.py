# PATH: /Archen/accounting/views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.contrib import messages
from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.db import models
from django.utils.translation import gettext_lazy as _
from datetime import date, datetime, timedelta
import os
import json
import jdatetime
import uuid

# Import the FinanceRecordForm from the local forms module rather than
# from production_line.  The form was moved into the accounting app as
# part of decoupling accounting logic from the production line.
from .forms import FinanceRecordForm
from production_line.utils import get_user_role


class FinanceRecord(models.Model):
    """Single receivable/payable entry used in the accounting dashboard."""

    RECORD_TYPE_CHOICES = [
        ("receivable", _("بستانکاری")),
        ("payable", _("بدهکاری")),
    ]

    entity_name = models.CharField(
        max_length=255,
        verbose_name=_("نام شخص/شرکت"),
    )
    amount = models.PositiveBigIntegerField(
        verbose_name=_("مبلغ (ریال)"),
    )
    record_type = models.CharField(
        max_length=20,
        choices=RECORD_TYPE_CHOICES,
        verbose_name=_("نوع حساب"),
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("توضیحات"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("زمان ایجاد"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("آخرین ویرایش"),
    )

    class Meta:
        app_label = "accounting"
        verbose_name = _("رکورد مالی")
        verbose_name_plural = _("رکوردهای مالی")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["record_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.entity_name} - {self.amount} - {self.record_type}"


def _parse_finance_timestamp(raw_value):
    """Return a Gregorian datetime for the stored Jalali timestamp."""
    if not raw_value:
        return None
    try:
        jdt = jdatetime.datetime.strptime(raw_value, '%Y-%m-%d %H:%M:%S')
        return jdt.togregorian()
    except Exception:
        try:
            # Fallback: try parsing as ISO string in Gregorian space
            return datetime.fromisoformat(raw_value)
        except Exception:
            return None


def _jalali_label(greg_date: date, fmt: str = '%Y/%m/%d') -> str:
    try:
        return jdatetime.date.fromgregorian(date=greg_date).strftime(fmt)
    except Exception:
        return greg_date.strftime('%Y-%m-%d')


def _shift_month(base: date, offset: int) -> date:
    """Return the first day of the month shifted by ``offset`` months."""
    total_months = (base.year * 12 + base.month - 1) + offset
    year = total_months // 12
    month = total_months % 12 + 1
    return date(year, month, 1)


def _shift_year(base: date, offset: int) -> date:
    return date(base.year + offset, 1, 1)


def _floor_to_period(target: date, period: str) -> date:
    if period == 'daily':
        return target
    if period == 'weekly':
        return target - timedelta(days=target.weekday())
    if period == 'monthly':
        return target.replace(day=1)
    if period == 'yearly':
        return target.replace(month=1, day=1)
    return target


def _build_finance_series(records, period: str):
    """Aggregate finance records into time buckets for the requested period."""
    period = period if period in {'daily', 'weekly', 'monthly', 'yearly'} else 'daily'

    now = timezone.localtime()
    today = now.date()
    # Helpers (Jalali)
    def _j_from_greg(gd: date) -> jdatetime.date:
        return jdatetime.date.fromgregorian(date=gd)
    WEEKDAYS = ['شنبه','یکشنبه','دوشنبه','سه‌شنبه','چهارشنبه','پنجشنبه','جمعه']
    MONTHS = ['فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند']

    if period in ('daily','weekly'):
        # Build current Jalali week (Saturday → Friday) using Jalali arithmetic
        g_today = today
        j_today = _j_from_greg(g_today)
        # Find start of current Jalali week (last Saturday)
        # Jalali weekday: 0=Saturday ... 6=Friday
        j_weekday = j_today.weekday()  # 0..6 with Saturday=0 in jdatetime
        j_week_start = j_today - jdatetime.timedelta(days=j_weekday)
        # Build 7 days in Jalali, then convert to Gregorian anchors
        j_days = [j_week_start + jdatetime.timedelta(days=d) for d in range(7)]
        bucket_keys = [jd.togregorian() for jd in j_days]
        labels = [jd.strftime('%Y/%m/%d') for jd in j_days]
        labels_display = [WEEKDAYS[i] for i in range(7)]
        # Highlight today's index using Jalali weekday index
        highlight_idx = j_weekday
    elif period == 'monthly':
        # Current Jalali year months Farvardin..Esfand
        j_today = _j_from_greg(today)
        year = j_today.year
        bucket_keys = [jdatetime.date(year, m, 1).togregorian() for m in range(1, 13)]
        labels = [f"{year}/{m:02d}" for m in range(1, 13)]
        labels_display = MONTHS[:]
        highlight_idx = j_today.month - 1
    else:  # yearly
        # Build last 5 years + current year using Jalali year numbers.
        j_today = _j_from_greg(today)
        j_current = j_today.year
        # Labels are Jalali years from current-5 .. current (6 items)
        labels = [str(y) for y in range(j_current - 5, j_current + 1)]
        labels_display = labels[:]
        highlight_idx = len(labels) - 1  # current year should be solid
        # For aggregation buckets, map each label year to the corresponding
        # Gregorian start-of-Jalali-year to floor records by Jalali year.
        bucket_keys = []
        for y in range(j_current - 5, j_current + 1):
            try:
                g_start = jdatetime.date(y, 1, 1).togregorian()
            except Exception:
                # Fallback to Gregorian Jan 1st if conversion fails
                g_start = date(y, 1, 1)
            bucket_keys.append(g_start)

    # Aggregate values per bucket
    if period == 'monthly':
        # Special handling: group by Jalali months of the current year
        j_year = jdatetime.date.fromgregorian(date=today).year
        month_totals = {m: {'receivable': 0, 'payable': 0} for m in range(1, 13)}
        for record in records:
            greg_dt = record.get('gregorian_dt')
            if not greg_dt:
                continue
            try:
                jdt = jdatetime.date.fromgregorian(date=greg_dt.date())
            except Exception:
                continue
            if jdt.year != j_year:
                continue
            try:
                amount = int(record.get('amount', 0))
            except Exception:
                amount = 0
            record_type = record.get('record_type')
            if record_type == 'receivable':
                month_totals[jdt.month]['receivable'] += amount
            elif record_type == 'payable':
                month_totals[jdt.month]['payable'] += amount
        receivable_series = [int(month_totals[m]['receivable']) for m in range(1, 13)]
        payable_series = [int(month_totals[m]['payable']) for m in range(1, 13)]
        net_series = [rec - pay for rec, pay in zip(receivable_series, payable_series)]
    else:
        aggregates = {key: {'receivable': 0, 'payable': 0} for key in bucket_keys}
        for record in records:
            greg_dt = record.get('gregorian_dt')
            if not greg_dt:
                continue
            if period == 'yearly':
                # Floor by Jalali year: find the greatest bucket_start <= record date
                bucket = None
                for start in bucket_keys:
                    if greg_dt.date() >= start:
                        bucket = start
                if bucket is None:
                    continue
            elif period == 'weekly':
                # Map by Jalali day index within the current week range
                jdt = jdatetime.date.fromgregorian(date=greg_dt.date())
                # If record falls within this Jalali week, pick its corresponding Gregorian anchor
                if jdt < j_days[0] or jdt > j_days[-1]:
                    continue
                day_idx = (jdt - j_days[0]).days
                bucket = bucket_keys[day_idx]
            else:
                bucket = _floor_to_period(greg_dt.date(), period)
                if bucket not in aggregates:
                    continue
            try:
                amount = int(record.get('amount', 0))
            except Exception:
                amount = 0
            record_type = record.get('record_type')
            if record_type == 'receivable':
                aggregates[bucket]['receivable'] += amount
            elif record_type == 'payable':
                aggregates[bucket]['payable'] += amount
        receivable_series = [int(aggregates[key]['receivable']) for key in bucket_keys]
        payable_series = [int(aggregates[key]['payable']) for key in bucket_keys]
        net_series = [rec - pay for rec, pay in zip(receivable_series, payable_series)]

    return {
        'labels': labels,
        'labels_display': labels_display,
        'highlight_index': highlight_idx,
        'receivable': receivable_series,
        'payable': payable_series,
        'net': net_series,
    }


def _load_legacy_finance_records():
    """
    Load legacy JSON-based finance records if the data file exists.

    Comments: This helper keeps backward compatibility with older deployments
    that stored records in production_line/accounting JSON files. It should be
    used only as a bootstrap step when the SQL table is still empty.
    """
    old_file = os.path.join(settings.BASE_DIR, 'production_line', 'finance_records.json')
    data_dir = os.path.join(settings.BASE_DIR, 'accounting')
    data_file = os.path.join(data_dir, 'finance_records.json')

    try:
        os.makedirs(data_dir, exist_ok=True)
        if os.path.exists(old_file) and not os.path.exists(data_file):
            try:
                os.replace(old_file, data_file)
            except Exception:
                with open(old_file, 'r', encoding='utf-8') as src, open(
                    data_file, 'w', encoding='utf-8'
                ) as dst:
                    dst.write(src.read())
    except Exception:
        # Ignore filesystem errors; fallback to empty dataset.
        return []

    try:
        if os.path.exists(data_file):
            with open(data_file, 'r', encoding='utf-8') as f:
                return json.load(f) or []
    except Exception:
        return []
    return []


def _bootstrap_legacy_finance_records():
    """
    Import legacy JSON records into the FinanceRecord model once.

    Comments: If the SQL table already has rows, this is a no-op. Otherwise we
    read the legacy JSON payload (if present), normalize it and create model
    instances so that the dashboard can operate fully on the database.
    """
    if FinanceRecord.objects.exists():
        return

    legacy_records = _load_legacy_finance_records()
    if not legacy_records:
        return

    from django.db import transaction

    with transaction.atomic():
        for rec in legacy_records:
            entity_name = (rec.get('entity_name') or '').strip()
            if not entity_name:
                continue
            try:
                raw_amount = rec.get('amount', 0)
                amount = int(str(raw_amount).replace(',', '').strip() or "0")
            except Exception:
                amount = 0
            record_type = (rec.get('record_type') or '').strip()
            if record_type not in {'receivable', 'payable'}:
                continue
            description = (rec.get('description') or '').strip()
            obj = FinanceRecord.objects.create(
                entity_name=entity_name,
                amount=amount,
                record_type=record_type,
                description=description,
            )
            created_dt = _parse_finance_timestamp(rec.get('created_at'))
            if created_dt:
                try:
                    if timezone.is_naive(created_dt):
                        created_dt = timezone.make_aware(
                            created_dt,
                            timezone.get_default_timezone(),
                        )
                except Exception:
                    # If conversion fails, keep the default timestamp.
                    created_dt = None
            if created_dt:
                try:
                    FinanceRecord.objects.filter(pk=obj.pk).update(
                        created_at=created_dt,
                        updated_at=created_dt,
                    )
                except Exception:
                    # Do not fail the import on timestamp issues.
                    continue


@login_required
def dashboard(request):
    """Render the accounting dashboard, allowing managers to view and add finance records."""
    # Allow manager and accountant
    if get_user_role(request.user) not in {"manager", "accountant"}:
        return HttpResponseForbidden("فقط مدیر می‌تواند این بخش را مشاهده کند.")

    # One-time import from legacy JSON storage (if applicable).
    _bootstrap_legacy_finance_records()

    # Instantiate the form for adding a new record
    form = FinanceRecordForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        cleaned = form.cleaned_data.copy()
        amount_val = cleaned.get('amount')
        if amount_val is not None:
            try:
                amount = int(str(amount_val).replace(',', '').strip())
            except Exception:
                amount = 0
        else:
            amount = 0
        FinanceRecord.objects.create(
            entity_name=(cleaned.get('entity_name') or '').strip(),
            amount=amount,
            record_type=cleaned.get('record_type') or '',
            description=(cleaned.get('description') or '').strip(),
        )
        messages.success(request, "حساب مالی با موفقیت ثبت شد.")
        return redirect('accounting:dashboard')

    # Load records from the database for display and aggregation
    records = list(FinanceRecord.objects.all().order_by('-created_at'))

    finance_records = []
    for rec in records:
        rt = rec.record_type or ''
        if rt == 'receivable':
            rt_label = 'بستانکاری'
        elif rt == 'payable':
            rt_label = 'بدهکاری'
        else:
            rt_label = rt
        try:
            created_str = timezone.localtime(rec.created_at).strftime('%Y-%m-%d %H:%M:%S')
        except Exception:
            created_str = str(rec.created_at)
        finance_records.append(
            {
                'id': rec.id,
                'entity_name': rec.entity_name,
                'amount': rec.amount,
                'record_type': rt,
                'record_type_label': rt_label,
                'description': rec.description,
                'created_at': created_str,
            }
        )

    # Aggregate totals for chart
    try:
        total_receivable = sum(int(r.amount or 0) for r in records if r.record_type == 'receivable')
        total_payable = sum(int(r.amount or 0) for r in records if r.record_type == 'payable')
    except Exception:
        total_receivable = 0
        total_payable = 0

    selected_period_raw = request.GET.get('period', 'daily')
    selected_period = selected_period_raw if selected_period_raw in {'daily', 'weekly', 'monthly', 'yearly'} else 'daily'
    series_records = []
    for rec in records:
        try:
            gdt = timezone.localtime(rec.created_at)
        except Exception:
            gdt = rec.created_at
        series_records.append(
            {
                'amount': rec.amount,
                'record_type': rec.record_type,
                'gregorian_dt': gdt,
            }
        )
    series = _build_finance_series(series_records, selected_period)

    initial_payload = {
        'chart': {
            'labels': series['labels'],
            'labels_display': series['labels_display'],
            'highlight_index': series['highlight_index'],
            'receivable': series['receivable'],
            'payable': series['payable'],
            'net': series['net'],
        },
        'totals': {
            'receivable': total_receivable,
            'payable': total_payable,
            'net': total_receivable - total_payable,
        },
        'period': selected_period,
    }

    context = {
        'finance_records': finance_records,
        'finance_form': form,
        'finance_chart_labels': ['بستانکاری', 'بدهکاری'],
        'finance_chart_data': [total_receivable, total_payable],
        'finance_totals': {
            'receivable': total_receivable,
            'payable': total_payable,
            'net': total_receivable - total_payable,
        },
        'timeline_labels': series['labels'],
        'timeline_labels_display': series['labels_display'],
        'timeline_highlight': series['highlight_index'],
        'timeline_receivable': series['receivable'],
        'timeline_payable': series['payable'],
        'timeline_net': series['net'],
        'selected_period': selected_period,
        'finance_initial_payload': initial_payload,
    }
    return render(request, 'accounting/dashboard.html', context)


@require_POST
@login_required
def update_finance_record(request):
    # Allow manager and accountant to edit per requirements
    if get_user_role(request.user) not in {"manager", "accountant"}:
        return HttpResponseForbidden("فقط مدیر می‌تواند این بخش را ویرایش کند.")

    try:
        payload = json.loads(request.body.decode('utf-8'))
    except Exception:
        return JsonResponse({'ok': False, 'error': 'درخواست نامعتبر است.'}, status=400)

    record_id_raw = (payload.get('id') or '').strip()
    if not record_id_raw:
        return JsonResponse({'ok': False, 'error': 'شناسه رکورد ارسال نشده است.'}, status=400)

    try:
        record_id = int(record_id_raw)
    except Exception:
        return JsonResponse({'ok': False, 'error': 'شناسه رکورد نامعتبر است.'}, status=400)

    try:
        target = FinanceRecord.objects.get(pk=record_id)
    except FinanceRecord.DoesNotExist:
        return JsonResponse({'ok': False, 'error': 'رکورد یافت نشد.'}, status=404)

    entity_name = (payload.get('entity_name') or '').strip()
    description = (payload.get('description') or '').strip()
    amount_raw = payload.get('amount')
    record_type = (payload.get('record_type') or '').strip()

    if not entity_name:
        return JsonResponse({'ok': False, 'error': 'نام نمی‌تواند خالی باشد.'}, status=400)

    try:
        amount = int(str(amount_raw).replace(',', '').strip())
    except Exception:
        return JsonResponse({'ok': False, 'error': 'مبلغ نامعتبر است.'}, status=400)

    if record_type not in {'receivable', 'payable'}:
        return JsonResponse({'ok': False, 'error': 'نوع حساب نامعتبر است.'}, status=400)

    target.entity_name = entity_name
    target.amount = amount
    target.record_type = record_type
    target.description = description
    try:
        target.save(update_fields=['entity_name', 'amount', 'record_type', 'description', 'updated_at'])
    except Exception as exc:
        return JsonResponse({'ok': False, 'error': f'خطا در ذخیره: {exc}'}, status=500)

    records = list(FinanceRecord.objects.all().order_by('-created_at'))

    try:
        total_receivable = sum(int(r.amount or 0) for r in records if r.record_type == 'receivable')
        total_payable = sum(int(r.amount or 0) for r in records if r.record_type == 'payable')
    except Exception:
        total_receivable = 0
        total_payable = 0

    selected_period_raw = payload.get('period') or 'daily'
    selected_period = selected_period_raw if selected_period_raw in {'daily', 'weekly', 'monthly', 'yearly'} else 'daily'
    series_records = []
    for rec in records:
        try:
            gdt = timezone.localtime(rec.created_at)
        except Exception:
            gdt = rec.created_at
        series_records.append(
            {
                'amount': rec.amount,
                'record_type': rec.record_type,
                'gregorian_dt': gdt,
            }
        )
    series = _build_finance_series(series_records, selected_period)

    record_type_label = 'بستانکاری' if record_type == 'receivable' else 'بدهکاری'

    return JsonResponse(
        {
            'ok': True,
            'record': {
                'id': target.id,
                'entity_name': entity_name,
                'amount': amount,
                'record_type': record_type,
                'record_type_label': record_type_label,
                'description': description,
            },
            'totals': {
                'receivable': total_receivable,
                'payable': total_payable,
                'net': total_receivable - total_payable,
            },
            'chart': {
                'period': selected_period,
                'labels': series['labels'],
                'labels_display': series['labels_display'],
                'highlight_index': series['highlight_index'],
                'receivable': series['receivable'],
                'payable': series['payable'],
                'net': series['net'],
            },
        }
    )


@require_POST
@login_required
def bulk_delete_records(request):
    """Delete one or more finance records by IDs (POST with 'ids').

    Comments: Accepts multiple 'ids' form field values from the dashboard table.
    Only managers and accountants are permitted per business rule.
    """
    if get_user_role(request.user) not in {"manager", "accountant"}:
        return HttpResponseForbidden("فقط مدیر می‌تواند این بخش را حذف کند.")

    ids = request.POST.getlist('ids')
    if not ids:
        messages.warning(request, "هیچ ردیفی انتخاب نشده است.")
        return redirect('accounting:dashboard')

    try:
        id_ints = [int(str(x).strip()) for x in ids if str(x).strip()]
    except Exception:
        messages.error(request, "شناسه رکورد نامعتبر است.")
        return redirect('accounting:dashboard')

    if not id_ints:
        messages.warning(request, "هیچ ردیفی انتخاب نشده است.")
        return redirect('accounting:dashboard')

    qs = FinanceRecord.objects.filter(pk__in=id_ints)
    before = qs.count()
    deleted, _ = qs.delete()
    if deleted:
        messages.success(request, f"{deleted} رکورد حذف شد.")
    else:
        if before:
            messages.info(request, "رکوردی حذف نشد.")
        else:
            messages.warning(request, "هیچ رکوردی یافت نشد.")

    return redirect('accounting:dashboard')
