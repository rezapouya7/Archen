"""
Shared helpers to keep order status in sync with production jobs.

Rules:
- If status is one of the manual states (ارسال شده/لغو شده/گارانتی) keep it.
- Otherwise, derive automatically:
    • no jobs → در انتظار
    • all jobs completed → در انبار
    • otherwise → در حال ساخت
- When status is لغو شده, detach all jobs from the order.
- When status is گارانتی, detach any non-warranty jobs so only warranty-tagged jobs remain.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.db import transaction

from jobs.models import ProductionJob

from .models import Order

MANUAL_STATUSES = ('ارسال شده', 'لغو شده', 'گارانتی')


def _normalize_status(value: str | None) -> str:
    return (value or '').strip()


def compute_auto_status_from_jobs(jobs: Iterable[ProductionJob]) -> str:
    jobs_list = list(jobs or [])
    if not jobs_list:
        return 'در انتظار'
    labels = [_normalize_status(getattr(job, 'job_label', '')) for job in jobs_list]
    if labels and all(lbl == 'completed' for lbl in labels):
        return 'در انبار'
    return 'در حال ساخت'


def effective_status(order: Order, jobs: Iterable[ProductionJob] | None = None, persist: bool = False) -> str:
    """
    Return the status that should apply based on the current jobs and rules.
    Optionally persist the change and enforce job detachment for cancel/warranty.
    """
    current = _normalize_status(getattr(order, 'status', ''))
    if jobs is not None:
        jobs_list = list(jobs)
    else:
        jobs_rel = getattr(order, 'jobs', None)
        jobs_list = list(jobs_rel.all()) if hasattr(jobs_rel, 'all') else list(jobs_rel or [])

    if current in MANUAL_STATUSES:
        new_status = current
    else:
        new_status = compute_auto_status_from_jobs(jobs_list)

    if persist and new_status != current:
        order.status = new_status
        order.save(update_fields=['status'])

    if persist and jobs_list:
        if new_status == 'لغو شده':
            _detach_jobs(jobs_list)
        elif new_status == 'گارانتی':
            _detach_jobs([job for job in jobs_list if _normalize_status(getattr(job, 'job_label', '')) != 'warranty'])

    return new_status


def _detach_jobs(jobs: Iterable[ProductionJob]) -> None:
    for job in jobs:
        dirty = False
        if getattr(job, 'order_id', None) is not None:
            job.order = None
            dirty = True
        if getattr(job, 'order_item_id', None) is not None:
            job.order_item = None
            dirty = True
        if dirty:
            job.save(update_fields=['order', 'order_item'])


@transaction.atomic
def sync_orders_status(order_qs=None, *, batch_size: int = 500) -> int:
    """
    Persist the auto-status rules for every order in ``order_qs``.

    Returns the number of orders whose status changed.

    NOTE: this function writes to the database. It must only be called from a
    write path (a management command, or a POST that changes jobs). It used to
    be called from ``OrderListView.get_queryset`` and from the XLSX export, which
    meant a plain GET executed one UPDATE per order — see the regression test
    ``test_orders_list_get_is_read_only``.

    Changes are collected with ``bulk_update`` so the whole batch is one
    statement instead of one statement per order.
    """
    if order_qs is None:
        order_qs = Order.objects.all()
    # Prefetch jobs to avoid N+1 queries
    order_qs = order_qs.prefetch_related('jobs')

    changed = 0
    pending: list[Order] = []

    def _flush() -> None:
        if pending:
            Order.objects.bulk_update(pending, ['status'], batch_size=batch_size)

    for order in order_qs.iterator(chunk_size=batch_size):
        jobs_rel = getattr(order, 'jobs', None)
        jobs_list = list(jobs_rel.all()) if hasattr(jobs_rel, 'all') else list(jobs_rel or [])
        before = _normalize_status(getattr(order, 'status', ''))
        after = effective_status(order, jobs=jobs_list, persist=False)
        if after != before:
            order.status = after
            pending.append(order)
            changed += 1
            if len(pending) >= batch_size:
                _flush()
                pending.clear()
    _flush()
    return changed
