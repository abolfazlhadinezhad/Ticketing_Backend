from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Case, Count, Exists, IntegerField, Min, OuterRef, Q, Value, When
from django.shortcuts import get_object_or_404
from django.urls import reverse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.audit.service import log_operation
from apps.directory.api import LabelSerializer, PersonSerializer, RouteInput
from apps.directory.routing import active_memberships
from apps.faq.downloads import private_file
from config.api_errors import ErrorSerializer
from config.pagination import StandardPagination

from . import workflow
from .files import FILE_LIMITS, FILE_TYPES, MAX_FILES, save_attachments, ticket_transaction, validate_attachments
from .models import MessageRead, Priority, Status, Ticket, TicketAttachment, TicketEvent, TicketMessage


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
        fields = (*TicketSummary.Meta.fields, "allowed_actions", "status_options", "created_by_me", "handling_cycle")

    def get_allowed_actions(self, ticket) -> list[str]:
        return workflow.allowed_actions(ticket, self.context["request"].user)

    def get_status_options(self, ticket) -> list[str]:
        return workflow.TRANSITIONS[ticket.status] if "CHANGE_STATUS" in self.get_allowed_actions(ticket) else []

    def get_created_by_me(self, ticket) -> bool:
        return ticket.created_by_id == self.context["request"].user.pk


class AttachmentOutput(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = TicketAttachment
        fields = ("id", "original_name", "content_type", "size_bytes", "download_url")

    def get_download_url(self, item) -> str:
        return reverse("ticket-download", args=[item.message.ticket_id, item.pk])


class MessageOutput(serializers.ModelSerializer):
    author = PersonSerializer()
    attachments = AttachmentOutput(many=True)
    read_at = serializers.SerializerMethodField()

    class Meta:
        model = TicketMessage
        fields = ("id", "author", "author_kind", "is_internal", "body", "attachments", "created_at", "read_at")

    def get_read_at(self, message) -> str | None:
        if self.context["request"].user.pk == message.author_id:
            value = getattr(message, "recipient_read_at", None)
            return serializers.DateTimeField().to_representation(value) if value else None
        return None


class EventOutput(serializers.ModelSerializer):
    actor = PersonSerializer(allow_null=True)

    class Meta:
        model = TicketEvent
        fields = ("id", "actor", "kind", "is_internal", "data", "created_at")


class MessageInput(serializers.Serializer):
    body = serializers.CharField(max_length=10000)
    attachments = serializers.ListField(child=serializers.FileField(), required=False)

    def validate_attachments(self, uploads):
        return validate_attachments(uploads)


class TicketInput(RouteInput, MessageInput):
    subject = serializers.CharField(max_length=200)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.NORMAL)


class ReplyInput(MessageInput):
    is_internal = serializers.BooleanField(required=False, default=False)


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


def multipart_schema(serialized_input):
    # Keep JSON and multipart on the same contract. Multipart file fields repeat by name.
    multipart = {
        "type": "object",
        "properties": {
            "body": {"type": "string", "maxLength": 10000},
            "attachments": {"type": "array", "items": {"type": "string", "format": "binary"}},
        },
        "required": ["body"],
    }
    if serialized_input is TicketInput:
        for field in ("system_id", "section_id", "subsection_id", "assignee_id"):
            multipart["properties"][field] = {"type": "string", "format": "uuid"}
        multipart["properties"].update(
            subject={"type": "string", "maxLength": 200}, priority={"type": "string", "enum": Priority.values},
        )
        multipart["required"].extend(["system_id", "section_id", "subject"])
    if serialized_input is ReplyInput:
        multipart["properties"]["is_internal"] = {"type": "boolean", "default": False}
    return {"application/json": serialized_input, "multipart/form-data": multipart}


