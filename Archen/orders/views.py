# PATH: /Archen/orders/views.py
# -*- coding: utf-8 -*-
# Archen/orders/views.py

import json
import jdatetime
from django.views.generic import ListView, CreateView, UpdateView  # type: ignore # noqa: E501
from django.urls import reverse_lazy, reverse  # type: ignore
from django.http import JsonResponse  # type: ignore
from django.http import HttpResponse
from django.views import View
from django.shortcuts import redirect, render, get_object_or_404
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import F
from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils.html import escape

from .models import Order, OrderItem
from .forms import OrderForm, _extract_product_ids
from inventory.models import Product
from inventory.models import Part  # update part inventory on order create/update/delete # noqa: E501

from production_line.models import ProductStock  # <-- added
from production_line.models import ProductionLog
from django.db import models  # for Q in job selection logic

from jobs.models import ProductionJob
from jobs.views import _build_progress_state
from .status_utils import effective_status, sync_orders_status
from utils.permissions import RoleRequiredMixin, roles_required


# Maximum rows to show on the orders list when no filters/search are active.
MAX_ORDERS_LIST = 200
ORDER_READ_ROLES = frozenset({'manager', 'seller', 'accountant'})
ORDER_WRITE_ROLES = frozenset({'manager', 'seller'})
ORDER_ADMIN_ROLES = frozenset({'manager'})


def _generate_unique_qr_code(*, exclude_pk=None, max_attempts=6):
    """Return a QR code not used by any existing order."""
    import uuid
    for _ in range(max_attempts):
        candidate = uuid.uuid4().hex
        qs = Order.objects.filter(qr_code=candidate)
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        if not qs.exists():
            return candidate
    raise RuntimeError("Unable to generate a unique QR code after several attempts.")


def _ensure_unique_qr_code(preferred=None, *, exclude_pk=None):
    """
    Use ``preferred`` if it is free; otherwise fall back to a freshly generated
    unique QR code.
    """
    candidate = (preferred or '').strip()
    if candidate:
        qs = Order.objects.filter(qr_code=candidate)
        if exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        if not qs.exists():
            return candidate
    return _generate_unique_qr_code(exclude_pk=exclude_pk)

class OrderListView(LoginRequiredMixin, RoleRequiredMixin, ListView):
    login_url = "/users/login/"
    allowed_roles = ORDER_READ_ROLES
    model = Order
    template_name = 'orders/orders_list.html'
    context_object_name = 'orders'
    ordering = ['-id']
    # Disable pagination to show all orders on the list page
    # This aligns with the client-side search/sort and the request to show all rows
    paginate_by = None

    def get_queryset(self):
        """
        Filter orders by optional ``status`` and apply server-side search when
        a ``search`` query parameter is provided. This enables dynamic, live
        searching across stored fields (database-backed) instead of only
        filtering the visible DOM on the client.
        """
        # Base queryset with related joins for efficient access in templates.
        qs = super().get_queryset().prefetch_related('items__product__product_model', 'jobs')
        # Keep statuses in sync with job states before filtering
        try:
            sync_orders_status(qs)
        except Exception:
            pass
        status_filter = (self.request.GET.get('status') or '').strip()
        if status_filter:
            qs = qs.filter(status=status_filter)
        priority_raw = (self.request.GET.get('priority') or '').strip().lower()
        priority_only = priority_raw in ('1', 'true', 'yes', 'on')
        if priority_only:
            qs = qs.filter(is_priority=True)
        # Apply server-side search across multiple fields if provided
        search_raw = (self.request.GET.get('search') or '').strip()
        if search_raw:
            from django.db.models import Q
            # Normalize whitespace
            qstr = ' '.join(search_raw.split())

            # Helper to create digit-variant strings for broader matching.
            def _variants(s: str) -> list[str]:
                # Returns [raw, ascii_digits, persian_digits, arabic_indic_digits]
                try:
                    raw = s
                    # Map Persian/Arabic-Indic/fullwidth → ASCII
                    def to_ascii_digits(t: str) -> str:
                        out = []
                        for ch in t:
                            code = ord(ch)
                            if 0x06F0 <= code <= 0x06F9:
                                out.append(chr(code - 0x06F0 + ord('0')))
                            elif 0x0660 <= code <= 0x0669:
                                out.append(chr(code - 0x0660 + ord('0')))
                            elif 0xFF10 <= code <= 0xFF19:  # fullwidth digits
                                out.append(chr(code - 0xFF10 + ord('0')))
                            elif 0xFF21 <= code <= 0xFF3A:  # fullwidth A-Z
                                out.append(chr(code - 0xFF21 + ord('A')))
                            elif 0xFF41 <= code <= 0xFF5A:  # fullwidth a-z
                                out.append(chr(code - 0xFF41 + ord('a')))
                            else:
                                out.append(ch)
                        return ''.join(out)

                    ascii_s = to_ascii_digits(raw)
                    # Map ASCII → Persian and ASCII → Arabic-Indic
                    def map_digits(t: str, base: int) -> str:
                        out = []
                        for ch in t:
                            if '0' <= ch <= '9':
                                out.append(chr(ord(ch) - 48 + base))
                            else:
                                out.append(ch)
                        return ''.join(out)

                    persian = map_digits(ascii_s, 0x06F0)
                    arabic = map_digits(ascii_s, 0x0660)
                    variants_list = [raw, ascii_s, persian, arabic]
                    uniq: list[str] = []
                    for v in variants_list:
                        if v not in uniq and v is not None:
                            uniq.append(v)
                    return uniq
                except Exception:
                    return [s]

            variants = _variants(qstr)

            # Collect orders that have a matching selected ProductionJob.
            job_order_ids: set[int] = set()
            try:
                job_q = Q()
                for v in variants:
                    job_q |= Q(job_number__iexact=v)
                if getattr(job_q, "children", None):
                    job_order_ids = {
                        oid for oid in ProductionJob.objects.filter(job_q).values_list('order_id', flat=True) if oid
                    }
            except Exception:
                job_order_ids = set()

            # Determine if the query is purely numeric (after digit normalization)
            ascii_variant = variants[1] if len(variants) > 1 else variants[0]
            digits_only = ''.join(ch for ch in (ascii_variant or '') if ch.isdigit())
            is_numeric_query = bool(digits_only) and digits_only == (ascii_variant or '')

            # Build a broad OR query across all visible fields (form, label, warranty)
            order_fields = [
                'badge_number__icontains',
                'subscription_code__icontains',
                'customer_name__icontains',
                'exhibition_name__icontains',
                'city__icontains',
                'producer__icontains',
                'region__icontains',
                'customer_phone__icontains',
                'driver_phone__icontains',
                'sender__icontains',
                'driver_name__icontains',
                'fabric_description__icontains',
                'fabric_code__icontains',
                'color_code__icontains',
                'description__icontains',
                'status__icontains',
                'model__icontains',
            ]
            related_fields = [
                'items__product__name__icontains',
                'items__product__product_model__name__icontains',
                'items__product__description__icontains',
                'jobs__product__name__icontains',
                'jobs__product__product_model__name__icontains',
            ]

            search_q = Q()
            for v in variants:
                for f in order_fields:
                    search_q |= Q(**{f: v})
                for f in related_fields:
                    search_q |= Q(**{f: v})
            # Support numeric lookups for order id and badge number
            if digits_only:
                try:
                    num_val = int(digits_only)
                    search_q |= Q(id=num_val)
                except Exception:
                    pass
                search_q |= Q(badge_number__iexact=digits_only)

            # Let label/warranty codes (QR-derived with counters) match the base QR
            serial_candidates: set[str] = set()
            for v in variants:
                parts = v.split()
                if parts:
                    serial_candidates.add(''.join(ch for ch in parts[0] if ch.isalnum()))
                compact = ''.join(ch for ch in v if ch.isalnum())
                if compact:
                    serial_candidates.add(compact)
            if not is_numeric_query:
                for candidate in serial_candidates:
                    if candidate:
                        search_q |= Q(qr_code__icontains=candidate)

            # Attempt a date match for Jalali inputs like 1402/07/20 → Gregorian
            # If parse succeeds, filter equality on date fields.
            try:
                import re
                import jdatetime
                ascii_for_date = ascii_variant if 'ascii_variant' in locals() else (variants[0] if variants else '')
                m = re.match(r"^(\d{4})[\-/](\d{1,2})[\-/](\d{1,2})$", ascii_for_date)  # ASCII-digits variant
                if m:
                    jy, jm, jd = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
                    gdate = jdatetime.date(jy, jm, jd).togregorian()
                    search_q |= (
                        Q(order_date=gdate) |
                        Q(delivery_date=gdate) |
                        Q(fabric_entry_date=gdate)
                    )
            except Exception:
                # Ignore date parsing errors; text fields cover most searches.
                pass

            # If there are orders with a matching selected job number, include them explicitly.
            if job_order_ids:
                search_q |= Q(id__in=job_order_ids)

            qs = qs.filter(search_q).distinct()
        has_filters = bool(status_filter or search_raw or priority_only)
        limit_param = (self.request.GET.get('limit') or '').strip().lower()
        is_export = getattr(self, '_exporting', False)
        if has_filters or is_export or limit_param == 'all':
            return qs
        return qs[:MAX_ORDERS_LIST]

    def get_context_data(self, **kwargs):
        """
        Supply additional context for the orders list template, including the
        available status choices and the currently selected status.  The
        ``orders`` key is provided by ListView and will reflect any filtering.
        """
        context = super().get_context_data(**kwargs)
        # Provide status choices for the filter dropdown
        context['status_choices'] = Order.STATUS_CHOICES
        # Current selected status for marking as selected in the template
        context['current_status'] = (self.request.GET.get('status') or '').strip()
        # Pass through search query so the value persists in the input box
        context['search_query'] = (self.request.GET.get('search') or '').strip()
        priority_raw = (self.request.GET.get('priority') or '').strip().lower()
        context['priority_only'] = priority_raw in ('1', 'true', 'yes', 'on')
        # Total count of orders (unfiltered) for status bar display
        try:
            context['orders_total'] = Order.objects.count()
        except Exception:
            context['orders_total'] = 0
        return context

    def render_to_response(self, context, **response_kwargs):
        """Render the full list page always.

        We switched client-side logic to fetch the full page and extract the
        updated tbody + status bar to avoid partial-template issues. Keeping
        server response uniform eliminates template parsing mismatches.
        """
        return super().render_to_response(context, **response_kwargs)


