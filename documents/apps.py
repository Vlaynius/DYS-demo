from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "documents"
    verbose_name = "Doküman Yönetimi"

    def ready(self):
        from . import signals  # noqa: F401  (arama metni sinyallerini kaydeder)
