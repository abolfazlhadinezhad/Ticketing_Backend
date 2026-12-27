from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils.html import format_html
from rest_framework.exceptions import NotFound

from apps.attachments.downloads import private_file
from apps.audit.service import AuditedAdmin

from .models import MessageRead, SavedReply, Ticket, TicketAttachment, TicketEvent, TicketFeedback, TicketMessage
from .workflow import record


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

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_internal=False)


@admin.register(TicketEvent)
class EventAdmin(AuditAdmin):
    list_display = ("ticket", "kind", "actor", "created_at")
    list_filter = ("kind",)
    list_select_related = ("ticket", "actor")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_internal=False)


@admin.register(TicketAttachment)
class AttachmentAdmin(AuditedAdmin, AuditAdmin):
    fields = ("message", "original_name", "content_type", "size_bytes", "created_at", "download_link")
    readonly_fields = fields
    list_display = ("original_name", "content_type", "size_bytes", "created_at", "download_link")
    search_fields = ("original_name", "message__ticket__ticket_number")
    list_filter = ("content_type",)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(message__is_internal=False)

    def has_delete_permission(self, request, obj=None):
        return admin.ModelAdmin.has_delete_permission(self, request, obj)

    def get_urls(self):
        return [
            path("<uuid:pk>/download/", self.admin_site.admin_view(self.download), name="tickets_attachment_download"),
            *super().get_urls(),
        ]

    @admin.display(description="Download")
    def download_link(self, item):
        return format_html('<a href="{}">Download</a>', reverse("admin:tickets_attachment_download", args=[item.pk]))

    def download(self, request, pk):
        item = get_object_or_404(self.get_queryset(request), pk=pk)
        if not self.has_view_permission(request, item):
            raise PermissionDenied
        try:
            return private_file(item.file, item.original_name, item.content_type, attachment=True)
        except NotFound as exc:
            raise Http404 from exc

    def log_removal(self, request, item):
        record(item.message.ticket, request.user, TicketEvent.Kind.ATTACHMENT_REMOVED,
               {"attachment_id": str(item.pk)})

    def delete_model(self, request, obj):
        self.log_removal(request, obj)
        return super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for item in queryset.select_related("message__ticket").iterator():
            self.log_removal(request, item)
        return super().delete_queryset(request, queryset)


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

    def get_queryset(self, request):
        return super().get_queryset(request).filter(message__is_internal=False)
    list_select_related = ("reader",)
