"""Belge iş kuralları: dosya doğrulama, sürüm ekleme, arşivleme, silme."""
import hashlib
import mimetypes
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .models import Document, DocumentVersion

# Dosya imzaları ("magic bytes"): uzantısı değiştirilmiş zararlı dosyaları yakalamak için.
FILE_SIGNATURES = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "gif": [b"GIF87a", b"GIF89a"],
    "tif": [b"II*\x00", b"MM\x00*"],
    "tiff": [b"II*\x00", b"MM\x00*"],
    # Office Open XML ve OpenDocument biçimleri ZIP tabanlıdır.
    "docx": [b"PK\x03\x04"],
    "xlsx": [b"PK\x03\x04"],
    "pptx": [b"PK\x03\x04"],
    "odt": [b"PK\x03\x04"],
    "ods": [b"PK\x03\x04"],
    "odp": [b"PK\x03\x04"],
    # Eski Office biçimleri (OLE2 bileşik belge).
    "doc": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    "xls": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
    "ppt": [b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"],
}
TEXT_EXTENSIONS = {"txt", "csv"}

# Tarayıcıda güvenle önizlenebilecek türler (SVG/HTML bilinçli olarak yok: XSS riski).
PREVIEWABLE_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "gif", "txt"}


def get_extension(filename):
    return os.path.splitext(filename or "")[1].lower().lstrip(".")


def _read_head(uploaded_file, size):
    uploaded_file.seek(0)
    head = uploaded_file.read(size)
    uploaded_file.seek(0)
    return head


def validate_upload(uploaded_file):
    """Yüklenen dosyayı uzantı, boyut ve içerik imzasına göre doğrular."""
    ext = get_extension(uploaded_file.name)
    allowed = settings.DYS_ALLOWED_EXTENSIONS
    if ext not in allowed:
        raise ValidationError(
            "'%(ext)s' uzantılı dosyalar kabul edilmiyor. İzin verilenler: %(allowed)s",
            code="extension",
            params={"ext": ext or "(uzantısız)", "allowed": ", ".join(allowed)},
        )
    if uploaded_file.size == 0:
        raise ValidationError("Boş dosya yüklenemez.", code="empty")
    max_bytes = int(settings.DYS_MAX_UPLOAD_MB * 1024 * 1024)
    if uploaded_file.size > max_bytes:
        raise ValidationError(
            "Dosya boyutu sınırı aşıldı (en fazla %(mb)s MB).",
            code="size",
            params={"mb": settings.DYS_MAX_UPLOAD_MB},
        )
    head = _read_head(uploaded_file, 1024)
    signatures = FILE_SIGNATURES.get(ext)
    if signatures and not any(head.startswith(sig) for sig in signatures):
        raise ValidationError(
            "Dosya içeriği '%(ext)s' biçimiyle uyuşmuyor. Dosya bozuk olabilir veya uzantısı değiştirilmiş olabilir.",
            code="signature",
            params={"ext": ext},
        )
    if ext in TEXT_EXTENSIONS and b"\x00" in head:
        raise ValidationError("Metin dosyası ikili (binary) veri içeriyor.", code="binary")
    return uploaded_file


def compute_sha256(uploaded_file):
    digest = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
    uploaded_file.seek(0)
    return digest.hexdigest()


def add_months_years(start, years):
    try:
        return start.replace(year=start.year + years)
    except ValueError:  # 29 Şubat -> 28 Şubat
        return start.replace(year=start.year + years, day=28)


@transaction.atomic
def add_version(document, user, uploaded_file, note=""):
    """Belgeye yeni sürüm ekler. Satır kilidi ile eşzamanlı yüklemelerde
    aynı sürüm numarasının iki kez verilmesi engellenir."""
    Document.objects.select_for_update().filter(pk=document.pk).first()
    last_no = document.versions.aggregate(m=Max("version_no"))["m"] or 0
    original_name = os.path.basename(uploaded_file.name)[:255]
    ext = get_extension(original_name)
    version = DocumentVersion(
        document=document,
        version_no=last_no + 1,
        original_name=original_name,
        extension=ext,
        mime_type=(mimetypes.guess_type(original_name)[0] or "application/octet-stream")[:100],
        file_size=uploaded_file.size,
        checksum_sha256=compute_sha256(uploaded_file),
        note=note[:255],
        uploaded_by=user,
    )
    version.file.save(original_name, uploaded_file, save=False)
    try:
        version.save()
    except Exception:
        # Veritabanı kaydı başarısız olursa diskte sahipsiz dosya bırakma.
        version.file.delete(save=False)
        raise
    Document.objects.filter(pk=document.pk).update(updated_at=timezone.now())
    if hasattr(document, "_current_version"):
        del document._current_version
    return version


@transaction.atomic
def create_document(form, user, uploaded_file, note="İlk sürüm"):
    document = form.save(commit=False)
    document.owner = user
    document.department = user.department
    document.save()
    form.save_tags(document)
    add_version(document, user, uploaded_file, note=note)
    return document


def find_duplicates(version):
    """Aynı içeriğe (SHA-256) sahip başka belgelerin sürümleri."""
    return (
        DocumentVersion.objects.filter(checksum_sha256=version.checksum_sha256)
        .exclude(document_id=version.document_id)
        .select_related("document")
    )


def archive_document(document, user):
    document.status = Document.Status.ARCHIVED
    document.archived_at = timezone.now()
    document.archived_by = user
    years = document.category.retention_years
    document.retention_until = add_months_years(timezone.localdate(), years) if years else None
    document.save(update_fields=["status", "archived_at", "archived_by", "retention_until", "updated_at"])


def unarchive_document(document):
    document.status = Document.Status.ACTIVE
    document.archived_at = None
    document.archived_by = None
    document.retention_until = None
    document.save(update_fields=["status", "archived_at", "archived_by", "retention_until", "updated_at"])


def trash_document(document):
    document.status = Document.Status.TRASHED
    document.trashed_at = timezone.now()
    document.save(update_fields=["status", "trashed_at", "updated_at"])


def restore_document(document):
    document.status = Document.Status.ACTIVE
    document.trashed_at = None
    document.save(update_fields=["status", "trashed_at", "updated_at"])


def purge_document(document):
    """Belgeyi ve tüm sürüm dosyalarını kalıcı olarak siler."""
    paths = [v.file.name for v in document.versions.all() if v.file]
    storage = DocumentVersion._meta.get_field("file").storage
    with transaction.atomic():
        document.delete()
    # Dosyalar ancak veritabanı silmesi kesinleştikten sonra diskten kaldırılır.
    for path in paths:
        if storage.exists(path):
            storage.delete(path)
