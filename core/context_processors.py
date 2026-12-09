from django.conf import settings


def dys(request):
    """Şablonlarda menü ve butonları role göre göstermek için yetki bayrakları."""
    context = {"dys_app_name": settings.DYS_APP_NAME}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        context["dys_perms"] = {
            "is_admin": user.is_system_admin,
            "can_upload": user.can_upload,
            "can_manage_categories": user.can_manage_categories,
            "can_manage_users": user.can_manage_users,
            "can_view_audit": user.can_view_audit,
            "can_view_reports": user.can_view_department_audit,
        }
    return context
