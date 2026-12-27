from django.apps import apps
from django.contrib import admin
from django.contrib.admin.models import LogEntry
from django_daisy.logentry_admin import LogentryAdmin

from config.jalali import JalaliDates, date_column
from .models import AuditLog


ACTIONS = {
    "CREATE": "ایجاد", "UPDATE": "ویرایش", "DELETE": "حذف", "FAQ_PUBLISH": "انتشار",
    "FAQ_HIDE": "پنهان‌سازی", "FAQ_APPROVE": "تأیید", "FAQ_REJECT": "رد",
    "ChangePriority": "تغییر اولویت", "ChangeStatus": "تغییر وضعیت", "Assign": "تخصیص",
    "Transfer": "انتقال", "Messages": "پاسخ به تیکت",
}


def entity_name(value):
    try:
        return apps.get_model(value)._meta.verbose_name
    except (LookupError, ValueError):
        return value


class ActionFilter(admin.SimpleListFilter):
    title = "عملیات"
    parameter_name = "action"

    def lookups(self, request, model_admin):
        values = model_admin.get_queryset(request).order_by().values_list(self.parameter_name, flat=True).distinct()
        return [(value, self.label(value)) for value in values]

    def label(self, value):
        return ACTIONS.get(value, value)

    def queryset(self, request, queryset):
        return queryset.filter(**{self.parameter_name: self.value()}) if self.value() else queryset


class EntityFilter(ActionFilter):
    title = "نوع رکورد"
    parameter_name = "entity_type"
    label = staticmethod(entity_name)



@admin.register(AuditLog)
class AuditLogAdmin(JalaliDates, admin.ModelAdmin):
    list_display = ("jalali_created_at", "actor", "operation", "entity", "entity_id")
    fields = (*list_display, "metadata", "ip_address")
    readonly_fields = ("operation", "entity", "jalali_created_at")
    list_filter = (ActionFilter, EntityFilter, "created_at")

    @admin.display(description="عملیات", ordering="action")
    def operation(self, obj):
        return ACTIONS.get(obj.action, obj.action)

    @admin.display(description="نوع رکورد", ordering="entity_type")
    def entity(self, obj):
        return entity_name(obj.entity_type)

    search_fields = ("entity_id", "actor__display_name")
    list_select_related = ("actor",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.unregister(LogEntry)


@admin.register(LogEntry)
class HistoryAdmin(LogentryAdmin):
    list_display = ("content_type", "_action", "jalali_action_time", "user")
    search_fields = ("user__login_name", "user__display_name")
    exclude = ("action_time",)
    readonly_fields = ("jalali_action_time",)
    jalali_action_time = date_column("action_time", "زمان عملیات")
