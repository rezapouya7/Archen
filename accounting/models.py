"""
Database models for the accounting app.

This module introduces a normalized ``FinanceRecord`` model to replace the
JSON-file based storage previously used in ``accounting.views``.  Records
represent simple receivable/payable entries for an entity together with an
optional description and Jalali-aware timestamp fields.
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _


class FinanceRecord(models.Model):
    """Single receivable/payable entry used in the accounting dashboard."""

    RECORD_TYPE_CHOICES = [
        ("receivable", _("بستانکاری")),
        ("payable", _("بدهکاری")),
    ]

    entity_name = models.CharField(
        max_length=255,
        verbose_name=_("نام شخص/شرکت"),
    )
    amount = models.PositiveBigIntegerField(
        verbose_name=_("مبلغ (ریال)"),
    )
    record_type = models.CharField(
        max_length=20,
        choices=RECORD_TYPE_CHOICES,
        verbose_name=_("نوع حساب"),
    )
    description = models.TextField(
        blank=True,
        verbose_name=_("توضیحات"),
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("زمان ایجاد"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_("آخرین ویرایش"),
    )

    class Meta:
        verbose_name = _("رکورد مالی")
        verbose_name_plural = _("رکوردهای مالی")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["record_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.entity_name} - {self.amount} - {self.record_type}"


__all__ = ["FinanceRecord"]