@roles_required(*ORDER_READ_ROLES)
def orders_list_export_xlsx(request):
    """
    Export filtered orders to XLSX. The export mirrors the list filters and
    includes every field surfaced on the edit form in addition to the list
    columns so downstream users get the complete record.
    """
    list_view = OrderListView()
    list_view.request = request
    list_view.args = ()
    list_view.kwargs = {}
    # For exports we always want the complete filtered queryset.
    list_view._exporting = True
    orders_qs = list_view.get_queryset()
    try:
        sync_orders_status(orders_qs)
    except Exception:
        pass
    orders = list(orders_qs)
    order_ids = [o.id for o in orders if getattr(o, 'id', None)]

    jobs_map: dict[int, list[str]] = {}
    if order_ids:
        try:
            from jobs.models import ProductionJob
            job_rows = (ProductionJob.objects
                        .filter(order_id__in=order_ids)
                        .values_list('order_id', 'job_number')
                        .order_by('order_id', 'job_number'))
            for oid, job_number in job_rows:
                jobs_map.setdefault(int(oid), []).append(job_number or '')
        except Exception:
            jobs_map = {}

    def fmt_date(value):
        if not value:
            return ''
        try:
            return value.strftime('%Y/%m/%d')
        except Exception:
            try:
                return jdatetime.date(value.year, value.month, value.day).strftime('%Y/%m/%d')
            except Exception:
                return str(value)

    def join_clean(items):
        cleaned = [str(it).strip() for it in items if str(it).strip()]
        return '، '.join(cleaned)

    rows: list[list[str]] = []
    for order in orders:
        store_name = getattr(order, 'exhibition_name', '') or getattr(order, 'store_name', '') or ''
        status_value = effective_status(order)
        status_label = ''
        try:
            status_label = order.get_status_display()
        except Exception:
            status_label = status_value
        status_label = status_label or status_value
        model_tokens = [tok.strip() for tok in (getattr(order, 'model', '') or '').split(',') if tok.strip()]
        items_summary: list[str] = []
        try:
            for item in order.items.all():
                product_name = getattr(getattr(item, 'product', None), 'name', '') or ''
                if not product_name and getattr(getattr(item, 'product', None), 'product_model', None):
                    try:
                        product_name = item.product.product_model.name or ''
                    except Exception:
                        product_name = ''
                product_name = product_name or f"محصول #{getattr(item, 'product_id', '')}"
                qty = getattr(item, 'quantity', '') or ''
                label = f"{product_name} x{qty}" if qty else product_name
                items_summary.append(label.strip())
        except Exception:
            items_summary = []
        job_numbers = jobs_map.get(getattr(order, 'id', None), [])

        rows.append([
            getattr(order, 'badge_number', '') or '',
            getattr(order, 'customer_name', '') or '',
            store_name,
            fmt_date(getattr(order, 'order_date', None)),
            status_label,
            getattr(order, 'subscription_code', '') or '',
            getattr(order, 'producer', '') or '',
            getattr(order, 'customer_phone', '') or '',
            getattr(order, 'city', '') or '',
            getattr(order, 'driver_phone', '') or '',
            getattr(order, 'sender', '') or '',
            getattr(order, 'driver_name', '') or '',
            fmt_date(getattr(order, 'delivery_date', None)),
            fmt_date(getattr(order, 'fabric_entry_date', None)),
            getattr(order, 'fabric_code', '') or '',
            getattr(order, 'color_code', '') or '',
            getattr(order, 'fabric_description', '') or '',
            getattr(order, 'description', '') or '',
            'بله' if getattr(order, 'is_priority', False) else 'خیر',
            join_clean(model_tokens),
            join_clean(items_summary),
            join_clean(job_numbers),
        ])

    headers = [
        'شماره بیجک',
        'نام مشتری',
        'نام فروشگاه',
        'تاریخ سفارش',
        'وضعیت',
        'کد اشتراک مشتری',
        'تولید کننده',
        'شماره تماس مشتری',
        'شهر',
        'شماره تماس راننده',
        'ارسال کننده',
        'نام راننده',
        'تاریخ تحویل',
        'تاریخ ورود پارچه',
        'کد پارچه',
        'کد رنگ',
        'توضیحات پارچه',
        'توضیحات سفارش',
        'اولویت دارد',
        'مدل‌های انتخاب‌شده',
        'محصولات انتخاب‌شده',
        'شماره کارها',
    ]

    try:
        from utils.xlsx import build_table_response
    except ImportError:
        return HttpResponse("کتابخانه openpyxl نصب نشده است؛ لطفاً با مدیر سیستم تماس بگیرید.", status=500)

    return build_table_response(
        sheet_title="لیست سفارش‌ها",
        report_title="گزارش لیست سفارش‌ها",
        headers=headers,
        rows=rows,
        filename="orders_list.xlsx",
        column_widths=[24] * len(headers),
        table_name="OrdersList",
    )


@roles_required(*ORDER_READ_ROLES)
def warranty_card(request):
    """Render the print-ready warranty card template.

    If an order QR image URL is available via querystring (e.g., ?qr=...), pass
    it to the template as ``order.qr_image_url``-compatible context.
    """
    qr = (request.GET.get('qr') or '').strip()
    order_id = request.GET.get('order')
    ctx = {}
    if order_id:
        order = get_object_or_404(Order, pk=order_id)
        ctx['order'] = order
    elif qr:
        ctx['order'] = type('OrderCtx', (), {'qr_image_url': qr})()
    # Accept direct data URL for QR image from the form page to ensure exact match
    qr_img = (request.GET.get('qr_img') or '').strip()
    if qr_img:
        # Force use this image URL in template
        if 'order' in ctx and ctx['order'] is not None:
            setattr(ctx['order'], 'qr_image_url', qr_img)
        else:
            ctx['order'] = type('OrderCtx', (), {'qr_image_url': qr_img})()
    # Optional field overrides from query params to reflect unsaved edits in the form.
    # This allows the warranty card to mirror current inputs without requiring a DB save.
    try:
        ov_exhibition = (request.GET.get('exhibition_name') or '').strip()
        ov_customer = (request.GET.get('customer_name') or '').strip()
        ov_badge = (request.GET.get('badge_number') or '').strip()
        ov_order_date = (request.GET.get('order_date') or '').strip()
        ov_delivery_date = (request.GET.get('delivery_date') or '').strip()
        if 'order' in ctx and ctx['order'] is not None:
            if ov_exhibition:
                setattr(ctx['order'], 'exhibition_name', ov_exhibition)
                # Backwards alias if any old template references remain
                setattr(ctx['order'], 'store_name', ov_exhibition)
            if ov_customer:
                setattr(ctx['order'], 'customer_name', ov_customer)
            if ov_badge:
                setattr(ctx['order'], 'badge_number', ov_badge)
            if ov_order_date:
                setattr(ctx['order'], 'order_date', ov_order_date)
            if ov_delivery_date:
                setattr(ctx['order'], 'delivery_date', ov_delivery_date)
    except Exception:
        pass

    # Provide provisional qr for create flow parity (same as form context key)
    if not ctx.get('order') or not getattr(ctx.get('order'), 'qr_code', None):
        try:
            import uuid as _uuid
            ctx['pre_qr_code'] = _uuid.uuid4().hex
        except Exception:
            ctx['pre_qr_code'] = ''

    # Compute a display-only serial string (English digits + uppercase) strictly for the card
    def _to_english_upper(s: str) -> str:
        """Convert Persian/Arabic-Indic digits to ASCII and uppercase letters.

        This affects only the warranty card serial display (not stored data).
        """
        out: list[str] = []
        for ch in str(s or ""):
            code = ord(ch)
            # Persian digits U+06F0..U+06F9
            if 0x06F0 <= code <= 0x06F9:
                out.append(chr(code - 0x06F0 + ord('0')))
                continue
            # Arabic-Indic digits U+0660..U+0669
            if 0x0660 <= code <= 0x0669:
                out.append(chr(code - 0x0660 + ord('0')))
                continue
            # Keep only ASCII alnum; uppercase letters; drop others for display
            ch_u = ch.upper()
            if ('A' <= ch_u <= 'Z') or ('0' <= ch_u <= '9'):
                out.append(ch_u)
            # ignore other symbols/spaces to guarantee ASCII-only output
        return ''.join(out)

    raw_code = ''
    try:
        raw_code = getattr(ctx.get('order'), 'qr_code', '') if ctx.get('order') else ''
    except Exception:
        raw_code = ''
    if not raw_code:
        raw_code = ctx.get('pre_qr_code', '')
    cleaned = ''
    try:
        cleaned = _to_english_upper(str(raw_code))
    except Exception:
        cleaned = str(raw_code or '')
    if not cleaned:
        try:
            cleaned = _to_english_upper(str(ctx.get('pre_qr_code', '')))
        except Exception:
            cleaned = str(ctx.get('pre_qr_code', '') or '')
    # Final guard: convert ASCII letters+digits to FULLWIDTH (consistent glyph set)
    def _to_fullwidth_ascii(s: str) -> str:
        out: list[str] = []
        for ch in s:
            if '0' <= ch <= '9':
                out.append(chr(ord(ch) - 48 + 0xFF10))
            elif 'A' <= ch <= 'Z':
                out.append(chr(ord(ch) - 65 + 0xFF21))
            else:
                out.append(ch)
        return ''.join(out)

    ctx['serial_display'] = _to_fullwidth_ascii((cleaned or '')[:12])
    return render(request, 'orders/warranty.html', ctx)


