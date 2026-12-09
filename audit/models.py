from django.conf import settings
from django.db import models
from django.utils import timezone


class AuditLog(models.Model):
    """Sistemdeki her önemli işlemin değiştirilemez kaydı (iz kaydı / audit trail)."""

    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Giriş"
        LOGOUT = "LOGOUT", "Çıkış"
        LOGIN_FAILED = "LOGIN_FAILED", "Başarısız giriş"
        PASSWORD_CHANGE = "PASSWORD_CHANGE", "Şifre değiştirme"
        ACCESS_DENIED = "ACCESS_DENIED", "Yetkisiz erişim denemesi"
        DOC_CREATE = "DOC_CREATE", "Belge oluşturma"
        DOC_UPDATE = "DOC_UPDATE", "Belge güncelleme"
        DOC_VIEW = "DOC_VIEW", "Belge görüntüleme"
        DOC_PREVIEW = "DOC_PREVIEW", "Belge önizleme"
        DOC_DOWNLOAD = "DOC_DOWNLOAD", "Belge indirme"
        VERSION_UPLOAD = "VERSION_UPLOAD", "Yeni sürüm yükleme"
        DOC_ARCHIVE = "DOC_ARCHIVE", "Arşivleme"
        DOC_UNARCHIVE = "DOC_UNARCHIVE", "Arşivden çıkarma"
        DOC_TRASH = "DOC_TRASH", "Çöp kutusuna taşıma"
        DOC_RESTORE = "DOC_RESTORE", "Geri yükleme"
        DOC_PURGE = "DOC_PURGE", "Kalıcı silme"
        CATEGORY_CREATE = "CATEGORY_CREATE", "Kategori oluşturma"
        CATEGORY_UPDATE = "CATEGORY_UPDATE", "Kategori güncelleme"
        CATEGORY_DELETE = "CATEGORY_DELETE", "Kategori silme"
        USER_CREATE = "USER_CREATE", "Kullanıcı oluşturma"
        USER_UPDATE = "USER_UPDATE", "Kullanıcı güncelleme"
        USER_PASSWORD_SET = "USER_PASSWORD_SET", "Kullanıcı şifresi atama"
        DEPARTMENT_CREATE = "DEPARTMENT_CREATE", "Birim oluşturma"
        DEPARTMENT_UPDATE = "DEPARTMENT_UPDATE", "Birim güncelleme"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="Kullanıcı",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    # Kullanıcı silinse bile kaydın kime ait olduğu korunur.
    username = models.CharField("Kullanıcı adı", max_length=150, blank=True)
    action = models.CharField("İşlem", max_length=30, choices=Action.choices)
    object_type = models.CharField("Nesne türü", max_length=50, blank=True)
    object_id = models.CharField("Nesne no", max_length=50, blank=True)
    object_repr = models.CharField("Nesne", max_length=255, blank=True)
    details = models.JSONField("Ayrıntılar", default=dict, blank=True)
    ip_address = models.GenericIPAddressField("IP adresi", null=True, blank=True)
    user_agent = models.CharField("Tarayıcı", max_length=255, blank=True)
    created_at = models.DateTimeField("Zaman", default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "İşlem kaydı"
        verbose_name_plural = "İşlem kayıtları"
        indexes = [
            models.Index(fields=["action", "created_at"], name="audit_action_idx"),
            models.Index(fields=["object_type", "object_id"], name="audit_object_idx"),
            models.Index(fields=["username", "created_at"], name="audit_username_idx"),
        ]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} {self.username} {self.get_action_display()}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("İşlem kayıtları değiştirilemez.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("İşlem kayıtları silinemez.")
