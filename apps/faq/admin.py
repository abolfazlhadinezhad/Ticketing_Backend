from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from rest_framework.exceptions import NotFound

from apps.attachments.downloads import private_file
from apps.audit.service import AuditedAdmin

from config.jalali import JalaliDates
from .models import FAQAnswer, FAQAttachment, FAQCategory, FAQPost, PostState


@admin.register(FAQCategory)
class FAQCategoryAdmin(AuditedAdmin, admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(FAQPost)
class FAQPostAdmin(JalaliDates, AuditedAdmin, admin.ModelAdmin):
    list_display = ("question", "category", "state", "is_featured", "jalali_published_at")
    list_filter = ("state", "category", "is_featured")
    search_fields = ("question", "body")
    prepopulated_fields = {"slug": ("question",)}
    readonly_fields = ("jalali_created_at", "jalali_updated_at", "jalali_published_at")
    actions = ("publish", "unpublish")

    @admin.action(description="انتشار پرسش‌های انتخاب‌شده", permissions=["change"])
    def publish(self, request, queryset):
        self.audit_queryset(request, "FAQ_PUBLISH", queryset)
        now = timezone.now()
        queryset.update(state=PostState.PUBLISHED, published_at=Coalesce("published_at", now), updated_at=now)

    @admin.action(description="لغو انتشار پرسش‌های انتخاب‌شده", permissions=["change"])
    def unpublish(self, request, queryset):
        self.audit_queryset(request, "FAQ_HIDE", queryset)
        queryset.update(state=PostState.HIDDEN, updated_at=timezone.now())


class FAQAttachmentInline(admin.TabularInline):
    model = FAQAttachment
    fields = ("file_link", "mime_type", "size")
    readonly_fields = fields
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="دانلود")
    def file_link(self, obj):
        return format_html('<a href="{}">{}</a>', reverse("admin:faq_attachment_download", args=[obj.pk]), obj.file_name)


@admin.register(FAQAnswer)
class FAQAnswerAdmin(JalaliDates, AuditedAdmin, admin.ModelAdmin):
    list_display = ("post", "author_display_name", "author_kind", "moderation_status", "jalali_created_at")
    list_filter = ("moderation_status", "author_kind")
    list_select_related = ("post",)
    search_fields = ("post__question", "author_display_name", "body")
    readonly_fields = ("post", "author", "author_display_name", "author_kind", "is_official", "jalali_created_at", "jalali_updated_at")
    actions = ("approve", "reject", "hide")
    inlines = [FAQAttachmentInline]

    def has_add_permission(self, request):
        return False

    def get_urls(self):
        return [
            path("files/<uuid:pk>/", self.admin_site.admin_view(self.download), name="faq_attachment_download"),
            *super().get_urls(),
        ]

    def download(self, request, pk):
        if not request.user.has_perm("faq.view_faqattachment"):
            raise PermissionDenied
        item = get_object_or_404(FAQAttachment, pk=pk)
        try:
            return private_file(item.file, item.file_name, item.mime_type, attachment=True)
        except NotFound as exc:
            raise Http404 from exc

    @admin.action(description="تأیید پاسخ‌های انتخاب‌شده", permissions=["change"])
    def approve(self, request, queryset):
        self.audit_queryset(request, "FAQ_APPROVE", queryset)
        queryset.update(moderation_status=FAQAnswer.Status.APPROVED, updated_at=timezone.now())

    @admin.action(description="رد پاسخ‌های انتخاب‌شده", permissions=["change"])
    def reject(self, request, queryset):
        self.audit_queryset(request, "FAQ_REJECT", queryset)
        queryset.update(moderation_status=FAQAnswer.Status.REJECTED, updated_at=timezone.now())

    @admin.action(description="پنهان کردن پاسخ‌های انتخاب‌شده", permissions=["change"])
    def hide(self, request, queryset):
        self.audit_queryset(request, "FAQ_HIDE", queryset)
        queryset.update(moderation_status=FAQAnswer.Status.HIDDEN, updated_at=timezone.now())
