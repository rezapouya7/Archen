# PATH: /Archen/accounting/apps.py
from django.apps import AppConfig
from importlib import import_module


class AccountingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounting'

    def import_models(self):
        """
        Import models from the accounting views module.

        Comments: We keep FinanceRecord defined in ``accounting.views`` so
        that we do not need a separate models.py file in this environment.
        Overriding ``import_models`` ensures Django discovers the model
        under the ``accounting`` app label and generated migrations attach
        to the correct application.
        """
        # Mirror the base AppConfig.import_models behaviour for the models dict.
        self.models = self.apps.all_models[self.label]
        try:
            self.models_module = import_module(f"{self.name}.views")
        except Exception:
            self.models_module = None
