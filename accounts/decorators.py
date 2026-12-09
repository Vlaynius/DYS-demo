from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(test):
    """Giriş zorunluluğu + rol testi. Test başarısızsa erişim reddedilir (403)
    ve deneme denetim kaydına yazılır."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not test(request.user):
                from audit.models import AuditLog
                from audit.services import log_action

                log_action(request, AuditLog.Action.ACCESS_DENIED, details={"path": request.path})
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return login_required(wrapper)

    return decorator
