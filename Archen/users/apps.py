# PATH: /Archen/users/apps.py
from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'users'

    def ready(self):
        # Register login/logout signal handlers
        try:
            import users.signals  # noqa: F401
        except Exception:
            # Avoid startup failure if signals have import issues
            pass