class TicketList(generics.ListCreateAPIView):
    serializer_class = TicketSummary
    pagination_class = StandardPagination
    parser_classes = [JSONParser, MultiPartParser]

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
        if (unread := filters.pop("unread", None)) is not None:
            messages = TicketMessage.objects.filter(ticket_id=OuterRef("pk")).exclude(author=user).exclude(
                pk__in=MessageRead.objects.filter(reader=user).values("message_id"),
            )
            if user.role != Role.ADMIN:
                messages = messages.filter(is_internal=False) if user.role == Role.STUDENT else messages.filter(
                    Q(is_internal=False) | ~Q(ticket__created_by=user),
                )
            lookup = Exists(messages)
            queryset = queryset.filter(lookup if unread else ~lookup)
        if filters.pop("awaiting_support", False):
            queryset = queryset.filter(status__in=[Status.OPEN, Status.IN_PROGRESS])
        closed = filters.pop("closed", None)
        if closed is not None:
            queryset = queryset.filter(status=Status.CLOSED) if closed else queryset.exclude(status=Status.CLOSED)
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

    @extend_schema(request=multipart_schema(TicketInput), responses={201: TicketDetail})
    def post(self, request, *args, **kwargs):
        if request.user.role not in {Role.STUDENT, Role.SUPPORTER}:
            raise PermissionDenied()
        data = TicketInput(data=request.data)
        data.is_valid(raise_exception=True)
        with ticket_transaction() as stored:
            ticket = workflow.initial_ticket(request.user, data.validated_data)
            message = workflow.add_message(ticket, request.user, data.validated_data["body"], initial=True)
            save_attachments(message, data.validated_data.get("attachments", []), stored)
        return Response(TicketDetail(ticket, context=self.get_serializer_context()).data, status=status.HTTP_201_CREATED)


class TicketObject:
    def ticket(self, *, lock=False):
        queryset = ticket_scope(self.request.user)
        if lock:
            get_object_or_404(queryset.select_for_update(of=("self",)), pk=self.kwargs["pk"])
            # Recheck access after acquiring the lock, including any concurrent transfer.
        return get_object_or_404(queryset, pk=self.kwargs["pk"])

    def visible_messages(self, ticket):
        messages = ticket.messages.all()
        if not workflow.can_view_internal(ticket, self.request.user):
            messages = messages.filter(is_internal=False)
        return messages


class Details(TicketObject, generics.RetrieveAPIView):
    serializer_class = TicketDetail

    def get_object(self):
        return self.ticket()


class Messages(TicketObject, generics.ListCreateAPIView):
    serializer_class = MessageOutput
    pagination_class = StandardPagination
    parser_classes = [JSONParser, MultiPartParser]

    def get_queryset(self):
        ticket = self.ticket()
        owner_reply = Q(author_kind=TicketMessage.Kind.OWNER, reads__reader__role=Role.SUPPORTER)
        support_reply = ~Q(author_kind=TicketMessage.Kind.OWNER) & Q(reads__reader_id=ticket.created_by_id)
        return self.visible_messages(ticket).annotate(
            recipient_read_at=Min("reads__read_at", filter=Q(is_internal=True) | owner_reply | support_reply),
        ).select_related("author").prefetch_related("attachments").order_by("created_at", "id")

    @extend_schema(request=multipart_schema(ReplyInput), responses={201: MessageOutput})
    def post(self, request, *args, **kwargs):
        ticket = self.ticket()
        workflow.require_action(ticket, request.user, "REPLY")
        data = ReplyInput(data=request.data)
        # Check note privileges before validating or reading attached files.
        if not workflow.can_view_internal(ticket, request.user):
            internal = serializers.BooleanField().run_validation(request.data.get("is_internal", False))
            if internal:
                raise PermissionDenied()
        data.is_valid(raise_exception=True)
        with ticket_transaction() as stored:
            ticket = self.ticket(lock=True)
            message = workflow.add_message(
                ticket, request.user, data.validated_data["body"], internal=data.validated_data["is_internal"],
            )
            save_attachments(message, data.validated_data.get("attachments", []), stored)
        return Response(self.get_serializer(message).data, status=status.HTTP_201_CREATED)


class ReadInput(serializers.Serializer):
    message_ids = serializers.ListField(child=serializers.UUIDField(), max_length=100)


