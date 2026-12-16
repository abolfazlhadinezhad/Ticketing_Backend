from rest_framework import generics, serializers

from apps.accounts.permissions import IsAdministrator
from config.pagination import StandardPagination

from .models import AuditLog


class AuditOutput(serializers.ModelSerializer):
    actor = serializers.CharField(source="actor.display_name", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ("id", "actor", "action", "entity_type", "entity_id", "description", "metadata", "ip_address", "created_at")


class AuditList(generics.ListAPIView):
    permission_classes = [IsAdministrator]
    serializer_class = AuditOutput
    pagination_class = StandardPagination
    queryset = AuditLog.objects.select_related("actor")
