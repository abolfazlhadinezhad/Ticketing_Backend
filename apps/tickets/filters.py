from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.accounts.identifiers import normalize_identifier
from apps.accounts.models import Role

from .models import MessageRead, Priority, Status, TicketMessage


class TicketFilter(serializers.Serializer):
    scope = serializers.ChoiceField(choices=["mine", "queue", "team", "individual", "all"], required=False)
    status = serializers.ChoiceField(choices=Status.choices, required=False)
    closed = serializers.BooleanField(required=False)
    unread = serializers.BooleanField(required=False)
    awaiting_support = serializers.BooleanField(required=False)
    priority = serializers.ChoiceField(choices=Priority.choices, required=False)
    system_id = serializers.UUIDField(required=False)
    section_id = serializers.UUIDField(required=False)
    subsection_id = serializers.UUIDField(required=False)
    team_id = serializers.UUIDField(required=False)
    assignee_id = serializers.UUIDField(required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    q = serializers.CharField(required=False, max_length=200, allow_blank=True)
    ordering = serializers.ChoiceField(
        choices=["updated_at", "-updated_at", "created_at", "-created_at", "-priority", "priority"],
        default="-updated_at",
    )

    def validate(self, attrs):
        if "date_from" in attrs and "date_to" in attrs and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "End date must be on or after start date."})
        return attrs


def in_scope(queryset, user, scope):
    if scope == "mine":
        return queryset.filter(created_by=user)
    if scope == "all":
        if user.role != Role.ADMIN or not user.is_staff:
            raise PermissionDenied()
        return queryset
    if user.role != Role.SUPPORTER:
        raise PermissionDenied()

    queue = queryset.exclude(created_by=user)
    if scope == "team":
        return queue.filter(assignee__isnull=True)
    if scope == "individual":
        return queue.filter(assignee=user)
    return queue


def filter_tickets(queryset, user, params):
    """Narrow a queryset already restricted to tickets visible to the viewer."""
    filters = params.copy()
    default_scope = {Role.STUDENT: "mine", Role.SUPPORTER: "queue", Role.ADMIN: "all"}[user.role]
    queryset = in_scope(queryset, user, filters.pop("scope", default_scope))
    ordering = filters.pop("ordering")
    if (unread := filters.pop("unread", None)) is not None:
        messages = TicketMessage.objects.filter(ticket_id=OuterRef("pk"), is_internal=False).exclude(author=user).exclude(
            pk__in=MessageRead.objects.filter(reader=user).values("message_id"),
        )
        lookup = Exists(messages)
        queryset = queryset.filter(lookup if unread else ~lookup)
    if filters.pop("awaiting_support", False):
        queryset = queryset.filter(status__in=[Status.OPEN, Status.IN_PROGRESS])
    closed = filters.pop("closed", None)
    if closed is not None:
        queryset = queryset.filter(status=Status.CLOSED) if closed else queryset.exclude(status=Status.CLOSED)
    if query := filters.pop("q", ""):
        queryset = queryset.filter(Q(subject__icontains=query) | Q(ticket_number__icontains=normalize_identifier(query)))

    mappings = {
        "system_id": "section__system_id", "team_id": "assigned_team_id",
        "date_from": "created_at__date__gte", "date_to": "created_at__date__lte",
    }
    queryset = queryset.filter(**{mappings.get(key, key): value for key, value in filters.items()})
    if ordering in {"priority", "-priority"}:
        queryset = queryset.annotate(priority_rank=Case(
            *[When(priority=value, then=Value(index)) for index, value in enumerate(Priority.values)],
            output_field=IntegerField(),
        ))
        return queryset.order_by(ordering.replace("priority", "priority_rank"), "-updated_at", "id")
    return queryset.order_by(ordering, "id")
