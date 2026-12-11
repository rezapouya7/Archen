# PATH: /Archen/accounting/views.py
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.http import require_POST
from datetime import date, timedelta
import jdatetime
import logging


logger = logging.getLogger(__name__)

# Import the FinanceRecordForm from the local forms module rather than
# from production_line.  The form was moved into the accounting app as
# part of decoupling accounting logic from the production line.
from .forms import FinanceRecordForm
from .models import FinanceRecord
from production_line.utils import get_user_role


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


@login_required
def dashboard(request):
    """Render the accounting dashboard, allowing managers to view and add finance records."""
    # Allow manager and accountant
    if get_user_role(request.user) not in {"manager", "accountant"}:
        return HttpResponseForbidden("فقط مدیر می‌تواند این بخش را مشاهده کند.")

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
    except Exception:
        logger.exception('Failed to update finance record %s', record_id)
        return JsonResponse({'ok': False, 'error': 'خطا در ذخیره اطلاعات.'}, status=500)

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
