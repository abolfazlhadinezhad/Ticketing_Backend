from django.contrib import admin
from django.utils import timezone

from apps.audit.service import AuditedAdmin

from .models import Section, Subsection, SupportAssignment, SupportTeam, TeamMembership, UniversitySystem


class RetainedAdmin(AuditedAdmin, admin.ModelAdmin):
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UniversitySystem, Section, Subsection)
class CatalogAdmin(RetainedAdmin):
    list_display = ("name", "display_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}

    def get_readonly_fields(self, request, obj=None):
        if obj:
            if isinstance(obj, Section):
                return ("system",)
            if isinstance(obj, Subsection):
                return ("section",)
        return ()


@admin.register(SupportTeam)
class SupportTeamAdmin(RetainedAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(TeamMembership)
class TeamMembershipAdmin(RetainedAdmin):
    list_display = ("team", "supporter", "is_active", "joined_at")
    list_filter = ("team", "is_active")
    search_fields = ("team__name", "supporter__display_name")
    autocomplete_fields = ("team",)

    def get_readonly_fields(self, request, obj=None):
        return ("team", "supporter") if obj else ()


@admin.register(SupportAssignment)
class SupportAssignmentAdmin(RetainedAdmin):
    list_display = ("team", "section", "subsection", "dispatch_order", "started_at", "ended_at")
    list_filter = ("team", "ended_at")
    autocomplete_fields = ("team", "section", "subsection")
    actions = ("end_assignments",)

    def get_readonly_fields(self, request, obj=None):
        return ("team", "section", "subsection", "dispatch_order", "started_at", "ended_at") if obj else ()

    @admin.action(description="End selected routing assignments", permissions=["change"])
    def end_assignments(self, request, queryset):
        for assignment in queryset.filter(ended_at__isnull=True):
            assignment.ended_at = timezone.now()
            assignment.save(update_fields=["ended_at"])
            self.log_change(request, assignment, "Ended routing assignment.")
