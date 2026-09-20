# PATH: /Archen/orders/management/commands/sync_order_status.py
"""Recompute and persist order statuses from their production jobs.

English:
Order statuses are derived from the labels of the linked production jobs
(see ``orders.status_utils``).  Running this command applies those rules to
every order (or a filtered subset) and persists the changes.  Intended for
on-demand or scheduled (cron) execution so that read paths (list pages,
dashboards, exports) do not have to write to the database on GET requests.
"""
from django.core.management.base import BaseCommand

from orders.models import Order
from orders.status_utils import sync_orders_status


class Command(BaseCommand):
    help = "Recompute order statuses from production jobs and persist them."

    def add_arguments(self, parser):
        parser.add_argument(
            '--min-id',
            type=int,
            default=None,
            help='Only process orders with primary key >= MIN_ID.',
        )
        parser.add_argument(
            '--max-id',
            type=int,
            default=None,
            help='Only process orders with primary key <= MAX_ID.',
        )

    def handle(self, *args, **options):
        qs = Order.objects.all().order_by('id')
        min_id = options.get('min_id')
        max_id = options.get('max_id')
        if min_id is not None:
            qs = qs.filter(id__gte=min_id)
        if max_id is not None:
            qs = qs.filter(id__lte=max_id)
        changed = sync_orders_status(qs)
        self.stdout.write(self.style.SUCCESS(f"{changed} order(s) updated."))
