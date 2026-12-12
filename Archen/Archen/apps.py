from django.apps import AppConfig


class ProjectConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'Archen'

    def ready(self) -> None:
        # Apply project-wide validation translations after Django settings load.
        from Archen import _localise_core_validators, _localise_default_error_messages

        _localise_default_error_messages()
        _localise_core_validators()
