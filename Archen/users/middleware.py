"""Lightweight activity logger for manager accounts."""

from __future__ import annotations

from .models import UserActivityLog


def _client_ip(request) -> str | None:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


class UserActivityMiddleware:
    """
    Persist per-request activity for managers so we can build daily summaries.

    - Skips unauthenticated users and static/media requests.
    - Classifies actions based on HTTP method with simple heuristics.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        self._log(request, response)
        return response

    def _log(self, request, response) -> None:
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return
        if getattr(user, "role", None) != "manager":
            return

        path = (request.path or "").strip()
        if path.startswith("/static/") or path.startswith("/media/"):
            return

        method = (request.method or "GET").upper()
        if method in ("GET", "HEAD", "OPTIONS"):
            action = "view"
        elif method == "DELETE":
            action = "delete"
        elif method in ("POST", "PUT", "PATCH"):
            action = "update"
            low_path = path.lower()
            if "delete" in low_path:
                action = "delete"
            elif any(k in low_path for k in ("add", "create", "new")):
                action = "create"
        else:
            action = "other"

        try:
            UserActivityLog.objects.create(
                user=user,
                path=path[:255],
                method=method[:10],
                action=action,
                status_code=getattr(response, "status_code", None),
                ip_address=_client_ip(request),
                user_agent=request.META.get("HTTP_USER_AGENT"),
            )
        except Exception:
            # Never break the request cycle because of logging issues.
            return
