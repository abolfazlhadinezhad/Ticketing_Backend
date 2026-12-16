from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.directory.api import LabelSerializer, PersonSerializer, RouteInput
from config.pagination import StandardPagination

from . import workflow
from .models import Priority, Status, Ticket, TicketEvent, TicketMessage


class RouteSerializer(serializers.Serializer):
    system = LabelSerializer(source="section.system")
    section = LabelSerializer()
    subsection = LabelSerializer(allow_null=True)


class TicketSummary(serializers.ModelSerializer):
    route = RouteSerializer(source="*")
    created_by = PersonSerializer()
    assigned_team = LabelSerializer()
    assignee = PersonSerializer(allow_null=True)

    class Meta:
        model = Ticket
        fields = (
            "id", "ticket_number", "subject", "priority", "status", "route",
            "created_by", "assigned_team", "assignee", "created_at", "updated_at", "closed_at",
        )


class TicketDetail(TicketSummary):
    allowed_actions = serializers.SerializerMethodField()
    status_options = serializers.SerializerMethodField()
    created_by_me = serializers.SerializerMethodField()

    class Meta(TicketSummary.Meta):
        fields = (*TicketSummary.Meta.fields, "allowed_actions", "status_options", "created_by_me")

    def get_allowed_actions(self, ticket) -> list[str]:
        return workflow.allowed_actions(ticket, self.context["request"].user)

    def get_status_options(self, ticket) -> list[str]:
        return workflow.TRANSITIONS[ticket.status] if "CHANGE_STATUS" in self.get_allowed_actions(ticket) else []

    def get_created_by_me(self, ticket) -> bool:
        return ticket.created_by_id == self.context["request"].user.pk


class MessageOutput(serializers.ModelSerializer):
    author = PersonSerializer()

    class Meta:
        model = TicketMessage
        fields = ("id", "author", "author_kind", "body", "created_at")


class EventOutput(serializers.ModelSerializer):
    actor = PersonSerializer(allow_null=True)

    class Meta:
        model = TicketEvent
        fields = ("id", "actor", "kind", "data", "created_at")


class MessageInput(serializers.Serializer):
    body = serializers.CharField(max_length=10000)


class TicketInput(RouteInput, MessageInput):
    subject = serializers.CharField(max_length=200)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.NORMAL)


class TicketFilter(serializers.Serializer):
    scope = serializers.ChoiceField(choices=["mine", "queue", "team", "individual", "all"], required=False)
    status = serializers.ChoiceField(choices=Status.choices, required=False)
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


class StatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=Status.choices)


class PriorityInput(serializers.Serializer):
    priority = serializers.ChoiceField(choices=Priority.choices)


class AssignmentInput(serializers.Serializer):
    assignee_id = serializers.UUIDField(allow_null=True)


class TransferInput(RouteInput):
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(max_length=500)


def ticket_scope(user):
    return Ticket.objects.visible_to(user).select_related(
        "created_by", "section__system", "subsection", "assigned_team", "assignee",
    )


class TicketList(generics.ListCreateAPIView):
    serializer_class = TicketSummary
    pagination_class = StandardPagination

    @extend_schema(parameters=[TicketFilter])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        user = self.request.user
        params = TicketFilter(data=self.request.query_params.dict())
        params.is_valid(raise_exception=True)
        filters = params.validated_data
        queryset = ticket_scope(user)
        default_scope = {Role.STUDENT: "mine", Role.SUPPORTER: "queue", Role.ADMIN: "all"}[user.role]
        scope = filters.pop("scope", default_scope)
        if scope == "mine":
            queryset = queryset.filter(created_by=user)
        elif scope == "all":
            if user.role != Role.ADMIN or not user.is_staff:
                raise PermissionDenied()
        else:
            if user.role != Role.SUPPORTER:
                raise PermissionDenied()
            queryset = queryset.exclude(created_by=user)
            if scope == "team":
                queryset = queryset.filter(assignee__isnull=True)
            elif scope == "individual":
                queryset = queryset.filter(assignee=user)
        ordering = filters.pop("ordering")
        if query := filters.pop("q", ""):
            queryset = queryset.filter(Q(subject__icontains=query) | Q(ticket_number__icontains=query))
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

    @extend_schema(request=TicketInput, responses={201: TicketDetail})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        data = TicketInput(data=request.data)
        data.is_valid(raise_exception=True)
        ticket = workflow.initial_ticket(request.user, data.validated_data)
        workflow.add_message(ticket, request.user, data.validated_data["body"], initial=True)
        return Response(TicketDetail(ticket, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


class TicketObject:
    def ticket(self, *, lock=False):
        queryset = ticket_scope(self.request.user)
        if lock:
            get_object_or_404(queryset.select_for_update(of=("self",)), pk=self.kwargs["pk"])
            # Recheck access after acquiring the lock, including any concurrent transfer.
        return get_object_or_404(queryset, pk=self.kwargs["pk"])


class Details(TicketObject, generics.RetrieveAPIView):
    serializer_class = TicketDetail

    def get_object(self):
        return self.ticket()


class Messages(TicketObject, generics.ListCreateAPIView):
    serializer_class = MessageOutput
    pagination_class = StandardPagination

    def get_queryset(self):
        return self.ticket().messages.select_related("author")

    @extend_schema(request=MessageInput, responses={201: MessageOutput})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        data = MessageInput(data=request.data)
        data.is_valid(raise_exception=True)
        message = workflow.add_message(ticket, request.user, data.validated_data["body"])
        return Response(self.get_serializer(message).data, status=status.HTTP_201_CREATED)


class History(TicketObject, generics.ListAPIView):
    serializer_class = EventOutput
    pagination_class = StandardPagination

    def get_queryset(self):
        return self.ticket().events.select_related("actor")


class TicketAction(TicketObject, generics.GenericAPIView):
    input_serializer = None
    operation = None
    serializer_class = TicketDetail

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        form = self.input_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        return self.operation(ticket, request.user, form.validated_data)


class ChangeStatus(TicketAction):
    input_serializer = StatusInput

    @extend_schema(request=StatusInput, responses=TicketDetail)
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def operation(self, ticket, user, data):
        workflow.change_status(ticket, user, data["status"])
        return Response(self.get_serializer(ticket).data)


class ChangePriority(TicketAction):
    input_serializer = PriorityInput

    @extend_schema(request=PriorityInput, responses=TicketDetail)
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def operation(self, ticket, user, data):
        workflow.change_priority(ticket, user, data["priority"])
        return Response(self.get_serializer(ticket).data)


class Assign(TicketAction):
    input_serializer = AssignmentInput

    @extend_schema(request=AssignmentInput, responses=TicketDetail)
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def operation(self, ticket, user, data):
        workflow.assign(ticket, user, data["assignee_id"])
        return Response(self.get_serializer(ticket).data)


class Transfer(TicketAction):
    input_serializer = TransferInput

    @extend_schema(request=TransferInput, responses={204: None})
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def operation(self, ticket, user, data):
        workflow.transfer(ticket, user, data)
        return Response(status=status.HTTP_204_NO_CONTENT)
