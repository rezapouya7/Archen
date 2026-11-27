# PATH: /Archen/production_line/apps.py
from django.apps import AppConfig


class ProductionConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'production_line'

    def ready(self):
        """Import signal handlers when app is ready."""
        import production_line.signals  # noqa
