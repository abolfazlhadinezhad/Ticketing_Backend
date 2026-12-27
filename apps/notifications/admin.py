from django.contrib import admin

from apps.tickets.admin import AuditAdmin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(AuditAdmin):
    fields = ("title", "recipient", "created_at", "read_at")
    list_display = ("title", "recipient", "created_at", "read_at")
    list_filter = ("title", "read_at")
    search_fields = ("recipient__display_name",)
    list_select_related = ("recipient", "event")
