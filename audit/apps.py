from django.apps import AppConfig


class AuditConfig(AppConfig):
    name = "audit"
    verbose_name = "İşlem Kayıtları (Denetim)"

    def ready(self):
        from . import signals  # noqa: F401  (sinyal alıcılarını kaydeder)
