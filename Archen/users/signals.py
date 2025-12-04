"""Authentication signals to capture login/logout metadata."""

from __future__ import annotations

from django.contrib.auth.signals import user_logged_in, user_logged_out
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
