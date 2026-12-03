from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    # Imported for its receiver, which logs a lockout to the account's History.
    def ready(self):
        from . import lockout  # noqa: F401
