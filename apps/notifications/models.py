from uuid import uuid4

from django.conf import settings
from django.db import models


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="notifications")
    event = models.ForeignKey("tickets.TicketEvent", models.PROTECT, related_name="notifications")
    kind = models.CharField(max_length=18)
    title = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["recipient", "read_at", "-created_at"])]
        constraints = [models.UniqueConstraint(fields=["recipient", "event"], name="notification_once_per_recipient")]
