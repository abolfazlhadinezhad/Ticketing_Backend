from django.contrib import admin
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import FAQCategory, FAQPost, PostState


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