@roles_required(*ORDER_READ_ROLES)
def warranty_card_serial(request, serial: str):
    """Render warranty card using a short serial in the path.

    This avoids putting long data (like data-URI images) in the URL. It tries
    to resolve the serial as an order's ``qr_code`` first to populate fields;
    otherwise it uses the given serial as a provisional QR code.
    """
    ctx: dict = {}

    # Try to resolve to an existing order by qr_code
    try:
        order = Order.objects.filter(qr_code=serial).first()
    except Exception:
        order = None
    if order is not None:
        ctx['order'] = order
    else:
        # No order found; carry the provided serial as a provisional QR code
        ctx['pre_qr_code'] = str(serial or '').strip()

    # Optional field overrides from query params (remain small), so print can
    # reflect unsaved edits without a long URL. These are safe, short fields.
    try:
        ov_exhibition = (request.GET.get('exhibition_name') or '').strip()
        ov_customer = (request.GET.get('customer_name') or '').strip()
        ov_badge = (request.GET.get('badge_number') or '').strip()
        ov_order_date = (request.GET.get('order_date') or '').strip()
        ov_delivery_date = (request.GET.get('delivery_date') or '').strip()
        if 'order' in ctx and ctx['order'] is not None:
            if ov_exhibition:
                setattr(ctx['order'], 'exhibition_name', ov_exhibition)
                setattr(ctx['order'], 'store_name', ov_exhibition)  # legacy alias
            if ov_customer:
                setattr(ctx['order'], 'customer_name', ov_customer)
            if ov_badge:
                setattr(ctx['order'], 'badge_number', ov_badge)
            if ov_order_date:
                setattr(ctx['order'], 'order_date', ov_order_date)
            if ov_delivery_date:
                setattr(ctx['order'], 'delivery_date', ov_delivery_date)
        else:
            # Build a lightweight context object so template fields resolve
            any_override = any([ov_exhibition, ov_customer, ov_badge, ov_order_date, ov_delivery_date])
            if any_override:
                ctx['order'] = type('OrderCtx', (), {})()
                if ov_exhibition:
                    setattr(ctx['order'], 'exhibition_name', ov_exhibition)
                    setattr(ctx['order'], 'store_name', ov_exhibition)
                if ov_customer:
                    setattr(ctx['order'], 'customer_name', ov_customer)
                if ov_badge:
                    setattr(ctx['order'], 'badge_number', ov_badge)
                if ov_order_date:
                    setattr(ctx['order'], 'order_date', ov_order_date)
                if ov_delivery_date:
                    setattr(ctx['order'], 'delivery_date', ov_delivery_date)
    except Exception:
        pass

    # Serial text used on the card (ASCII-only, then rendered as FULLWIDTH for consistency)
    def _to_english_upper(s: str) -> str:
        out: list[str] = []
        for ch in str(s or ""):
            code = ord(ch)
            if 0x06F0 <= code <= 0x06F9:  # Persian digits
                out.append(chr(code - 0x06F0 + ord('0')))
                continue
            if 0x0660 <= code <= 0x0669:  # Arabic-Indic digits
                out.append(chr(code - 0x0660 + ord('0')))
                continue
            ch_u = ch.upper()
            if ('A' <= ch_u <= 'Z') or ('0' <= ch_u <= '9'):
                out.append(ch_u)
        return ''.join(out)

    def _to_fullwidth_ascii(s: str) -> str:
        out: list[str] = []
        for ch in s:
            if '0' <= ch <= '9':
                out.append(chr(ord(ch) - 48 + 0xFF10))
            elif 'A' <= ch <= 'Z':
                out.append(chr(ord(ch) - 65 + 0xFF21))
            else:
                out.append(ch)
        return ''.join(out)

    raw_code = ''
    try:
        raw_code = getattr(ctx.get('order'), 'qr_code', '') if ctx.get('order') else ''
    except Exception:
        raw_code = ''
    if not raw_code:
        raw_code = ctx.get('pre_qr_code', '')
    cleaned = _to_english_upper(str(raw_code or ''))
    ctx['serial_display'] = _to_fullwidth_ascii((cleaned or '')[:12])

    return render(request, 'orders/warranty.html', ctx)


@roles_required(*ORDER_READ_ROLES)
def order_label(request, pk: int):
    """Render the print-ready label page for a single order.

    The template shows per-product labels using the layout inspired by
    the provided Label.xlsx file.
    """

    def _to_english_upper(s: str) -> str:
        """Normalize QR code to ASCII uppercase letters and digits."""
        out: list[str] = []
        for ch in str(s or ""):
            code = ord(ch)
            # Persian digits
            if 0x06F0 <= code <= 0x06F9:
                out.append(chr(code - 0x06F0 + ord("0")))
                continue
            # Arabic-Indic digits
            if 0x0660 <= code <= 0x0669:
                out.append(chr(code - 0x0660 + ord("0")))
                continue
            ch_u = ch.upper()
            if ("A" <= ch_u <= "Z") or ("0" <= ch_u <= "9"):
                out.append(ch_u)
        return "".join(out)

    def _to_fullwidth_ascii(s: str) -> str:
        """Convert ASCII letters/digits to FULLWIDTH glyphs for visual consistency."""
        out: list[str] = []
        for ch in s:
            if "0" <= ch <= "9":
                out.append(chr(ord(ch) - 48 + 0xFF10))
            elif "A" <= ch <= "Z":
                out.append(chr(ord(ch) - 65 + 0xFF21))
            else:
                out.append(ch)
        return "".join(out)

    order = get_object_or_404(
        Order.objects.prefetch_related("items__product__product_model"),
        pk=pk,
    )

    # Build the same base serial string used on the warranty card, limited to 12 chars.
    raw_code = getattr(order, "qr_code", "") or ""
    cleaned = _to_english_upper(raw_code)
    serial_base = _to_fullwidth_ascii((cleaned or "")[:12]) if cleaned else ""

    # Build per-item product codes: "<serial_base> <index>" where the whole
    # string is rendered using the same FULLWIDTH ASCII mapping so that both
    # the base and the appended index are visually English (non-localized).
    def _item_quantity(it) -> int:
        try:
            qty_val = int(getattr(it, "quantity", 1) or 1)
            return qty_val if qty_val > 0 else 1
        except Exception:
            return 1

    label_items: list[dict] = []
    items = list(order.items.all())
    label_counter = 1
    base_ascii_serial = (cleaned or "")[:12]
    for item in items:
        qty = _item_quantity(item)
        for _ in range(qty):
            code_value = ""
            if cleaned:
                ascii_code = f"{base_ascii_serial} {label_counter}"
                code_value = _to_fullwidth_ascii(ascii_code)
            label_items.append({"item": item, "code": code_value})
            label_counter += 1

    context = {
        "order": order,
        "serial_base": serial_base,
        "label_items": label_items,
    }
    return render(request, "orders/label.html", context)


