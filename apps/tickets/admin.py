from django.contrib import admin

from apps.audit.service import AuditedAdmin

from .models import MessageRead, SavedReply, Ticket, TicketAttachment, TicketEvent, TicketFeedback, TicketMessage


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


@admin.register(SavedReply)
class SavedReplyAdmin(AuditedAdmin, admin.ModelAdmin):
    fields = ("team", "title", "category", "body")
    list_display = ("title", "category", "team", "updated_at")
    list_filter = ("category", "team")
    search_fields = ("title", "body")
    autocomplete_fields = ("team",)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(team__isnull=False)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if "team" in form.base_fields:
            form.base_fields["team"].required = True
        return form


@admin.register(TicketFeedback)
class FeedbackAdmin(AuditAdmin):
    list_display = ("ticket", "cycle", "rating", "team", "supporter", "active")
    list_filter = ("rating", "active", "team")
    search_fields = ("ticket__ticket_number",)
    list_select_related = ("ticket", "team", "supporter")


@admin.register(MessageRead)
class ReceiptAdmin(AuditAdmin):
    list_display = ("message_id", "reader", "read_at")
    list_select_related = ("reader",)
