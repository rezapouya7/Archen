# PATH: /Archen/users/models.py
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class CustomUser(AbstractUser):
    ROLE_CHOICES = [
        ('admin', 'ادمین'),
        ('manager', 'مدیر'),
        ('seller', 'فروشنده'),
        ('accountant', 'حسابدار'),
        ('cutter_master', 'برشکار'),
        ('cnc_master', 'اپراتور سی‌ان‌سی'),
        ('assembly_master', 'مونتاژ‌کار'),
        ('undercoating_master', 'زیرکار‌'),
        ('painting_master', 'نقاش'),
        ('workpage_master', 'صفحه‌کار'),
        ('sewing_master', 'خیاط'),
        ('upholstery_master', 'رویه‌کوب'),
        ('packaging_master', 'بسته‌بند'),
    ]

    full_name = models.CharField(max_length=150)
    role = models.CharField(max_length=30, choices=ROLE_CHOICES)

    def __str__(self):
        return self.full_name or self.username

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"


class UserSessionLog(models.Model):
    """Snapshot of each login/logout with basic device metadata."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="session_logs",
    )
    session_key = models.CharField(max_length=64, db_index=True)
    login_at = models.DateTimeField(default=timezone.now, db_index=True)
    logout_at = models.DateTimeField(null=True, blank=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    mac_address = models.CharField(max_length=64, null=True, blank=True)
    user_agent = models.TextField(blank=True, null=True)
    device = models.CharField(max_length=120, blank=True, default="")
    os = models.CharField(max_length=120, blank=True, default="")
    browser = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        ordering = ["-login_at"]
        indexes = [
            models.Index(fields=["session_key"]),
            models.Index(fields=["user", "login_at"]),
        ]

    def __str__(self):
        return f"{self.user} @ {self.login_at}"

    @property
    def last_seen(self):
        return self.logout_at or self.login_at

    def device_label(self) -> str:
        parts = [self.device or "", self.os or ""]
        browser = self.browser or ""
        base = " ".join(p for p in parts if p).strip() or "-"
        return f"{base} · {browser}" if browser else base


class UserActivityLog(models.Model):
    """Per-request activity log for managers (page views + edits)."""

    ACTION_CHOICES = [
        ("view", "view"),
        ("create", "create"),
        ("update", "update"),
        ("delete", "delete"),
        ("other", "other"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="activity_logs",
    )
    path = models.CharField(max_length=255)
    method = models.CharField(max_length=10)
    action = models.CharField(max_length=12, choices=ACTION_CHOICES, default="other")
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"])]

    def __str__(self):
        return f"{self.user} {self.action} {self.path}"
