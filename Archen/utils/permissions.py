from functools import wraps

from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from production_line.utils import get_user_role


def roles_required(*allowed_roles):
    allowed = frozenset(allowed_roles)

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if get_user_role(user) not in allowed:
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


class RoleRequiredMixin(UserPassesTestMixin):
    allowed_roles: frozenset[str] = frozenset()
    raise_exception = True

    def test_func(self) -> bool:
        return get_user_role(self.request.user) in self.allowed_roles
