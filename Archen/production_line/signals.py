# PATH: /Archen/production_line/signals.py
# Archen/Archen/production_line/signals.py
"""
Signal handlers for the production_line app.

This module contains signal handlers that maintain consistency between
related models, such as automatically creating ProductStock records
when a new Product is created.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.apps import apps


@receiver(post_save, sender='inventory.Product')
def create_product_stock(sender, instance, created, **kwargs):
    """
    Automatically create a ProductStock record when a new Product is created.
    
    This ensures that all products always have a corresponding ProductStock
    record for storing per-section inventory counts (assembly, paneling, etc).
    """
    if created:
        ProductStock = apps.get_model('production_line', 'ProductStock')
        ProductStock.objects.get_or_create(product=instance)


# Register signal on app ready
def ready():
    """Called when the app is ready."""
    pass
