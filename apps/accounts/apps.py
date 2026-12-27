from django.apps import AppConfig
from django.utils.module_loading import import_string


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    verbose_name = "حساب‌ها"

    def ready(self):
        import_string("apps.accounts.schema.AccountJWTScheme")