class MessageReads(TicketObject, generics.GenericAPIView):
    serializer_class = ReadInput

    @extend_schema(request=ReadInput, responses={204: None})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        visible = self.visible_messages(ticket).filter(pk__in=data.validated_data["message_ids"]).exclude(
            author=request.user,
        ).values_list("pk", flat=True)
        MessageRead.objects.bulk_create(
            [MessageRead(message_id=pk, reader=request.user) for pk in visible], ignore_conflicts=True,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class History(TicketObject, generics.ListAPIView):
    serializer_class = EventOutput
    pagination_class = StandardPagination

    def get_queryset(self):
        ticket = self.ticket()
        events = ticket.events.select_related("actor")
        return events if workflow.can_view_internal(ticket, self.request.user) else events.filter(is_internal=False)


class UploadOptionsSerializer(serializers.Serializer):
    max_files = serializers.IntegerField()
    limits = serializers.DictField(child=serializers.IntegerField())


class UploadOptions(generics.GenericAPIView):
    serializer_class = UploadOptionsSerializer

    def get(self, request):
        return Response({"max_files": MAX_FILES, "limits": FILE_LIMITS})


class TicketOverviewSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    closed = serializers.IntegerField()
    urgent = serializers.IntegerField()
    new = serializers.IntegerField()
    waiting = serializers.IntegerField()


class Overview(generics.GenericAPIView):
    serializer_class = TicketOverviewSerializer

    def get(self, request):
        queryset = Ticket.objects.visible_to(request.user)
        if request.user.role == Role.SUPPORTER:
            queryset = queryset.exclude(created_by=request.user)
        return Response(queryset.aggregate(
            total=Count("pk"),
            open=Count("pk", filter=~Q(status=Status.CLOSED)),
            closed=Count("pk", filter=Q(status=Status.CLOSED)),
            urgent=Count("pk", filter=Q(priority=Priority.URGENT) & ~Q(status=Status.CLOSED)),
            new=Count("pk", filter=Q(status=Status.OPEN)),
            waiting=Count("pk", filter=Q(status=Status.WAITING_FOR_STUDENT)),
        ))


class FilterOptionsSerializer(serializers.Serializer):
    system_id = LabelSerializer(many=True)
    section_id = LabelSerializer(many=True)
    subsection_id = LabelSerializer(many=True)
    team_id = LabelSerializer(many=True)
    assignee_id = LabelSerializer(many=True)


class FilterOptions(generics.GenericAPIView):
    serializer_class = FilterOptionsSerializer

    def get(self, request):
        queryset = Ticket.objects.visible_to(request.user)
        lookups = {
            "system_id": ("section__system_id", "section__system__name"),
            "section_id": ("section_id", "section__name"),
            "subsection_id": ("subsection_id", "subsection__name"),
            "team_id": ("assigned_team_id", "assigned_team__name"),
            "assignee_id": ("assignee_id", "assignee__display_name"),
        }
        return Response({
            key: [{"id": item, "name": label} for item, label in queryset.exclude(**{pk + "__isnull": True})
                  .order_by(name, pk).values_list(pk, name).distinct()]
            for key, (pk, name) in lookups.items()
        })


class AvailableAssignees(TicketObject, generics.ListAPIView):
    serializer_class = PersonSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        ticket = self.ticket()
        workflow.require_action(ticket, self.request.user, "ASSIGN")
        return get_user_model().objects.filter(
            pk__in=active_memberships().filter(team_id=ticket.assigned_team_id).values("supporter_id"),
        ).order_by("display_name", "id")


class Download(TicketObject, generics.GenericAPIView):
    serializer_class = AttachmentOutput

    @extend_schema(responses={
        **{(200, value): OpenApiTypes.BINARY for value in sorted(set(FILE_TYPES.values()))},
        404: ErrorSerializer,
    })
    def get(self, request, *args, **kwargs):
        item = get_object_or_404(
            TicketAttachment, pk=self.kwargs["attachment"], message__in=self.visible_messages(self.ticket()),
        )
        return private_file(item.file, item.original_name, item.content_type, attachment=True)


class TicketAction(TicketObject, generics.GenericAPIView):
    input_serializer = None
    operation = None
    serializer_class = TicketDetail

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        form = self.input_serializer(data=request.data)
        form.is_valid(raise_exception=True)
        response = self.operation(ticket, request.user, form.validated_data)
        if request.user.role == Role.ADMIN:
            log_operation(request, self.__class__.__name__, ticket)
        return response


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
