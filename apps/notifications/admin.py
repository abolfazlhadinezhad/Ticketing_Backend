from django.contrib import admin

from apps.tickets.admin import AuditAdmin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(AuditAdmin):
    list_display = ("kind", "recipient", "created_at", "read_at")
    list_filter = ("kind", "read_at")
    search_fields = ("recipient__display_name",)
    list_select_related = ("recipient", "event")
