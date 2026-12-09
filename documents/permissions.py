"""
Rol + birim + gizlilik düzeyine dayalı erişim kuralları.

Tüm görünürlük kararları tek bir fonksiyonda (visible_documents) toplanmıştır.
Liste, arama, detay, indirme gibi bütün ekranlar bu sorgu üzerinden çalıştığından
bir kullanıcının yetkisi olmayan belgeyi URL'deki numarayı değiştirerek açması
(IDOR) mümkün değildir.

Görünürlük matrisi:
                    | Kurum geneli | Birim içi       | Gizli
  Sistem yöneticisi | Evet         | Evet            | Evet
  Birim yöneticisi  | Evet         | Kendi birimi    | Kendi birimi
  Personel          | Evet         | Kendi birimi    | Yalnızca kendi belgesi
  Okuyucu           | Evet         | Kendi birimi    | Hayır
  (Her kullanıcı kendi yüklediği belgeyi görür.)

Kategori kuralları:
  - Birimi boş kategori kurum geneli (ortak) kategoridir; herkes görür.
  - Birime bağlı kategoriyi yalnızca o birimin kullanıcıları ve sistem yöneticisi görür;
    belge yükleme/düzenleme ekranında da yalnızca görülebilen kategoriler seçilebilir.
  - Birim yöneticisi yalnızca kendi biriminin kategorilerini yönetir; ortak kategorileri
    yalnızca sistem yöneticisi yönetir.
  - Belgenin okunabilirliğine kategori değil gizlilik düzeyi karar verir (yukarıdaki matris).
"""
from django.db.models import Q

from .models import Category, Document


def visible_categories(user, queryset=None):
    qs = Category.objects.all() if queryset is None else queryset
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return qs.none()
    if user.is_system_admin:
        return qs
    condition = Q(department__isnull=True)
    if user.department_id:
        condition |= Q(department_id=user.department_id)
    return qs.filter(condition)


def can_manage_category(user, category):
    if user.is_system_admin:
        return True
    return (
        user.is_manager
        and user.department_id is not None
        and category.department_id == user.department_id
    )


def visible_documents(user, queryset=None):
    qs = Document.objects.all() if queryset is None else queryset
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return qs.none()
    if user.is_system_admin:
        return qs
    condition = Q(owner=user) | Q(confidentiality=Document.Confidentiality.PUBLIC)
    if user.department_id:
        condition |= Q(confidentiality=Document.Confidentiality.INTERNAL, department_id=user.department_id)
        if user.is_manager:
            condition |= Q(confidentiality=Document.Confidentiality.CONFIDENTIAL, department_id=user.department_id)
    # Çöp kutusundaki belgeleri yalnızca sistem yöneticisi görür.
    return qs.filter(condition).exclude(status=Document.Status.TRASHED)


def can_view(user, document):
    return visible_documents(user).filter(pk=document.pk).exists()


def _is_department_manager(user, document):
    return user.is_manager and user.department_id is not None and user.department_id == document.department_id


def can_edit(user, document):
    if document.status != Document.Status.ACTIVE or not user.is_active:
        return False
    if user.is_system_admin or _is_department_manager(user, document):
        return True
    return document.owner_id == user.pk and user.can_upload


def can_archive(user, document):
    return document.status == Document.Status.ACTIVE and (
        user.is_system_admin or _is_department_manager(user, document)
    )


def can_unarchive(user, document):
    return document.status == Document.Status.ARCHIVED and (
        user.is_system_admin or _is_department_manager(user, document)
    )


def can_trash(user, document):
    # Arşivdeki belgeler saklama süresi güvencesi için silinemez.
    return can_edit(user, document)


def can_restore(user, document):
    return document.status == Document.Status.TRASHED and user.is_system_admin


def can_purge(user, document):
    return document.status == Document.Status.TRASHED and user.is_system_admin


def document_permissions(user, document):
    return {
        "edit": can_edit(user, document),
        "archive": can_archive(user, document),
        "unarchive": can_unarchive(user, document),
        "trash": can_trash(user, document),
        "restore": can_restore(user, document),
        "purge": can_purge(user, document),
    }
