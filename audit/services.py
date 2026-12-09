from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import AuditLog

_UNSET = object()


def get_client_ip(request):
    ip = request.META.get("REMOTE_ADDR") or None
    return ip


def log_action(request, action, obj=None, *, user=_UNSET, username=None, details=None):
    """Bir işlemi denetim kaydına yazar.

    request: HttpRequest (yoksa None). user verilmezse request.user kullanılır.
    obj: işlemin yapıldığı model nesnesi (Document, Category, User ...).
    """
    if user is _UNSET:
        user = getattr(request, "user", None) if request is not None else None
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None

    entry = AuditLog(
        user=user,
        username=(username if username is not None else (user.get_username() if user else ""))[:150],
        action=action,
        details=details or {},
    )
    if obj is not None:
        entry.object_type = obj._meta.model_name
        entry.object_id = str(obj.pk)
        entry.object_repr = str(obj)[:255]
    if request is not None:
        entry.ip_address = get_client_ip(request)
        entry.user_agent = request.META.get("HTTP_USER_AGENT", "")[:255]
    entry.save()
    return entry


MAX_VALUE_LENGTH = 200


def _display_value(instance, name):
    field = instance._meta.get_field(name)
    if field.choices:
        value = getattr(instance, f"get_{name}_display")()
    elif field.is_relation:
        related = getattr(instance, name)
        value = str(related) if related is not None else ""
    else:
        value = getattr(instance, name)
    if isinstance(value, bool):
        value = "Evet" if value else "Hayır"
    value = "" if value is None else str(value)
    return value if len(value) <= MAX_VALUE_LENGTH else value[: MAX_VALUE_LENGTH - 1] + "…"


def snapshot(instance, fields):
    """Nesnenin verilen alanlarının okunabilir değerleri (değişiklik kaydı için).
    ModelForm doğrulaması nesneyi yerinde değiştirdiği için form doğrulanmadan ÖNCE alınmalıdır."""
    return {name: _display_value(instance, name) for name in fields}


def change_details(instance, before, extra_before=None, extra_after=None):
    """Önceki anlık görüntü ile nesnenin şimdiki hâlini karşılaştırır.

    Dönüş: {"changed": [alan etiketleri], "changes": {etiket: {"eski": .., "yeni": ..}}}
    extra_before / extra_after: modelde alan olmayan değerler (ör. etiketler) için {etiket: değer}.
    """
    changes = {}
    for name, old in before.items():
        new = _display_value(instance, name)
        if old != new:
            label = str(instance._meta.get_field(name).verbose_name)
            changes[label[:1].upper() + label[1:]] = {"eski": old, "yeni": new}
    for label, old in (extra_before or {}).items():
        new = (extra_after or {}).get(label, "")
        if old != new:
            changes[label] = {"eski": old, "yeni": new}
    return {"changed": list(changes), "changes": changes}


def is_locked_out(username):
    """Son DYS_LOCKOUT_MINUTES dakika içinde (son başarılı girişten sonra)
    DYS_LOCKOUT_THRESHOLD kadar başarısız deneme varsa hesap geçici olarak kilitlenir."""
    if not username:
        return False
    since = timezone.now() - timedelta(minutes=settings.DYS_LOCKOUT_MINUTES)
    last_success = (
        AuditLog.objects.filter(action=AuditLog.Action.LOGIN, username__iexact=username, created_at__gte=since)
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    if last_success:
        since = last_success
    failures = AuditLog.objects.filter(
        action=AuditLog.Action.LOGIN_FAILED, username__iexact=username, created_at__gt=since
    ).count()
    return failures >= settings.DYS_LOCKOUT_THRESHOLD
