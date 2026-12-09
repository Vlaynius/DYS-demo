import django.db.models.deletion
import documents.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Tag",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=50, unique=True, verbose_name="Etiket")),
            ],
            options={
                "verbose_name": "Etiket",
                "verbose_name_plural": "Etiketler",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="Category",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="Kategori adı")),
                ("description", models.TextField(blank=True, verbose_name="Açıklama")),
                (
                    "retention_years",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Arşivlenen belgelerin en az kaç yıl saklanacağı. Boş bırakılırsa süresiz.",
                        null=True,
                        verbose_name="Saklama süresi (yıl)",
                    ),
                ),
                ("is_active", models.BooleanField(default=True, verbose_name="Aktif")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Oluşturulma")),
                (
                    "parent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="children",
                        to="documents.category",
                        verbose_name="Üst kategori",
                    ),
                ),
            ],
            options={
                "verbose_name": "Kategori",
                "verbose_name_plural": "Kategoriler",
                "ordering": ["name"],
                "constraints": [
                    models.UniqueConstraint(fields=("parent", "name"), name="uniq_category_name_per_parent"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "document_no",
                    models.CharField(
                        blank=True, editable=False, max_length=30, null=True, unique=True, verbose_name="Belge no"
                    ),
                ),
                ("title", models.CharField(max_length=255, verbose_name="Başlık")),
                ("description", models.TextField(blank=True, verbose_name="Açıklama")),
                (
                    "confidentiality",
                    models.CharField(
                        choices=[("PUBLIC", "Kurum geneli"), ("INTERNAL", "Birim içi"), ("CONFIDENTIAL", "Gizli")],
                        default="INTERNAL",
                        max_length=12,
                        verbose_name="Gizlilik",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("ACTIVE", "Aktif"), ("ARCHIVED", "Arşivde"), ("TRASHED", "Çöp kutusunda")],
                        default="ACTIVE",
                        max_length=10,
                        verbose_name="Durum",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Oluşturulma")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Güncellenme")),
                ("archived_at", models.DateTimeField(blank=True, null=True, verbose_name="Arşivlenme")),
                ("retention_until", models.DateField(blank=True, null=True, verbose_name="Saklama bitiş tarihi")),
                ("trashed_at", models.DateTimeField(blank=True, null=True, verbose_name="Silinme")),
                (
                    "archived_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Arşivleyen",
                    ),
                ),
                (
                    "category",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="documents",
                        to="documents.category",
                        verbose_name="Kategori",
                    ),
                ),
                (
                    "department",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="documents",
                        to="accounts.department",
                        verbose_name="Birim",
                    ),
                ),
                (
                    "owner",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="owned_documents",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Sahibi",
                    ),
                ),
                (
                    "tags",
                    models.ManyToManyField(
                        blank=True, related_name="documents", to="documents.tag", verbose_name="Etiketler"
                    ),
                ),
            ],
            options={
                "verbose_name": "Belge",
                "verbose_name_plural": "Belgeler",
                "ordering": ["-updated_at"],
                "indexes": [
                    models.Index(fields=["status", "confidentiality"], name="doc_status_conf_idx"),
                    models.Index(fields=["department", "status"], name="doc_dept_status_idx"),
                    models.Index(fields=["created_at"], name="doc_created_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="DocumentVersion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("version_no", models.PositiveIntegerField(verbose_name="Sürüm")),
                (
                    "file",
                    models.FileField(max_length=255, upload_to=documents.models.version_upload_path, verbose_name="Dosya"),
                ),
                ("original_name", models.CharField(max_length=255, verbose_name="Orijinal dosya adı")),
                ("extension", models.CharField(max_length=10, verbose_name="Uzantı")),
                ("mime_type", models.CharField(blank=True, max_length=100, verbose_name="MIME türü")),
                ("file_size", models.PositiveBigIntegerField(verbose_name="Boyut (bayt)")),
                ("checksum_sha256", models.CharField(db_index=True, max_length=64, verbose_name="SHA-256 özeti")),
                ("note", models.CharField(blank=True, max_length=255, verbose_name="Sürüm notu")),
                ("uploaded_at", models.DateTimeField(auto_now_add=True, verbose_name="Yüklenme")),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="versions",
                        to="documents.document",
                        verbose_name="Belge",
                    ),
                ),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="uploaded_versions",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Yükleyen",
                    ),
                ),
            ],
            options={
                "verbose_name": "Belge sürümü",
                "verbose_name_plural": "Belge sürümleri",
                "ordering": ["-version_no"],
                "constraints": [
                    models.UniqueConstraint(fields=("document", "version_no"), name="uniq_document_version"),
                ],
            },
        ),
    ]
