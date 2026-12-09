import os
import uuid
from collections import defaultdict

from django.conf import settings
from django.db import models
from django.utils import timezone


def version_upload_path(instance, filename):
    """Dosyalar orijinal adıyla değil, tahmin edilemez bir UUID ile saklanır.
    Orijinal ad veritabanında (original_name) tutulur. Böylece aynı adlı dosyalar
    çakışmaz, Türkçe/özel karakter sorunları ve dizin geçişi (path traversal) önlenir."""
    ext = os.path.splitext(filename)[1].lower()[:10]
    now = timezone.now()
    return f"documents/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{ext}"


class Category(models.Model):
    """Hiyerarşik (ağaç yapılı) belge kategorisi. Saklama süresi arşivleme için kullanılır."""

    name = models.CharField("Kategori adı", max_length=150)
    parent = models.ForeignKey(
        "self",
        verbose_name="Üst kategori",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    department = models.ForeignKey(
        "accounts.Department",
        verbose_name="Birim",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="categories",
        help_text="Boş bırakılırsa kurum geneli (ortak) kategoridir. Birime bağlı kategorileri yalnızca "
        "o birimin kullanıcıları görür ve belge yükleyebilir.",
    )
    description = models.TextField("Açıklama", blank=True)
    retention_years = models.PositiveSmallIntegerField(
        "Saklama süresi (yıl)",
        null=True,
        blank=True,
        help_text="Arşivlenen belgelerin en az kaç yıl saklanacağı. Boş bırakılırsa süresiz.",
    )
    is_active = models.BooleanField("Aktif", default=True)
    created_at = models.DateTimeField("Oluşturulma", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Kategori"
        verbose_name_plural = "Kategoriler"
        constraints = [
            models.UniqueConstraint(fields=["parent", "name"], name="uniq_category_name_per_parent"),
        ]

    def __str__(self):
        return self.full_path

    @property
    def full_path(self):
        names, node, guard = [], self, 0
        while node is not None and guard < 20:
            names.append(node.name)
            node = node.parent
            guard += 1
        return " / ".join(reversed(names))

    def descendant_ids(self):
        """Kendisi ve tüm alt kategorilerinin id listesi (tek sorgu ile)."""
        children = defaultdict(list)
        for cid, pid in Category.objects.values_list("id", "parent_id"):
            children[pid].append(cid)
        result, stack = [self.pk], [self.pk]
        while stack:
            current = stack.pop()
            for child in children[current]:
                if child not in result:
                    result.append(child)
                    stack.append(child)
        return result


class Tag(models.Model):
    name = models.CharField("Etiket", max_length=50, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Etiket"
        verbose_name_plural = "Etiketler"

    def __str__(self):
        return self.name


class Document(models.Model):
    """Belgenin üst verisi (metadata). Dosyanın kendisi DocumentVersion'da tutulur."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Aktif"
        ARCHIVED = "ARCHIVED", "Arşivde"
        TRASHED = "TRASHED", "Çöp kutusunda"

    class Confidentiality(models.TextChoices):
        PUBLIC = "PUBLIC", "Kurum geneli"
        INTERNAL = "INTERNAL", "Birim içi"
        CONFIDENTIAL = "CONFIDENTIAL", "Gizli"

    document_no = models.CharField("Belge no", max_length=30, unique=True, null=True, blank=True, editable=False)
    title = models.CharField("Başlık", max_length=255)
    description = models.TextField("Açıklama", blank=True)
    category = models.ForeignKey(Category, verbose_name="Kategori", on_delete=models.PROTECT, related_name="documents")
    tags = models.ManyToManyField(Tag, verbose_name="Etiketler", blank=True, related_name="documents")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="Sahibi", on_delete=models.PROTECT, related_name="owned_documents"
    )
    department = models.ForeignKey(
        "accounts.Department",
        verbose_name="Birim",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="documents",
    )
    confidentiality = models.CharField(
        "Gizlilik", max_length=12, choices=Confidentiality.choices, default=Confidentiality.INTERNAL
    )
    status = models.CharField("Durum", max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField("Oluşturulma", auto_now_add=True)
    updated_at = models.DateTimeField("Güncellenme", auto_now=True)
    archived_at = models.DateTimeField("Arşivlenme", null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="Arşivleyen",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    retention_until = models.DateField("Saklama bitiş tarihi", null=True, blank=True)
    trashed_at = models.DateTimeField("Silinme", null=True, blank=True)
    # Arama için normalleştirilmiş metin: belge no, başlık, açıklama, etiketler ve dosya adları.
    # Sinyallerle otomatik güncellenir (bkz. documents/signals.py, documents/text.py).
    search_text = models.TextField("Arama metni", blank=True, default="", editable=False)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "Belge"
        verbose_name_plural = "Belgeler"
        indexes = [
            models.Index(fields=["status", "confidentiality"], name="doc_status_conf_idx"),
            models.Index(fields=["department", "status"], name="doc_dept_status_idx"),
            models.Index(fields=["created_at"], name="doc_created_idx"),
        ]

    def __str__(self):
        return f"{self.document_no or '-'} {self.title}"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.document_no:
            # Birincil anahtara dayalı, tekil ve okunabilir belge numarası.
            self.document_no = f"DYS-{self.created_at:%Y}-{self.pk:06d}"
            super().save(update_fields=["document_no"])

    @property
    def current_version(self):
        if not hasattr(self, "_current_version"):
            self._current_version = self.versions.order_by("-version_no").first()
        return self._current_version


class DocumentVersion(models.Model):
    """Belgenin her yüklenen dosyası ayrı bir sürüm olarak saklanır (sürüm kontrolü)."""

    document = models.ForeignKey(Document, verbose_name="Belge", on_delete=models.CASCADE, related_name="versions")
    version_no = models.PositiveIntegerField("Sürüm")
    file = models.FileField("Dosya", upload_to=version_upload_path, max_length=255)
    original_name = models.CharField("Orijinal dosya adı", max_length=255)
    extension = models.CharField("Uzantı", max_length=10)
    mime_type = models.CharField("MIME türü", max_length=100, blank=True)
    file_size = models.PositiveBigIntegerField("Boyut (bayt)")
    checksum_sha256 = models.CharField("SHA-256 özeti", max_length=64, db_index=True)
    note = models.CharField("Sürüm notu", max_length=255, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="Yükleyen", on_delete=models.PROTECT, related_name="uploaded_versions"
    )
    uploaded_at = models.DateTimeField("Yüklenme", auto_now_add=True)

    class Meta:
        ordering = ["-version_no"]
        verbose_name = "Belge sürümü"
        verbose_name_plural = "Belge sürümleri"
        constraints = [
            models.UniqueConstraint(fields=["document", "version_no"], name="uniq_document_version"),
        ]

    def __str__(self):
        return f"{self.document} v{self.version_no}"
