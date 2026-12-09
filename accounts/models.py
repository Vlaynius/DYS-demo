from django.contrib.auth.models import AbstractUser
from django.db import models


class Department(models.Model):
    """Kurum içindeki birim (ör. İnsan Kaynakları). Belge erişimi birime göre kısıtlanır."""

    name = models.CharField("Birim adı", max_length=150, unique=True)
    code = models.CharField("Birim kodu", max_length=20, unique=True)
    is_active = models.BooleanField("Aktif", default=True)
    created_at = models.DateTimeField("Oluşturulma", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Birim"
        verbose_name_plural = "Birimler"

    def __str__(self):
        return self.name


class User(AbstractUser):
    """Sistem kullanıcısı. Yetkilendirme rol + birim bilgisine göre yapılır (RBAC)."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Sistem Yöneticisi"
        MANAGER = "MANAGER", "Birim Yöneticisi"
        STAFF = "STAFF", "Personel"
        VIEWER = "VIEWER", "Okuyucu"

    role = models.CharField("Rol", max_length=10, choices=Role.choices, default=Role.STAFF)
    department = models.ForeignKey(
        Department,
        verbose_name="Birim",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
    )
    title = models.CharField("Unvan", max_length=100, blank=True)

    class Meta(AbstractUser.Meta):
        verbose_name = "Kullanıcı"
        verbose_name_plural = "Kullanıcılar"

    def save(self, *args, **kwargs):
        # Django süper kullanıcısı her zaman sistem yöneticisi rolündedir.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    def __str__(self):
        full_name = self.get_full_name()
        return full_name or self.username

    # --- Rol tabanlı yetki yardımcıları -------------------------------------
    @property
    def is_system_admin(self):
        return self.is_active and (self.is_superuser or self.role == self.Role.ADMIN)

    @property
    def is_manager(self):
        return self.is_active and self.role == self.Role.MANAGER

    @property
    def can_upload(self):
        return self.is_active and (self.is_system_admin or self.role in (self.Role.MANAGER, self.Role.STAFF))

    @property
    def can_manage_categories(self):
        return self.is_system_admin or self.is_manager

    @property
    def can_manage_users(self):
        return self.is_system_admin

    @property
    def can_view_audit(self):
        """Kurumun tüm işlem kayıtları."""
        return self.is_system_admin

    @property
    def can_view_department_audit(self):
        """Kendi biriminin işlem kayıtları ve raporları (birim yöneticisi)."""
        return self.is_system_admin or (self.is_manager and self.department_id is not None)
