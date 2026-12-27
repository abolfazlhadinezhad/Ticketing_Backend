from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    def __str__(self):
        return f"گزارش عملیات شمارهٔ {self.pk}"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, verbose_name="انجام‌دهنده")
    action = models.CharField("عملیات", max_length=60)
    entity_type = models.CharField("نوع رکورد", max_length=100)
    entity_id = models.CharField("شناسهٔ رکورد", max_length=80)
    description = models.CharField("توضیحات", max_length=150)
    metadata = models.JSONField("اطلاعات تکمیلی", default=dict, blank=True)
    ip_address = models.GenericIPAddressField("نشانی آی‌پی", null=True)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)

    class Meta:
        verbose_name = "گزارش عملیات"
        verbose_name_plural = "گزارش عملیات"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["entity_type", "entity_id"])]
