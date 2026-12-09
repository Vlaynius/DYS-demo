"""İşlem kayıtlarının kime ne kadar gösterileceği.

- Sistem yöneticisi: tüm kayıtlar.
- Birim yöneticisi: yalnızca kendi birimiyle ilgili kayıtlar:
    * birimindeki kullanıcıların yaptığı işlemler (başarısız giriş denemeleri dahil),
    * kim yaparsa yapsın biriminin belgeleri ve kategorileri üzerindeki işlemler,
    * birimindeki kullanıcı hesapları üzerindeki işlemler (ör. rolünün değiştirilmesi),
    * biriminin kendisi üzerindeki işlemler (ör. birim adının değiştirilmesi).
- Diğer roller: hiçbir kayıt.
"""
from django.db.models import CharField, Q
from django.db.models.functions import Cast

from .models import AuditLog


def ids_as_text(queryset):
    # object_id metin alanıdır; alt sorguda karşılaştırmak için kimlikler metne çevrilir.
    return queryset.annotate(_sid=Cast("pk", CharField())).values("_sid")


def department_condition(department_id):
    from accounts.models import User
    from documents.models import Category, Document

    usernames = User.objects.filter(department_id=department_id).values("username")
    return (
        Q(user__department_id=department_id)
        | Q(user__isnull=True, username__in=usernames)
        | Q(object_type="document", object_id__in=ids_as_text(Document.objects.filter(department_id=department_id)))
        | Q(object_type="category", object_id__in=ids_as_text(Category.objects.filter(department_id=department_id)))
        | Q(object_type="user", object_id__in=ids_as_text(User.objects.filter(department_id=department_id)))
        | Q(object_type="department", object_id=str(department_id))
    )


def visible_logs(user, queryset=None):
    qs = AuditLog.objects.all() if queryset is None else queryset
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return qs.none()
    if user.is_system_admin:
        return qs
    if user.can_view_department_audit:
        return qs.filter(department_condition(user.department_id))
    return qs.none()
