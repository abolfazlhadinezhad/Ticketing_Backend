from django.contrib import admin

from .models import Ticket, TicketAttachment, TicketEvent, TicketMessage


class AuditAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(AuditAdmin):
    list_display = ("ticket_number", "subject", "status", "priority", "assigned_team", "updated_at")
    list_filter = ("status", "priority", "section", "assigned_team")
    search_fields = ("ticket_number", "subject", "created_by__display_name")
    list_select_related = ("assigned_team",)


@admin.register(TicketMessage)
class MessageAdmin(AuditAdmin):
    list_display = ("ticket", "author", "author_kind", "created_at")
    list_select_related = ("ticket", "author")


@admin.register(TicketEvent)
class EventAdmin(AuditAdmin):
    list_display = ("ticket", "kind", "actor", "created_at")
    list_filter = ("kind",)
    list_select_related = ("ticket", "actor")


@admin.register(TicketAttachment)
class AttachmentAdmin(AuditAdmin):
    fields = ("message", "original_name", "content_type", "size_bytes", "created_at")
    list_display = ("original_name", "content_type", "size_bytes", "created_at")
