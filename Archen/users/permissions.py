# PATH: /Archen/users/permissions.py
"""
Shared role-based access helpers.

The project gates most views with ad-hoc ``user_passes_test`` lambdas defined
locally in each app. That duplication is how ``orders`` ended up with no role
checks at all while every sibling app had them: there was no single place to
copy the rule from.

Import the decorator from here instead of redefining it per app.
"""

from __future__ import annotations

from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import HttpResponseForbidden

from production_line.utils import get_user_role

MANAGER_ONLY = 'manager'
MANAGER_OR_ACCOUNTANT = 'manager_or_accountant'


def user_has_role(user, allowed: tuple[str, ...] | set[str] | str) -> bool:
    """Return True when ``user`` holds one of ``allowed`` canonical roles."""
    if not getattr(user, 'is_authenticated', False):
        return False
    if isinstance(allowed, str):
        allowed = (allowed,)
    role = get_user_role(user)
    if role is None:
        return False
    return role in allowed


def is_manager_or_accountant(user) -> bool:
    """Permission predicate shared by user_passes_test and role_required."""
    return user_has_role(user, ('manager', 'accountant'))


def is_manager(user) -> bool:
    """Managers and superusers (the dedicated Administrator account)."""
    if getattr(user, 'is_superuser', False):
        return True
    return user_has_role(user, ('manager',))


def role_required(allowance: str = MANAGER_OR_ACCOUNTANT):
    """
    Require an authenticated user holding a permitted role.

    Unlike ``user_passes_test`` this returns a 403 rather than redirecting,
    which is the correct signal for an API caller who is already
    authenticated but not authorised.

    Usage::

        @login_required
        @role_required(MANAGER_ONLY)
        def my_view(request): ...
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = getattr(request, 'user', None)
            if not getattr(user, 'is_authenticated', False):
                return HttpResponseForbidden('ابتدا وارد شوید.')
            if getattr(user, 'is_superuser', False):
                return view_func(request, *args, **kwargs)
            if allowance == MANAGER_ONLY:
                allowed = ('manager',)
            elif allowance == MANAGER_OR_ACCOUNTANT:
                allowed = ('manager', 'accountant')
            else:  # pragma: no cover - defensive
                raise PermissionDenied('Unknown role allowance')
            if not user_has_role(user, allowed):
                return HttpResponseForbidden('شما اجازه دسترسی به این بخش را ندارید.')
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
