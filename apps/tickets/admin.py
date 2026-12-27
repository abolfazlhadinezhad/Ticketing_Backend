from django.contrib import admin, messages
from django.db import transaction
from django.template.response import TemplateResponse
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.html import format_html
from rest_framework.exceptions import NotFound

from apps.attachments.downloads import private_file
from apps.audit.service import AuditedAdmin

from config.api_errors import RequestError
from config.jalali import JalaliDates
from .admin_forms import CreateTicketForm, UpdateTicketForm
from .models import Status, MessageRead, SavedReply, Ticket, TicketAttachment, TicketEvent, TicketFeedback, TicketMessage
from .workflow import record


class AuditAdmin(JalaliDates, admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Ticket)
class TicketAdmin(JalaliDates, AuditedAdmin, admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False

    def add_view(self, request, form_url="", extra_context=None):
        return self.editor(request)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        return self.editor(request, object_id)

    @transaction.atomic
    def editor(self, request, object_id=None):
        data = request.POST if request.method == "POST" else None
        ticket = None
        if object_id is None:
            if not self.has_add_permission(request):
                raise PermissionDenied
            form = CreateTicketForm(data)
        else:
            query = self.get_queryset(request)
            if data is not None:
                query = query.select_for_update()
            ticket = get_object_or_404(query, pk=object_id)
            if not self.has_view_or_change_permission(request, ticket):
                raise PermissionDenied
            editable = ticket.status != Status.CLOSED and self.has_change_permission(request, ticket)
            if data is not None and not editable:
                raise PermissionDenied
            form = UpdateTicketForm(ticket, data) if editable else None
        if form and form.is_valid():
            try:
                with transaction.atomic():
                    if ticket:
                        form.apply(request.user)
                        self.log_change(request, ticket, "به‌روزرسانی تیکت")
                    else:
                        ticket = form.create(request.user)
                        self.log_addition(request, ticket, "ثبت تیکت برای دانشجو")
            except RequestError as exc:
                form.add_error(None, {
                    "invalid_route": "زیربخش انتخاب‌شده به این بخش تعلق ندارد.",
                    "invalid_assignee": "پشتیبان انتخاب‌شده عضو تیم فعال این مسیر نیست.",
                    "route_unavailable": "برای این مسیر تیم فعال دارای پشتیبان تعریف نشده است.",
                }.get(exc.get_codes(), "انجام این تغییر مجاز نیست."))
            else:
                messages.success(request, "تیکت ذخیره شد.")
                return redirect("admin:tickets_ticket_change", ticket.pk)
        request.current_app = self.admin_site.name
        return TemplateResponse(request, "admin/ticket_editor.html", {
            **self.admin_site.each_context(request), "title": str(ticket) if ticket else "ثبت تیکت",
            "ticket": ticket, "form": form,
            "conversation": ticket.messages.filter(is_internal=False).select_related("author").prefetch_related("attachments") if ticket else [],
            "events": ticket.events.filter(is_internal=False).select_related("actor") if ticket else [],
        })


    list_display = ("ticket_number", "subject", "created_by", "assignee", "status", "priority", "assigned_team", "jalali_updated_at")
    list_filter = ("status", "priority", "section", "assigned_team", "created_at")
    search_fields = ("ticket_number", "subject", "created_by__display_name")
    list_select_related = ("assigned_team", "created_by", "assignee")


@admin.register(TicketMessage)
class MessageAdmin(AuditAdmin):
    exclude = ("created_at",)
    readonly_fields = ("jalali_created_at",)
    list_display = ("ticket", "author", "author_kind", "jalali_created_at")
    list_select_related = ("ticket", "author")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_internal=False)


@admin.register(TicketEvent)
class EventAdmin(AuditAdmin):
    exclude = ("created_at",)
    readonly_fields = ("jalali_created_at",)
    list_display = ("ticket", "kind", "actor", "jalali_created_at")
    list_filter = ("kind",)
    list_select_related = ("ticket", "actor")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(is_internal=False)


@admin.register(TicketAttachment)
class AttachmentAdmin(AuditedAdmin, AuditAdmin):
    fields = ("message", "original_name", "content_type", "size_bytes", "jalali_created_at", "download_link")
    readonly_fields = fields
    list_display = ("original_name", "content_type", "size_bytes", "jalali_created_at", "download_link")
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

    @admin.display(description="دانلود")
    def download_link(self, item):
        return format_html('<a href="{}">دانلود</a>', reverse("admin:tickets_attachment_download", args=[item.pk]))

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
class SavedReplyAdmin(JalaliDates, AuditedAdmin, admin.ModelAdmin):
    fields = ("team", "title", "category", "body")
    list_display = ("title", "category", "team", "jalali_updated_at")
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
    fields = ("ticket", "student", "team", "supporter", "cycle", "rating", "comment",
              "feedback_tags", "active", "jalali_created_at", "jalali_updated_at")
    readonly_fields = ("feedback_tags", "jalali_created_at", "jalali_updated_at")

    @admin.display(description="برچسب‌ها")
    def feedback_tags(self, obj):
        from apps.reporting.reports import TAG_LABELS
        return "، ".join(TAG_LABELS.get(key, key) for key in obj.tags)

    list_display = ("ticket", "cycle", "rating", "comment", "team", "supporter", "active")
    list_filter = ("rating", "active", "team")
    search_fields = ("ticket__ticket_number", "comment", "student__display_name")
    list_select_related = ("ticket", "team", "supporter")


@admin.register(MessageRead)
class ReceiptAdmin(AuditAdmin):
    exclude = ("read_at",)
    readonly_fields = ("jalali_read_at",)
    @admin.display(description="پیام", ordering="message_id")
    def message_label(self, obj):
        return obj.message.body[:70]

    list_display = ("message_label", "reader", "jalali_read_at")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(message__is_internal=False)
    list_select_related = ("reader", "message")
