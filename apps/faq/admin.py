from django.contrib import admin
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import FAQAnswer, FAQCategory, FAQPost, PostState


@admin.register(FAQCategory)
class FAQCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(FAQPost)
class FAQPostAdmin(admin.ModelAdmin):
    list_display = ("question", "category", "state", "is_featured", "published_at")
    list_filter = ("state", "category", "is_featured")
    search_fields = ("question", "body")
    prepopulated_fields = {"slug": ("question",)}
    readonly_fields = ("created_at", "updated_at", "published_at")
    actions = ("publish", "unpublish")

    @admin.action(description="Publish selected questions", permissions=["change"])
    def publish(self, request, queryset):
        now = timezone.now()
        queryset.update(state=PostState.PUBLISHED, published_at=Coalesce("published_at", now), updated_at=now)

    @admin.action(description="Unpublish selected questions", permissions=["change"])
    def unpublish(self, request, queryset):
        queryset.update(state=PostState.HIDDEN, updated_at=timezone.now())


@admin.register(FAQAnswer)
class FAQAnswerAdmin(admin.ModelAdmin):
    list_display = ("post", "author_display_name", "author_kind", "moderation_status", "created_at")
    list_filter = ("moderation_status", "author_kind")
    list_select_related = ("post",)
    search_fields = ("post__question", "author_display_name", "body")
    readonly_fields = ("post", "author", "author_display_name", "author_kind", "is_official", "created_at", "updated_at")
    actions = ("approve", "reject", "hide")

    def has_add_permission(self, request):
        return False

    @admin.action(description="Approve selected answers", permissions=["change"])
    def approve(self, request, queryset):
        queryset.update(moderation_status=FAQAnswer.Status.APPROVED, updated_at=timezone.now())

    @admin.action(description="Reject selected answers", permissions=["change"])
    def reject(self, request, queryset):
        queryset.update(moderation_status=FAQAnswer.Status.REJECTED, updated_at=timezone.now())

    @admin.action(description="Hide selected answers", permissions=["change"])
    def hide(self, request, queryset):
        queryset.update(moderation_status=FAQAnswer.Status.HIDDEN, updated_at=timezone.now())
