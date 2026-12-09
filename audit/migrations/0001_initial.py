import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("username", models.CharField(blank=True, max_length=150, verbose_name="Kullanıcı adı")),
                (
                    "action",
                    models.CharField(
                        choices=[
                            ("LOGIN", "Giriş"),
                            ("LOGOUT", "Çıkış"),
                            ("LOGIN_FAILED", "Başarısız giriş"),
                            ("PASSWORD_CHANGE", "Şifre değiştirme"),
                            ("ACCESS_DENIED", "Yetkisiz erişim denemesi"),
                            ("DOC_CREATE", "Belge oluşturma"),
                            ("DOC_UPDATE", "Belge güncelleme"),
                            ("DOC_VIEW", "Belge görüntüleme"),
                            ("DOC_PREVIEW", "Belge önizleme"),
                            ("DOC_DOWNLOAD", "Belge indirme"),
                            ("VERSION_UPLOAD", "Yeni sürüm yükleme"),
                            ("DOC_ARCHIVE", "Arşivleme"),
                            ("DOC_UNARCHIVE", "Arşivden çıkarma"),
                            ("DOC_TRASH", "Çöp kutusuna taşıma"),
                            ("DOC_RESTORE", "Geri yükleme"),
                            ("DOC_PURGE", "Kalıcı silme"),
                            ("CATEGORY_CREATE", "Kategori oluşturma"),
                            ("CATEGORY_UPDATE", "Kategori güncelleme"),
                            ("CATEGORY_DELETE", "Kategori silme"),
                            ("USER_CREATE", "Kullanıcı oluşturma"),
                            ("USER_UPDATE", "Kullanıcı güncelleme"),
                            ("USER_PASSWORD_SET", "Kullanıcı şifresi atama"),
                            ("DEPARTMENT_CREATE", "Birim oluşturma"),
                            ("DEPARTMENT_UPDATE", "Birim güncelleme"),
                        ],
                        max_length=30,
                        verbose_name="İşlem",
                    ),
                ),
                ("object_type", models.CharField(blank=True, max_length=50, verbose_name="Nesne türü")),
                ("object_id", models.CharField(blank=True, max_length=50, verbose_name="Nesne no")),
                ("object_repr", models.CharField(blank=True, max_length=255, verbose_name="Nesne")),
                ("details", models.JSONField(blank=True, default=dict, verbose_name="Ayrıntılar")),
                ("ip_address", models.GenericIPAddressField(blank=True, null=True, verbose_name="IP adresi")),
                ("user_agent", models.CharField(blank=True, max_length=255, verbose_name="Tarayıcı")),
                (
                    "created_at",
                    models.DateTimeField(db_index=True, default=django.utils.timezone.now, verbose_name="Zaman"),
                ),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="audit_logs",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Kullanıcı",
                    ),
                ),
            ],
            options={
                "verbose_name": "İşlem kaydı",
                "verbose_name_plural": "İşlem kayıtları",
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(fields=["action", "created_at"], name="audit_action_idx"),
                    models.Index(fields=["object_type", "object_id"], name="audit_object_idx"),
                    models.Index(fields=["username", "created_at"], name="audit_username_idx"),
                ],
            },
        ),
    ]
