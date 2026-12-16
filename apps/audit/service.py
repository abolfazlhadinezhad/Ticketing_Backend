from ipaddress import ip_address

from django.conf import settings
from django.db import transaction

from .models import AuditLog


def entry(request, action, entity_type, entity_id, metadata=None):
    raw_ip = request.META.get("REMOTE_ADDR")
    if settings.TRUST_PROXY:
        raw_ip = request.META.get("HTTP_X_REAL_IP", raw_ip)
    try:
        address = str(ip_address(raw_ip)) if raw_ip else None
    except ValueError:
        address = None
    return AuditLog(
        actor=request.user, action=action, entity_type=entity_type, entity_id=str(entity_id),
        description=f"{action}: {entity_type}", metadata=metadata or {}, ip_address=address,
    )


def log_operation(request, action, obj, metadata=None):
    item = entry(request, action, obj._meta.label_lower, obj.pk, metadata)
    item.save()


class AuditedAdmin:
    def changelist_view(self, request, extra_context=None):
        if request.method == "POST":
            with transaction.atomic():
                return super().changelist_view(request, extra_context)
        return super().changelist_view(request, extra_context)

    def log_addition(self, request, obj, message):
        log_operation(request, "CREATE", obj)
        return super().log_addition(request, obj, message)

    def log_change(self, request, obj, message):
        metadata = {}
        if obj._meta.label_lower == "accounts.user":
            metadata = {"active": obj.is_active, "role": obj.role}
        elif obj._meta.label_lower == "directory.teammembership":
            metadata = {"active": obj.is_active}
        log_operation(request, "UPDATE", obj, metadata)
        return super().log_change(request, obj, message)

    def log_deletions(self, request, queryset):
        AuditLog.objects.bulk_create(
            entry(request, "DELETE", self.model._meta.label_lower, obj.pk) for obj in queryset
        )
        return super().log_deletions(request, queryset)

    def audit_queryset(self, request, action, queryset):
        entries = (
            entry(request, action, queryset.model._meta.label_lower, pk)
            for pk in queryset.values_list("pk", flat=True).iterator()
        )
        AuditLog.objects.bulk_create(entries)
