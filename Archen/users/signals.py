"""Authentication signals to capture login/logout metadata."""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_migrate
from django.db.utils import OperationalError, ProgrammingError
from django.dispatch import receiver
from django.utils import timezone

from .models import UserSessionLog


def _client_ip(request) -> str | None:
    if not request:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def _client_mac(request) -> str | None:
    if not request:
        return None
    for header in ("HTTP_X_DEVICE_MAC", "HTTP_X_MAC_ADDRESS", "HTTP_X_CLIENT_MAC"):
        val = request.META.get(header)
        if val:
            return val.strip()
    return None


def _parse_user_agent(ua: str | None) -> tuple[str, str, str]:
    """Return (device, os, browser) based on a lightweight UA parse."""
    if not ua:
        return "", "", ""
    ua = ua or ""
    lowered = ua.lower()

    # Device
    device = "موبایل" if "mobile" in lowered or "android" in lowered or "iphone" in lowered else "دسکتاپ"

    # OS
    if "android" in lowered:
        os = "Android"
    elif "iphone" in lowered or "ios" in lowered:
        os = "iOS"
    elif "windows" in lowered:
        os = "Windows"
    elif "mac os" in lowered or "macintosh" in lowered:
        os = "macOS"
    elif "linux" in lowered:
        os = "Linux"
    else:
        os = ""

    # Browser
    if "chrome" in lowered and "safari" in lowered:
        browser = "Chrome"
    elif "safari" in lowered:
        browser = "Safari"
    elif "firefox" in lowered:
        browser = "Firefox"
    elif "edge" in lowered:
        browser = "Edge"
    else:
        browser = ""

    return device, os, browser


@receiver(post_migrate)
def ensure_core_admin_user(sender, **kwargs):
    """
    Ensure that the dedicated Administrator superuser exists and demote the
    legacy superuser account for Hamidreza to a normal manager-level user.
    This hook is idempotent and runs after users app migrations.
    """
    app_label = getattr(sender, "label", "")
    if app_label != "users":
        return

    try:
        User = get_user_model()
    except Exception:
        return

    try:
        admin_user, created = User.objects.get_or_create(
            username="Administrator",
            defaults={
                "full_name": "ادمین",
                "role": "admin",
                "is_superuser": True,
                "is_staff": True,
                "is_active": True,
            },
        )
    except (OperationalError, ProgrammingError):
        # Tables are not ready yet; skip silently.
        return
    except Exception:
        return

    # Set the initial password only when the account is first created.
    if created:
        try:
            admin_user.set_password("@rch3n#1404")
            admin_user.save()
        except Exception:
            # Avoid breaking migrations if password hashing fails unexpectedly.
            pass
    else:
        changed = False
        if not admin_user.is_superuser:
            admin_user.is_superuser = True
            changed = True
        if not admin_user.is_staff:
            admin_user.is_staff = True
            changed = True
        if not admin_user.is_active:
            admin_user.is_active = True
            changed = True
        if not getattr(admin_user, "full_name", ""):
            admin_user.full_name = "ادمین"
            changed = True
        if getattr(admin_user, "role", "") != "admin":
            admin_user.role = "admin"
            changed = True
        if changed:
            try:
                admin_user.save()
            except Exception:
                pass

    # Demote the existing Hamidreza superuser account to a normal manager.
    try:
        hamid = (
            User.objects.filter(full_name="حمیدرضا نجاری", is_superuser=True)
            .exclude(username="Administrator")
            .first()
        )
        if hamid:
            hamid.is_superuser = False
            # Keep staff status so the user can still access the admin UI.
            if not hamid.is_staff:
                hamid.is_staff = True
            if getattr(hamid, "role", "") != "manager":
                hamid.role = "manager"
            hamid.save(update_fields=["is_superuser", "is_staff", "role"])
    except Exception:
        # Never block migrations because of data adjustment issues.
        pass


@receiver(user_logged_in)
def handle_login(sender, request, user, **kwargs):
    # Ensure we have a session key to track the login
    try:
        if request and hasattr(request, "session") and not request.session.session_key:
            request.session.save()
    except Exception:
        pass

    ua = request.META.get("HTTP_USER_AGENT") if request else ""
    device, os, browser = _parse_user_agent(ua)
    try:
        UserSessionLog.objects.create(
            user=user,
            session_key=getattr(getattr(request, "session", None), "session_key", "") or "",
            login_at=timezone.now(),
            ip_address=_client_ip(request),
            mac_address=_client_mac(request),
            user_agent=ua,
            device=device,
            os=os,
            browser=browser,
        )
    except Exception:
        # Avoid breaking login flow if audit logging fails
        pass


@receiver(user_logged_out)
def handle_logout(sender, request, user, **kwargs):
    now = timezone.now()
    session_key = getattr(getattr(request, "session", None), "session_key", "") or ""
    qs = UserSessionLog.objects.filter(user=user, logout_at__isnull=True)
    if session_key:
        qs = qs.filter(session_key=session_key)
    try:
        updated = qs.update(logout_at=now)
        if updated == 0:
            # Fallback: close the most recent open log for this user
            latest = UserSessionLog.objects.filter(user=user, logout_at__isnull=True).order_by("-login_at").first()
            if latest:
                latest.logout_at = now
                latest.save(update_fields=["logout_at"])
    except Exception:
        pass
