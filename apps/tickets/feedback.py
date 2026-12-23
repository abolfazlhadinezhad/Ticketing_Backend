from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import Role
from config.api_errors import RequestError

from .api import TicketObject
from .models import Status, TicketFeedback
from .workflow import feedback_closure


TAGS = {
    "FAST_RESPONSE": "Fast response", "SLOW_RESPONSE": "Slow response",
    "ACCURATE_RESPONSE": "Accurate response", "INCOMPLETE_RESPONSE": "Incomplete response",
    "ISSUE_RESOLVED": "Issue resolved", "ISSUE_UNRESOLVED": "Issue unresolved",
    "COURTEOUS": "Courteous service", "MORE_FOLLOWUP": "More follow-up needed",
}


class FeedbackInput(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=2000, allow_blank=True, default="")
    tags = serializers.ListField(child=serializers.ChoiceField(choices=list(TAGS.items())), max_length=len(TAGS), default=list)

    def validate_tags(self, tags):
        if len(set(tags)) != len(tags):
            raise serializers.ValidationError("Feedback options must be unique.")
        return tags


class FeedbackOutput(serializers.ModelSerializer):
    class Meta:
        model = TicketFeedback
        fields = ("cycle", "rating", "comment", "tags", "active", "created_at", "updated_at")


class Feedback(TicketObject, generics.GenericAPIView):
    serializer_class = FeedbackOutput

    @extend_schema(responses=FeedbackOutput(many=True))
    def get(self, request, *args, **kwargs):
        ticket = self.ticket()
        if request.user.pk != ticket.created_by_id and request.user.role != Role.ADMIN:
            raise PermissionDenied()
        return Response(self.get_serializer(ticket.feedback_entries.all(), many=True).data)

    @extend_schema(request=FeedbackInput, responses={201: FeedbackOutput, 409: None})
    @transaction.atomic
    def put(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        if request.user.pk != ticket.created_by_id or request.user.role != Role.STUDENT:
            raise PermissionDenied()
        if ticket.status != Status.CLOSED:
            raise RequestError(409, "feedback_requires_closed", "Close the ticket before leaving feedback.")
        # The ticket row stays locked across the check and insert, including legacy cycles.
        if ticket.feedback_entries.exists():
            raise RequestError(409, "feedback_already_submitted", "Feedback has already been submitted.")
        closed = feedback_closure(ticket)
        if closed is None:
            raise PermissionDenied()
        form = FeedbackInput(data=request.data)
        form.is_valid(raise_exception=True)
        team = closed.data.get("team") or {}
        assignee = closed.data.get("assignee") or {}
        feedback = ticket.feedback_entries.create(
            cycle=ticket.handling_cycle, student=request.user,
            team_id=team.get("id", ticket.assigned_team_id),
            supporter_id=assignee.get("id", ticket.assignee_id),
            **form.validated_data,
        )
        return Response(self.get_serializer(feedback).data, status=201)


class Reopen(TicketObject, generics.GenericAPIView):
    serializer_class = serializers.Serializer

    @extend_schema(request=None, responses={409: None})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        if request.user.pk != ticket.created_by_id or request.user.role != Role.STUDENT:
            raise PermissionDenied()
        raise RequestError(409, "reopen_unavailable", "Closed tickets cannot be reopened.")