@roles_required(*ORDER_READ_ROLES)
def order_badge_label(request, pk: int):
    """Render one printable badge label for each product job assigned to an order."""
    label_sizes = {
        "4x3": {"width": 40, "height": 30},
        "5x4": {"width": 50, "height": 40},
    }
    selected_size = request.GET.get("size", "4x3")
    if selected_size not in label_sizes:
        selected_size = "4x3"

    order = get_object_or_404(Order, pk=pk)
    jobs = (
        ProductionJob.objects.filter(order=order, product__isnull=False)
        .select_related("product")
        .order_by("job_number")
    )
    context = {
        "order": order,
        "badge_labels": jobs,
        "selected_size": selected_size,
        "label_width": label_sizes[selected_size]["width"],
        "label_height": label_sizes[selected_size]["height"],
    }
    return render(request, "orders/badge_label.html", context)


def qr_image_svg(request, code: str):
    """Generate and return a real QR code as SVG for the given ``code``.

    - Uses the lightweight ``qrcode`` library with the SVG image factory,
      so no Pillow dependency is required.
    - Falls back to a simple placeholder SVG only if the library is missing
      or generation fails for any reason.
    """
    try:
        import qrcode  # type: ignore
        from qrcode.image.svg import SvgPathImage  # type: ignore

        qr = qrcode.QRCode(
            version=None,  # automatically determine the minimal version
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,  # cell size; overall SVG will scale without blur
            border=0,    # outer quiet zone handled by layout CSS
        )
        qr_data = code or ""
        try:
            if code:
                if not (code.startswith("http://") or code.startswith("https://")):
                    public_url = request.build_absolute_uri(
                        reverse("orders:public_order_summary", args=[code])
                    )
                    qr_data = public_url
                else:
                    qr_data = code
        except Exception:
            qr_data = code or ""

        qr.add_data(qr_data)
        qr.make(fit=True)
        img = qr.make_image(image_factory=SvgPathImage)
        # ``to_string()`` returns bytes containing the SVG markup
        svg_bytes = img.to_string()
        return HttpResponse(svg_bytes, content_type="image/svg+xml; charset=utf-8")
    except Exception:
        # Fallback placeholder to ensure something is visible and printable
        svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="280" height="280" viewBox="0 0 280 280">
  <rect x="0" y="0" width="280" height="280" fill="#fff" stroke="#000"/>
  <rect x="10" y="10" width="260" height="260" fill="#fff" stroke="#000" stroke-width="2"/>
  <text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle" font-family="monospace" font-size="12">{escape(code)}</text>
  <text x="50%" y="88%" dominant-baseline="middle" text-anchor="middle" font-family="sans-serif" font-size="10">QR placeholder</text>
