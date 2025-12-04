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

from typing import Iterable, Optional

from django.db import transaction

from .models import Order
from jobs.models import ProductionJob

MANUAL_STATUSES = ('ارسال شده', 'لغو شده', 'گارانتی')


def _normalize_status(value: Optional[str]) -> str:
    return (value or '').strip()


def compute_auto_status_from_jobs(jobs: Iterable[ProductionJob]) -> str:
    jobs_list = list(jobs or [])
    if not jobs_list:
        return 'در انتظار'
    labels = [_normalize_status(getattr(job, 'job_label', '')) for job in jobs_list]
    if labels and all(lbl == 'completed' for lbl in labels):
        return 'در انبار'
    return 'در حال ساخت'


def effective_status(order: Order, jobs: Optional[Iterable[ProductionJob]] = None, persist: bool = False) -> str:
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
def sync_orders_status(order_qs=None) -> int:
    """
    Ensure all orders (or the provided queryset) follow the auto-status rules.
    Returns the number of orders whose status changed.
    """
    if order_qs is None:
        order_qs = Order.objects.all()
    # Prefetch jobs to avoid N+1 queries
    order_qs = order_qs.prefetch_related('jobs')
    changed = 0
    for order in order_qs:
        jobs_rel = getattr(order, 'jobs', None)
        jobs_list = list(jobs_rel.all()) if hasattr(jobs_rel, 'all') else list(jobs_rel or [])
        before = _normalize_status(getattr(order, 'status', ''))
        after = effective_status(order, jobs=jobs_list, persist=True)
        if after != before:
            changed += 1
    return changed
