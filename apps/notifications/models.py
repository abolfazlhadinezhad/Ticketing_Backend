from uuid import uuid4

from django.conf import settings
from django.db import models


class Notification(models.Model):
    def __str__(self):
        return self.title

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="notifications", verbose_name="گیرنده")
    event = models.ForeignKey("tickets.TicketEvent", models.PROTECT, related_name="notifications", verbose_name="رویداد")
    kind = models.CharField("نوع", max_length=18)
    title = models.CharField("عنوان", max_length=150)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    read_at = models.DateTimeField("زمان مشاهده", null=True, blank=True)

    class Meta:
        verbose_name = "اعلان"
        verbose_name_plural = "اعلان‌ها"
        indexes = [models.Index(fields=["recipient", "read_at", "-created_at"])]
        constraints = [models.UniqueConstraint(fields=["recipient", "event"], name="notification_once_per_recipient")]