</svg>'''
        return HttpResponse(svg, content_type='image/svg+xml; charset=utf-8')


def public_order_summary(request, serial: str):
    """Public read-only order summary page for QR scans.

    This view is intentionally unauthenticated so that customers can scan
    a QR code from any device and see the current status of their order,
    related jobs, process flow and daily production logs.
    """
    serial = (serial or "").strip()
    order = (
        Order.objects.filter(qr_code=serial)
        .prefetch_related("items__product__product_model", "jobs__product__product_model")
        .first()
    )
    if not order:
        return render(
            request,
            "orders/public_order_summary.html",
            {
                "order": None,
                "serial": serial,
                "items_with_codes": [],
                "jobs": [],
                "overall_progress": 0,
            },
            status=404,
        )

    jobs_qs = (
        ProductionJob.objects.filter(order=order)
        .select_related("product", "part")
        .order_by("created_at")
    )
    jobs_list = list(jobs_qs)
    try:
        # English: reflect the job-derived status for DISPLAY only. This is a
        # public, unauthenticated page - it must never write to the database
        # (persist=True previously let anonymous scans mutate order status
        # and even detach jobs from orders).
        computed_status = effective_status(order, jobs=jobs_list, persist=False)
        if computed_status:
            order.status = computed_status
    except Exception:
        pass

    jobs_data = []
    progress_values: list[int] = []

    for job in jobs_list:
        allowed_sections = getattr(job, "allowed_sections", []) or []
        progress_payload = _build_progress_state(job, allowed_sections)
        flow_items = progress_payload.get("items", [])
        cursor = int(progress_payload.get("cursor") or 0)
        flow_length = int(progress_payload.get("flow_length") or 0)

        if flow_length > 0:
            percent = int(round((cursor / flow_length) * 100))
        else:
            percent = 0
        # If job is marked completed or has finished_at, clamp to 100%.
        if getattr(job, "status", "") == "completed" or getattr(job, "finished_at", None):
            percent = 100

        progress_values.append(percent)

        logs = (
            ProductionLog.objects.filter(job=job)
            .select_related("product", "part", "user")
            .order_by("logged_at")
        )

        jobs_data.append(
            {
                "instance": job,
                "progress_percent": percent,
                "flow_items": flow_items,
                "logs": logs,
            }
        )

    overall_progress = 0
    if progress_values:
        overall_progress = int(round(sum(progress_values) / len(progress_values)))

    # Reuse the same QR serial display logic as the warranty card.
    def _to_english_upper(s: str) -> str:
        out: list[str] = []
        for ch in str(s or ""):
            code = ord(ch)
            if 0x06F0 <= code <= 0x06F9:
                out.append(chr(code - 0x06F0 + ord("0")))
                continue
            if 0x0660 <= code <= 0x0669:
                out.append(chr(code - 0x0660 + ord("0")))
                continue
            ch_u = ch.upper()
            if ("A" <= ch_u <= "Z") or ("0" <= ch_u <= "9"):
                out.append(ch_u)
        return "".join(out)

    def _to_fullwidth_ascii(s: str) -> str:
        out: list[str] = []
        for ch in s:
            if "0" <= ch <= "9":
                out.append(chr(ord(ch) - 48 + 0xFF10))
            elif "A" <= ch <= "Z":
                out.append(chr(ord(ch) - 65 + 0xFF21))
            else:
                out.append(ch)
        return "".join(out)

    raw_code = getattr(order, "qr_code", "") or serial
    cleaned = _to_english_upper(raw_code)
    serial_display = _to_fullwidth_ascii((cleaned or "")[:12]) if cleaned else ""

    def _item_quantity(it) -> int:
        try:
            qty_val = int(getattr(it, "quantity", 1) or 1)
            return qty_val if qty_val > 0 else 1
        except Exception:
            return 1

    # Mirror the label-printing logic so the same codes (and counts) appear here.
    items_with_codes: list[dict] = []
    base_ascii_serial = (cleaned or "")[:12]
    label_counter = 1
    for item in list(order.items.all()):
        qty = _item_quantity(item)
        codes: list[str] = []
        for _ in range(qty):
            code_val = ""
            if cleaned:
                ascii_code = f"{base_ascii_serial} {label_counter}"
                code_val = _to_fullwidth_ascii(ascii_code)
            codes.append(code_val)
            label_counter += 1
        items_with_codes.append({"item": item, "codes": codes})

    context = {
        "order": order,
        "serial": serial,
        "serial_display": serial_display,
        "items_with_codes": items_with_codes,
        "jobs": jobs_data,
        "overall_progress": overall_progress,
    }
    return render(request, "orders/public_order_summary.html", context)

class _ItemsSaverMixin:
    """Helpers to persist requested_products -> OrderItem rows."""

    def _auto_status_from_jobs(self, jobs):
        """Derive automatic order status based on selected job labels."""
        jobs_list = list(jobs or [])
        if not jobs_list:
            return 'در انتظار'
        completed = [j for j in jobs_list if str(getattr(j, 'job_label', '') or '') == 'completed']
        if len(completed) == len(jobs_list):
            return 'در انبار'
        return 'در حال ساخت'

    def _resolve_final_status(self, requested_status, jobs, old_status=None, force_ship=False):
        """
        Apply status rules:
        - If user requests ارسال شده/لغو شده/گارانتی, honor it (shipping only when all jobs are تولید شده,
          unless the previous status was already ارسال شده).
        - When force_ship is True, allow ارسال شده regardless of job completion (used when a driver phone exists).
        - Otherwise, status follows the automatic value derived from jobs.
        """
        auto_status = self._auto_status_from_jobs(jobs)
        req = (requested_status or '').strip()
        if req in ('ارسال شده', 'لغو شده', 'گارانتی'):
            if req == 'ارسال شده' and not force_ship and old_status != 'ارسال شده' and auto_status != 'در انبار':
                return None, auto_status, "برای تغییر وضعیت به «ارسال شده» باید همه شماره کارها برچسب «تولید شده» داشته باشند."
            return req or auto_status, auto_status, None
        return auto_status, auto_status, None

    def _save_items_from_requested(self, order, requested_map, old_status=None):
        """
        Persist the requested products into OrderItem rows.

        Parameters:
            order:        The Order instance being created or updated.
            requested_map: A dict mapping product_id to quantity.
            old_status:   The previous status of the order before this save, or None for new orders.

        English: this method intentionally does NOT adjust parts/materials
        inventory.  Stock movements are owned by the production logging
        system (``ProductionLog.apply_inventory``); order items only record
        what the customer requested.  Earlier revisions computed BOM deltas
        here but never applied them (``Product.components`` does not exist);
        that dead code has been removed so the behaviour matches the code.
        """
        # Normalize requested_map keys to ints
        pids = [int(pid) for pid in requested_map.keys()]
        products = {p.id: p for p in Product.objects.filter(id__in=pids)}

        # Remove all existing items (they will be recreated)
        try:
            order.items.all().delete()
        except Exception:
            OrderItem.objects.filter(order=order).delete()

        # Build new OrderItem instances
        bulk_items = []
        for pid, qty in requested_map.items():
            product = products.get(int(pid))
            q = int(qty) if qty is not None else 1
            if product and q > 0:
                bulk_items.append(OrderItem(order=order, product=product, quantity=q))

        # Save new items to DB
        if bulk_items:
            OrderItem.objects.bulk_create(bulk_items)

    def _auto_set_in_stock_status(self, order):
        """
        If all jobs linked to this order are completed (label or status),
        move order status to ``در انبار`` unless already shipped/cancelled/warranty.
        """
        try:
            from jobs.models import ProductionJob
            jobs_qs = ProductionJob.objects.filter(order=order)
            if not jobs_qs.exists():
                return False
            incomplete = jobs_qs.exclude(models.Q(job_label='completed') | models.Q(status='completed'))
            if incomplete.exists():
                return False
            current = str(getattr(order, "status", "") or "").strip()
            if current in ('ارسال شده', 'لغو شده', 'گارانتی', 'در انبار'):
                return False
            order.status = 'در انبار'
            order.save(update_fields=['status'])
            return True
        except Exception:
            return False

    def _adjust_packaging_stock_for_status(self, order, old_status=None):
        """
        When status changes to/from 'ارسال شده', update ProductStock.stock_packaging
        by the quantities of order items.
        """
        try:
            new_status = str(getattr(order, "status", "") or "").strip()
            prev_status = str(old_status or "").strip()
            if new_status == prev_status:
                return
            items = list(order.items.select_related('product'))
        except Exception:
            return

        def apply_delta(sign: int):
            for item in items:
                if not getattr(item, "product", None):
                    continue
                try:
                    qty = int(getattr(item, "quantity", 0) or 0)
                except Exception:
                    qty = 0
                if qty <= 0:
                    continue
                stock, _ = ProductStock.objects.get_or_create(product=item.product)
                stock.stock_packaging = (getattr(stock, "stock_packaging", 0) or 0) + (sign * qty)
                stock.save(update_fields=['stock_packaging'])

        if new_status == 'ارسال شده' and prev_status != 'ارسال شده':
            apply_delta(-1)
        elif prev_status == 'ارسال شده' and new_status != 'ارسال شده':
            apply_delta(+1)


class OrderCreateView(LoginRequiredMixin, RoleRequiredMixin, _ItemsSaverMixin, CreateView):
    login_url = "/users/login/"
    allowed_roles = ORDER_WRITE_ROLES
    model = Order
    form_class = OrderForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders:list')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # Populate product model choices for the checkbox filters.  Only the

        # ``product_type`` list has been removed.
        try:
            from inventory.models import ProductModel
            ctx["model_choices"] = [(m.name, m.name) for m in ProductModel.objects.all().order_by('name')]
        except Exception:
            ctx["model_choices"] = []
        ctx["is_editing"] = False

        # Generate a provisional QR code for the new order on initial GET so the
        # form can display a unique QR immediately. Persist it via a hidden
        # input; on submit we will save it as the order's qr_code.
        form = ctx.get('form')
        try:
            if form is not None and not form.is_bound:
                ctx['pre_qr_code'] = _ensure_unique_qr_code()
            elif form is not None and form.is_bound:
                ctx['pre_qr_code'] = (form.data.get('qr_code') or '').strip()
        except Exception:
            ctx['pre_qr_code'] = ''

        selected_models = []
        selected_product_ids = []
        badge_number = ''
        selected_job_ids: list[int] = []
        status_value = ''
        if form is not None:
            if form.is_bound:
                selected_models = [m.strip() for m in form.data.getlist('product_models') if m.strip()]
                selected_product_ids = _extract_product_ids(form.data.get('requested_products'))
                badge_number = (form.data.get('badge_number') or '').strip()
                selected_job_ids = []
                for val in form.data.getlist('job_numbers'):
                    try:
                        selected_job_ids.append(int(val))
                    except Exception:
                        continue
                status_value = (form.data.get('status') or '').strip()
            else:
                initial_models = form.initial.get('product_models', []) if isinstance(form.initial, dict) else []
                selected_models = [m.strip() for m in initial_models if isinstance(m, str) and m.strip()]
                initial_requested = None
                if isinstance(form.initial, dict):
                    initial_requested = form.initial.get('requested_products')
                selected_product_ids = _extract_product_ids(initial_requested)
                try:
                    badge_number = (form.initial.get('badge_number') or '').strip()
                except Exception:
                    badge_number = ''
                selected_job_ids = []
                try:
                    status_value = (form.initial.get('status') or '').strip()
                except Exception:
                    status_value = ''

        # Available production jobs for selection.  Jobs that have not yet

        # includes the primary key, job number, the related product's ID and
        # name, the Persian display of its label (tag), and a Tailwind CSS
        # class for coloring.  These details are used in the template to
        # render a checklist where users can select job numbers.
        try:

            # production_line module.  The ProductionJob model was moved
            # into ``jobs.models``; importing from there avoids relying on
            # backwards-compatibility shims.
            from jobs.models import ProductionJob
            jobs_qs = ProductionJob.objects.select_related('product', 'product__product_model')
            if badge_number:
                jobs_qs = jobs_qs.filter(models.Q(order__isnull=True) | models.Q(order__badge_number=badge_number))
            else:
                jobs_qs = jobs_qs.filter(order__isnull=True)
            if selected_models:
                if badge_number:
                    jobs_qs = jobs_qs.filter(
                        models.Q(product__product_model__name__in=selected_models) | models.Q(order__badge_number=badge_number)
                    )
                else:
                    jobs_qs = jobs_qs.filter(product__product_model__name__in=selected_models)
            if selected_product_ids:
                if badge_number:
                    jobs_qs = jobs_qs.filter(models.Q(product_id__in=selected_product_ids) | models.Q(order__badge_number=badge_number))
                else:
                    jobs_qs = jobs_qs.filter(product_id__in=selected_product_ids)
            else:
                if not badge_number:
                    jobs_qs = jobs_qs.none()
            if status_value == 'گارانتی':
                jobs_qs = jobs_qs.filter(job_label='warranty')
            job_options = []
            for job in jobs_qs:
                # Determine product id and name; if missing set None/''
                pid = getattr(job.product, 'id', None)
                pname = getattr(job.product, 'name', '') if getattr(job, 'product', None) else ''
                pmodel = ''
                try:
                    pmodel = job.product.product_model.name if job.product and job.product.product_model else ''
                except Exception:
                    pmodel = ''
                # Determine Persian label and corresponding color class
                label_display = job.get_job_label_display() if hasattr(job, 'get_job_label_display') else job.job_label
                # Map job_label to a background color class similar to reports/jobs.html
                match = {
                    'in_progress': ('bg-gray-500 text-white', 'در حال ساخت'),
                    'completed':   ('bg-green-400 text-white', 'تولید شده'),
                    'scrapped':    ('bg-red-600 text-white', 'اسقاط'),
                    'warranty':    ('bg-yellow-300 text-black', 'گارانتی'),
                    'repaired':    ('bg-blue-600 text-white', 'تعمیرات'),
                    'deposit':     ('bg-yellow-600 text-white', 'امانی'),
                }
                color_cls, persian_label = match.get(job.job_label, ('bg-gray-400 text-white', label_display))
                job_options.append({
                    'id': job.pk,
                    'job_number': job.job_number,
                    'product_id': pid,
                    'product_name': pname,
                    'product_model': pmodel,
                    'job_label': getattr(job, 'job_label', ''),
                    'label': persian_label,
                    'color_class': color_cls,
                })
            if selected_job_ids:
                already_ids = {opt['id'] for opt in job_options if 'id' in opt}
                missing_ids = [jid for jid in selected_job_ids if jid not in already_ids]
                if missing_ids:
                    try:
                        extra_jobs = ProductionJob.objects.select_related('product', 'product__product_model').filter(pk__in=missing_ids)
                        if status_value == 'گارانتی':
                            extra_jobs = extra_jobs.filter(job_label='warranty')
                        for job in extra_jobs:
                            pid = getattr(job.product, 'id', None)
                            pname = getattr(job.product, 'name', '') if getattr(job, 'product', None) else ''
                            pmodel = ''
                            try:
                                pmodel = job.product.product_model.name if job.product and job.product.product_model else ''
                            except Exception:
                                pmodel = ''
                            label_display = job.get_job_label_display() if hasattr(job, 'get_job_label_display') else job.job_label
                            match = {
                                'in_progress': ('bg-gray-500 text-white', 'در حال ساخت'),
                                'completed':   ('bg-green-400 text-white', 'تولید شده'),
                                'scrapped':    ('bg-red-600 text-white', 'اسقاط'),
                                'warranty':    ('bg-yellow-300 text-black', 'گارانتی'),
                                'repaired':    ('bg-blue-600 text-white', 'تعمیرات'),
                                'deposit':     ('bg-yellow-600 text-white', 'امانی'),
                            }
                            color_cls, persian_label = match.get(job.job_label, ('bg-gray-400 text-white', label_display))
                            job_options.append({
                                'id': job.pk,
                                'job_number': job.job_number,
                                'product_id': pid,
                                'product_name': pname,
                                'product_model': pmodel,
                                'job_label': getattr(job, 'job_label', ''),
                                'label': persian_label,
                                'color_class': color_cls,
                            })
                    except Exception:
                        pass
            ctx['available_jobs'] = job_options
        except Exception:
            ctx['available_jobs'] = []
        ctx['selected_job_ids'] = selected_job_ids if selected_job_ids else []
        return ctx

    @transaction.atomic
    def form_valid(self, form):
        # Evaluate selected jobs up front for status logic
        selected_jobs: list = []
        raw_ids = form.cleaned_data.get('job_numbers') or []
        try:
            job_ids = [int(i) for i in raw_ids]
        except Exception:
            job_ids = []
        if job_ids:
            try:
                selected_jobs = list(ProductionJob.objects.select_related('product').filter(pk__in=job_ids))
            except Exception:
                selected_jobs = []

        # Driver phone forces shipped status on save.
        driver_phone = (form.cleaned_data.get('driver_phone') or '').strip()
        requested_status = form.cleaned_data.get('status')
        force_ship = False
        if driver_phone:
            requested_status = 'ارسال شده'
            force_ship = True
        final_status, _auto_status, status_error = self._resolve_final_status(
            requested_status,
            selected_jobs,
            old_status=None,
            force_ship=force_ship,
        )
        if status_error:
            form.add_error('status', status_error)
            return self.form_invalid(form)

        if final_status == 'گارانتی':
            warranty_jobs = [job for job in selected_jobs if str(getattr(job, 'job_label', '') or '') == 'warranty']
            if selected_jobs and not warranty_jobs:
                form.add_error('job_numbers', "در وضعیت گارانتی فقط شماره کارهای با برچسب گارانتی قابل انتخاب است.")
                return self.form_invalid(form)
            selected_jobs = warranty_jobs
        if final_status == 'لغو شده':
            selected_jobs = []

        # Save with a stable QR code if provided from the form
        qr_from_form = (self.request.POST.get('qr_code') or '').strip()
        obj = form.save(commit=False)
        if not getattr(obj, 'qr_code', None) and qr_from_form:
            obj.qr_code = _ensure_unique_qr_code(qr_from_form)
        obj.status = final_status
        self.object = obj
        try:
            with transaction.atomic():
                self.object.save()
        except IntegrityError as exc:
            message = str(exc)
            if 'orders_order_qr_code_key' in message:
                # English: retry inside a nested atomic block (savepoint) so the
                # failed statement does not poison the surrounding transaction
                # (on PostgreSQL a bare retry would raise TransactionManagementError).
                with transaction.atomic():
                    self.object.qr_code = _generate_unique_qr_code()
                    self.object.save()
            elif 'badge_number' in message or 'orders_order_badge_number_key' in message:
                form.add_error('badge_number', "شماره بیجک وارد شده تکراری است. لطفاً شماره دیگری وارد کنید.")
                return self.form_invalid(form)
            else:
                raise
        # Ensure a unique QR code is assigned on creation if missing.
        try:
            if not getattr(self.object, 'qr_code', None):
                self.object.qr_code = _generate_unique_qr_code()
                self.object.save(update_fields=["qr_code"])
        except Exception:
            # If QR code assignment fails, proceed; backfill command can populate later.
            pass
        requested = form.cleaned_data.get("requested_products") or {}
        self._save_items_from_requested(self.object, requested, old_status=None)

        # Assign selected production jobs (if any) to this order.  Jobs are
        # linked both to the order and the corresponding OrderItem based on
        # the product.  Jobs selected via the form are identified by their
        # primary key.  Any job that is already assigned to another order is
        # ignored; the form validation prevents this situation from occurring.
        if selected_jobs:
            try:
                for job in selected_jobs:
                    if job.order_id == self.object.id:
                        continue
                    job.order = self.object
                    order_item = None
                    try:
                        if job.product_id:
                            order_item = self.object.items.filter(product_id=job.product_id).first()
                    except Exception:
                        order_item = None
                    job.order_item = order_item
                    job.save(update_fields=['order', 'order_item'])
            except Exception:
                pass

        # Update packaging stock on transition to/from "ارسال شده"
        self._adjust_packaging_stock_for_status(self.object, old_status=None)

        # Assign a unique job number to each created OrderItem if none exists
        # already.  Each item receives its own tracking code irrespective of
        # the external production jobs selected above.
        import uuid
        for item in self.object.items.all():
            if not getattr(item, 'job_number', None):
                item.job_number = f"JOB-{uuid.uuid4().hex[:10].upper()}"
                item.save(update_fields=["job_number"])

        messages.success(self.request, "سفارش ثبت شد.")
        return redirect(self.success_url)

class OrderUpdateView(LoginRequiredMixin, RoleRequiredMixin, _ItemsSaverMixin, UpdateView):
    login_url = "/users/login/"
    allowed_roles = ORDER_WRITE_ROLES
    model = Order
    form_class = OrderForm
    template_name = 'orders/orders_form.html'
    success_url = reverse_lazy('orders:list')

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # Provide the same model choices for edit mode.  See OrderCreateView.
        try:
            from inventory.models import ProductModel
            ctx["model_choices"] = [(m.name, m.name) for m in ProductModel.objects.all().order_by('name')]
        except Exception:
            ctx["model_choices"] = []
        ctx["is_editing"] = True
        # Provide QR code value for display on edit
        try:
            obj = getattr(self, 'object', None)
            ctx['pre_qr_code'] = getattr(obj, 'qr_code', '') if obj else ''
        except Exception:
            ctx['pre_qr_code'] = ''

        form = ctx.get('form')
        selected_models = []
        selected_product_ids = []
        status_value = ''
        if form is not None:
            if form.is_bound:
                selected_models = [m.strip() for m in form.data.getlist('product_models') if m.strip()]
                selected_product_ids = _extract_product_ids(form.data.get('requested_products'))
                status_value = (form.data.get('status') or '').strip()
            else:
                initial_models = form.initial.get('product_models', []) if isinstance(form.initial, dict) else []
                selected_models = [m.strip() for m in initial_models if isinstance(m, str) and m.strip()]
                initial_requested = None
                if isinstance(form.initial, dict):
                    initial_requested = form.initial.get('requested_products')
                elif self.object:
                    try:
                        items_mapping = {it.product_id: int(it.quantity or 1) for it in self.object.items.all()}
                        initial_requested = items_mapping
                    except Exception:
                        initial_requested = None
                selected_product_ids = _extract_product_ids(initial_requested)
                try:
                    status_value = (form.initial.get('status') or '').strip()
                except Exception:
                    status_value = ''
        if not status_value and self.object:
            try:
                status_value = (self.object.status or '').strip()
            except Exception:
                status_value = ''

        # Provide available jobs and preselected jobs.  On edit, include
        # unassigned jobs plus jobs already linked to this order.
        try:
            from jobs.models import ProductionJob
            obj = self.object
            jobs_qs = ProductionJob.objects.select_related('product', 'product__product_model').filter(
                models.Q(order__isnull=True) | models.Q(order=obj)
            )
            if selected_models:
                jobs_qs = jobs_qs.filter(
                    models.Q(product__product_model__name__in=selected_models) | models.Q(order=obj)
                )
            else:
                jobs_qs = jobs_qs.filter(order=obj)
            if selected_product_ids:
                jobs_qs = jobs_qs.filter(
                    models.Q(product_id__in=selected_product_ids) | models.Q(order=obj)
                )
            else:
                jobs_qs = jobs_qs.filter(order=obj)
            if status_value == 'گارانتی':
                jobs_qs = jobs_qs.filter(job_label='warranty')
            job_options = []
            for job in jobs_qs:
                pid = getattr(job.product, 'id', None)
                pname = getattr(job.product, 'name', '') if getattr(job, 'product', None) else ''
                pmodel = ''
                try:
                    pmodel = job.product.product_model.name if job.product and job.product.product_model else ''
                except Exception:
                    pmodel = ''
                label_display = job.get_job_label_display() if hasattr(job, 'get_job_label_display') else job.job_label
                match = {
                    'in_progress': ('bg-gray-500 text-white', 'در حال ساخت'),
                    'completed':   ('bg-green-400 text-white', 'تولید شده'),
                    'scrapped':    ('bg-red-600 text-white', 'اسقاط'),
                    'warranty':    ('bg-yellow-300 text-black', 'گارانتی'),
                    'repaired':    ('bg-blue-600 text-white', 'تعمیرات'),
                    'deposit':     ('bg-yellow-600 text-white', 'امانی'),
                }
                color_cls, persian_label = match.get(job.job_label, ('bg-gray-400 text-white', label_display))
                job_options.append({
                    'id': job.pk,
                    'job_number': job.job_number,
                    'product_id': pid,
                    'product_name': pname,
                    'product_model': pmodel,
                    'job_label': getattr(job, 'job_label', ''),
                    'label': persian_label,
                    'color_class': color_cls,
                })
            ctx['available_jobs'] = job_options
            # Preselect jobs already associated with this order
            if status_value == 'گارانتی':
                selected = ProductionJob.objects.filter(order=obj, job_label='warranty').values_list('id', flat=True)
            else:
                selected = ProductionJob.objects.filter(order=obj).values_list('id', flat=True)
            preselected = [int(val) for val in selected]
            if form is not None and form.is_bound:
                try:
                    preselected = [int(val) for val in form.data.getlist('job_numbers')]
                except Exception:
                    preselected = []
                    for val in form.data.getlist('job_numbers'):
                        try:
                            preselected.append(int(val))
                        except Exception:
                            continue
            if status_value == 'گارانتی' and preselected:
                try:
                    preselected = list(ProductionJob.objects.filter(pk__in=preselected, job_label='warranty').values_list('id', flat=True))
                except Exception:
                    preselected = [pid for pid in preselected if pid in {opt.get('id') for opt in job_options}]
            if status_value == 'لغو شده':
                preselected = []
            if preselected:
                already_ids = {opt['id'] for opt in job_options if 'id' in opt}
                missing_ids = [jid for jid in preselected if jid not in already_ids]
                if missing_ids:
                    try:
                        extra_jobs = ProductionJob.objects.select_related('product', 'product__product_model').filter(pk__in=missing_ids)
                        for job in extra_jobs:
                            pid = getattr(job.product, 'id', None)
                            pname = getattr(job.product, 'name', '') if getattr(job, 'product', None) else ''
                            pmodel = ''
                            try:
                                pmodel = job.product.product_model.name if job.product and job.product.product_model else ''
                            except Exception:
                                pmodel = ''
                            label_display = job.get_job_label_display() if hasattr(job, 'get_job_label_display') else job.job_label
                            match = {
                                'in_progress': ('bg-gray-500 text-white', 'در حال ساخت'),
                                'completed':   ('bg-green-400 text-white', 'تولید شده'),
                                'scrapped':    ('bg-red-600 text-white', 'اسقاط'),
                                'warranty':    ('bg-yellow-300 text-black', 'گارانتی'),
                                'repaired':    ('bg-blue-600 text-white', 'تعمیرات'),
                                'deposit':     ('bg-yellow-600 text-white', 'امانی'),
                            }
                            color_cls, persian_label = match.get(job.job_label, ('bg-gray-400 text-white', label_display))
                            job_options.append({
                                'id': job.pk,
                                'job_number': job.job_number,
                                'product_id': pid,
                                'product_name': pname,
                                'product_model': pmodel,
                                'job_label': getattr(job, 'job_label', ''),
                                'label': persian_label,
                                'color_class': color_cls,
                            })
                    except Exception:
                        pass
            ctx['selected_job_ids'] = preselected
        except Exception:
            ctx['available_jobs'] = []
            ctx['selected_job_ids'] = []
        return ctx

    @transaction.atomic
    def form_valid(self, form):

        try:
            prev_order = self.get_object()
            old_status = getattr(prev_order, "status", None)
            old_driver_phone = (getattr(prev_order, "driver_phone", "") or "").strip()
        except Exception:
            old_status = None
            old_driver_phone = ''
        selected_jobs: list = []
        raw_ids = form.cleaned_data.get('job_numbers') or []
        try:
            job_ids = [int(i) for i in raw_ids]
        except Exception:
            job_ids = []
        if job_ids:
            try:
                selected_jobs = list(ProductionJob.objects.select_related('product').filter(pk__in=job_ids))
            except Exception:
                selected_jobs = []

        # Driver phone forces shipped status; when removed, prefer the stored previous status.
        driver_phone = (form.cleaned_data.get('driver_phone') or '').strip()
        status_before_driver = (self.request.POST.get('status_before_driver_phone') or '').strip()
        requested_status = form.cleaned_data.get('status')
        requested_status_value = (requested_status or '').strip()
        force_ship = False
        if driver_phone:
            requested_status = 'ارسال شده'
            force_ship = True
        elif old_driver_phone and not driver_phone:
            if status_before_driver and (not requested_status_value or requested_status_value == 'ارسال شده'):
                requested_status = status_before_driver
            elif requested_status_value == 'ارسال شده':
                requested_status = ''
        final_status, _auto_status, status_error = self._resolve_final_status(
            requested_status,
            selected_jobs,
            old_status=old_status,
            force_ship=force_ship,
        )
        if status_error:
            form.add_error('status', status_error)
            return self.form_invalid(form)

        if final_status == 'گارانتی':
            warranty_jobs = [job for job in selected_jobs if str(getattr(job, 'job_label', '') or '') == 'warranty']
            if selected_jobs and not warranty_jobs:
                form.add_error('job_numbers', "در وضعیت گارانتی فقط شماره کارهای با برچسب گارانتی قابل انتخاب است.")
                return self.form_invalid(form)
            selected_jobs = warranty_jobs
        if final_status == 'لغو شده':
            selected_jobs = []
        # Respect QR code provided by the form if still missing
        qr_from_form = (self.request.POST.get('qr_code') or '').strip()
        obj = form.save(commit=False)
        if not getattr(obj, 'qr_code', None) and qr_from_form:
            # English: unlike the create view, guard the posted QR against
            # collisions so a duplicate cannot reach the database unchecked.
            obj.qr_code = _ensure_unique_qr_code(qr_from_form, exclude_pk=obj.pk)
        obj.status = final_status
        self.object = obj
        try:
            with transaction.atomic():
                self.object.save()
        except IntegrityError as exc:
            message = str(exc)
            if 'badge_number' in message or 'orders_order_badge_number_key' in message:
                form.add_error('badge_number', "شماره بیجک وارد شده تکراری است. لطفاً شماره دیگری وارد کنید.")
                return self.form_invalid(form)
            if 'qr_code' in message:
                # English: regenerate a unique QR inside a nested atomic block
                # (savepoint) so the failed statement does not poison the
                # surrounding transaction.
                with transaction.atomic():
                    self.object.qr_code = _generate_unique_qr_code(exclude_pk=self.object.pk)
                    self.object.save()
            else:
                raise

        try:
            if not getattr(self.object, 'qr_code', None):
                self.object.qr_code = _generate_unique_qr_code(exclude_pk=self.object.pk)
                self.object.save(update_fields=["qr_code"])
        except Exception:
            # English: proceed without a QR; the backfill command can populate it later.
            pass
        requested = form.cleaned_data.get("requested_products") or {}
        self._save_items_from_requested(self.object, requested, old_status=old_status)


        # associated with this order that are no longer selected.  Then
        # assign any newly selected jobs.  Jobs selected via the form are
        # identified by their primary keys.  Validation on the form ensures
        # jobs are not concurrently assigned to another order.
        try:
            current_jobs_qs = ProductionJob.objects.filter(order=self.object)
            selected_set = {job.pk for job in selected_jobs}
            # Detach jobs not in the selected set
            for job in current_jobs_qs:
                if job.pk not in selected_set:
                    job.order = None
                    job.order_item = None
                    job.save(update_fields=['order', 'order_item'])
            # Assign newly selected jobs
            to_assign_ids = selected_set - set(current_jobs_qs.values_list('id', flat=True))
            if to_assign_ids:
                jobs_to_assign = [job for job in selected_jobs if job.pk in to_assign_ids]
                for job in jobs_to_assign:
                    job.order = self.object
                    # Associate with matching OrderItem by product
                    order_item = None
                    try:
                        if job.product_id:
                            order_item = self.object.items.filter(product_id=job.product_id).first()
                    except Exception:
                        order_item = None
                    job.order_item = order_item
                    job.save(update_fields=['order', 'order_item'])
        except Exception:
            pass

        # Update packaging stock on transition to/from "ارسال شده"
        self._adjust_packaging_stock_for_status(self.object, old_status=old_status)

        # Ensure all items have a job number assigned as a fallback.  This
        # covers cases where no external jobs were selected for a product.
        import uuid
        for item in self.object.items.all():
            if not getattr(item, 'job_number', None):
                item.job_number = f"JOB-{uuid.uuid4().hex[:10].upper()}"
                item.save(update_fields=["job_number"])

        messages.success(self.request, "سفارش به‌روزرسانی شد.")
        return redirect(self.success_url)

class OrderBulkDeleteView(LoginRequiredMixin, RoleRequiredMixin, View):
    login_url = "/users/login/"
    allowed_roles = ORDER_ADMIN_ROLES
    def post(self, request, *args, **kwargs):
        ids = request.POST.getlist('selected_orders')
        if ids:
            # English: inventory deltas were previously computed here but never
            # applied (dead code); deleting an order makes no stock adjustments.
            orders_to_delete = Order.objects.filter(id__in=ids)
            deleted_count = 0
            for order in orders_to_delete:
                order.delete()
                deleted_count += 1
            messages.success(request, f"{deleted_count} سفارش حذف شد.")
        else:
            messages.warning(request, "هیچ سفارشی انتخاب نشده است.")
        return redirect('orders:list')

class ProductsByModelsView(LoginRequiredMixin, RoleRequiredMixin, View):
    login_url = "/users/login/"
    allowed_roles = ORDER_READ_ROLES
    """
    Return products filtered by one or more product model names.

    Clients should supply the list of desired model names via the
    ``models`` or ``models[]`` query parameters.  The response
    contains a list of products, each with its primary key (``id``),
    its name, and its associated model name under the ``model`` key.
    """

    def get(self, request, *args, **kwargs):
        models_sel = request.GET.getlist('models[]') or request.GET.getlist('models')
        if not models_sel:
            return JsonResponse({'products': []})
        # Filter products by the names of their related product models and
        # order by model then product name.
        qs = Product.objects.filter(product_model__name__in=models_sel).select_related('product_model').order_by('product_model__name', 'name')
        data = [
            {
                'id': p.id,
                'name': p.name,
                'model': p.product_model.name if p.product_model else ''
            }
            for p in qs
        ]
        return JsonResponse({'products': data})


class JobsBySelectionView(LoginRequiredMixin, RoleRequiredMixin, View):
    login_url = "/users/login/"
    allowed_roles = ORDER_READ_ROLES
    """
    Return available production jobs filtered by selected models and products.

    Query params:
    - models[]: list of product model names (optional)
    - product_ids[]: list of product IDs (required to show jobs on create)
    - order_id: optional current order id (to include jobs already linked on edit)
    - status: optional order status to enable warranty-only filtering

    Response JSON:
    { "jobs": [ { id, job_number, product_id, product_name, product_model, label, color_class } ] }
    """

    def get(self, request, *args, **kwargs):
        models_sel = request.GET.getlist('models[]') or request.GET.getlist('models')
        product_ids_raw = request.GET.getlist('product_ids[]') or request.GET.getlist('product_ids')
        try:
            order_id = int(request.GET.get('order_id')) if request.GET.get('order_id') else None
        except Exception:
            order_id = None
        badge_number = (request.GET.get('badge_number') or '').strip()
        status_value = (request.GET.get('status') or '').strip()

        # Normalize IDs list
        product_ids: list[int] = []
        for v in product_ids_raw:
            try:
                product_ids.append(int(v))
            except Exception:
                continue

        # Import the ProductionJob model from jobs app
        try:
            from jobs.models import ProductionJob  # type: ignore
        except Exception:
            return JsonResponse({"jobs": []})

        # Base queryset: unassigned jobs. On edit, include jobs linked to this order as well.
        base_qs = ProductionJob.objects.select_related('product', 'product__product_model')
        if order_id:
            base_qs = base_qs.filter(models.Q(order__isnull=True) | models.Q(order_id=order_id))
        elif badge_number:
            # Allow jobs already tied to this badge number (if any) to stay visible, otherwise only unassigned jobs.
            base_qs = base_qs.filter(models.Q(order__isnull=True) | models.Q(order__badge_number=badge_number))
        else:
            base_qs = base_qs.filter(order__isnull=True)

        if status_value == 'گارانتی':
            base_qs = base_qs.filter(job_label='warranty')

        # Apply model filter if provided
        if models_sel:
            if order_id:
                base_qs = base_qs.filter(
                    models.Q(product__product_model__name__in=models_sel) | models.Q(order_id=order_id)
                )
            elif badge_number:
                base_qs = base_qs.filter(
                    models.Q(product__product_model__name__in=models_sel) | models.Q(order__badge_number=badge_number)
                )
            else:
                base_qs = base_qs.filter(product__product_model__name__in=models_sel)

        # Apply product filter; if not provided, on create we return empty to avoid noise
        if product_ids:
            if order_id:
                qs = base_qs.filter(models.Q(product_id__in=product_ids) | models.Q(order_id=order_id))
            elif badge_number:
                qs = base_qs.filter(models.Q(product_id__in=product_ids) | models.Q(order__badge_number=badge_number))
            else:
                qs = base_qs.filter(product_id__in=product_ids)
        else:
            # If editing an order, we still may want to include its already-linked jobs
            if order_id:
                qs = base_qs.filter(order_id=order_id)
            elif badge_number:
                qs = base_qs.filter(order__badge_number=badge_number)
            else:
                qs = base_qs.none()
        if status_value == 'گارانتی':
            qs = qs.filter(job_label='warranty')

        # Prepare response payload
        jobs_data = []
        # Mapping of job_label to color classes and Persian label used elsewhere in the app
        label_map = {
            'in_progress': ('bg-gray-500 text-white', 'در حال ساخت'),
            'completed':   ('bg-green-400 text-white', 'تولید شده'),
            'scrapped':    ('bg-red-600 text-white', 'اسقاط'),
            'warranty':    ('bg-yellow-300 text-black', 'گارانتی'),
            'repaired':    ('bg-blue-600 text-white', 'تعمیرات'),
            'deposit':     ('bg-yellow-600 text-white', 'امانی'),
        }
        for job in qs:
            try:
                pid = getattr(job, 'product_id', None)
                pname = getattr(job.product, 'name', '') if getattr(job, 'product', None) else ''
                try:
                    pmodel = job.product.product_model.name if job.product and job.product.product_model else ''
                except Exception:
                    pmodel = ''
                label_display = job.get_job_label_display() if hasattr(job, 'get_job_label_display') else getattr(job, 'job_label', '')
                color_cls, fa_label = label_map.get(getattr(job, 'job_label', ''), ('bg-gray-400 text-white', label_display))
                jobs_data.append({
                    'id': job.pk,
                    'job_number': job.job_number,
                    'product_id': pid,
                    'product_name': pname,
                    'product_model': pmodel,
                    'job_label': getattr(job, 'job_label', ''),
                    'label': fa_label,
                    'color_class': color_cls,
                })
            except Exception:
                # Skip malformed jobs safely
                continue

        return JsonResponse({"jobs": jobs_data})


class OrderStageUpdateView(LoginRequiredMixin, RoleRequiredMixin, View):
    login_url = "/users/login/"
    allowed_roles = ORDER_ADMIN_ROLES
    """Allow inline toggling of the production stage from the list view."""

    def post(self, request, pk, *args, **kwargs):
        order = get_object_or_404(Order, pk=pk)
        data = {}
        if request.body:
            try:
                data = json.loads(request.body.decode('utf-8'))
            except (ValueError, TypeError, AttributeError):
                data = {}
        stage_value = (data.get('stage') or request.POST.get('stage') or '').strip()
        valid_stages = [choice[0] for choice in Order.STAGE_CHOICES]
        if stage_value not in valid_stages:
            return JsonResponse({'success': False, 'error': 'invalid_stage'}, status=400)
        order.current_stage = stage_value
        order.save(update_fields=['current_stage'])
        return JsonResponse({'success': True, 'stage': stage_value})


class LiveOrdersFeedView(LoginRequiredMixin, RoleRequiredMixin, View):
    login_url = "/users/login/"
    allowed_roles = ORDER_READ_ROLES
    """Return a lightweight JSON feed of the latest orders for dashboard sync."""

    def get(self, request, *args, **kwargs):
        def _normalize_digits(value: str | None) -> str:
            """Convert Persian/Arabic-Indic digits to ASCII for consistent lookups."""
            mapping = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
            return (value or '').translate(mapping).strip()

        limit_param_supplied = 'limit' in request.GET
        raw_limit = (request.GET.get('limit') or '200').strip().lower()
        limit: int | None
        if raw_limit == 'all':
            # English: allow dashboard to request the full list explicitly.
            limit = None
        else:
            try:
                limit = int(raw_limit)
            except (TypeError, ValueError):
                limit = 200
            limit = max(1, min(limit, 500))

        badge = _normalize_digits(request.GET.get('badge'))
        search = _normalize_digits(request.GET.get('q'))
        # English: no status sync here. This endpoint runs on every dashboard
        # poll and must stay read-only; the effective status is computed per
        # row below via effective_status() (display only).
        qs = Order.objects.order_by('-id').prefetch_related('jobs')
        if badge:
            qs = qs.filter(
                models.Q(badge_number__iexact=badge) |
                models.Q(subscription_code__iexact=badge)
            )
            # Always hit the main table for badge lookups; do not apply the 200-row cap.
            limit = None
        elif search:
            qs = qs.filter(
                models.Q(badge_number__icontains=search) |
                models.Q(subscription_code__icontains=search) |
                models.Q(customer_name__icontains=search) |
                models.Q(exhibition_name__icontains=search)
            )
            # When searching, avoid restricting results to the initial 200-row feed
            # unless the caller explicitly requested a limit.
            if not limit_param_supplied:
                limit = None

        data = []
        slice_qs = qs if limit is None else qs[:limit]
        for order in slice_qs:
            status_val = effective_status(order)
            data.append({
                'id': order.id,
                'badge_number': order.badge_number or '',
                'subscription_code': order.subscription_code or '',
                'customer_name': order.customer_name or '',
                'model': order.model or '',
                'status': status_val,
                'status_display': status_val,
            })

        return JsonResponse({'orders': data})

