from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.accounts.models import Role
from config.api_errors import RequestError

from .api import TicketObject
from .models import Status, TicketEvent, TicketFeedback
from .workflow import record


TAGS = {
    "FAST_RESPONSE": "پاسخ‌گویی سریع بود", "SLOW_RESPONSE": "پاسخ‌گویی با تأخیر بود",
    "ACCURATE_RESPONSE": "پاسخ دقیق بود", "INCOMPLETE_RESPONSE": "پاسخ ناقص بود",
    "ISSUE_RESOLVED": "مشکل حل شد", "ISSUE_UNRESOLVED": "مشکل حل نشد",
    "COURTEOUS": "برخورد مناسب بود", "MORE_FOLLOWUP": "نیاز به پیگیری بیشتر وجود داشت",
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

    @extend_schema(request=FeedbackInput, responses={201: FeedbackOutput, 200: FeedbackOutput})
    @transaction.atomic
    def put(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        if request.user.pk != ticket.created_by_id or request.user.role != Role.STUDENT:
            raise PermissionDenied()
        if ticket.status != Status.CLOSED:
            raise RequestError(409, "feedback_requires_closed", "Close the ticket before leaving feedback.")
        form = FeedbackInput(data=request.data)
        form.is_valid(raise_exception=True)
        closed = ticket.events.filter(kind=TicketEvent.Kind.CLOSED).last()
        snapshot = closed.data if closed else {}
        team = snapshot.get("team") or {}
        assignee = snapshot.get("assignee") or {}
        feedback, created = ticket.feedback_entries.get_or_create(
            cycle=ticket.handling_cycle,
            defaults={"student": request.user, "team_id": team.get("id", ticket.assigned_team_id),
                      "supporter_id": assignee.get("id", ticket.assignee_id), **form.validated_data},
        )
        if not created:
            for field, value in form.validated_data.items():
                setattr(feedback, field, value)
            feedback.save()
        return Response(self.get_serializer(feedback).data, status=201 if created else 200)


class Reopen(TicketObject, generics.GenericAPIView):
    serializer_class = serializers.Serializer

    @extend_schema(request=None, responses={204: None})
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        ticket = self.ticket(lock=True)
        if request.user.pk != ticket.created_by_id or request.user.role != Role.STUDENT:
            raise PermissionDenied()
        if ticket.status != Status.CLOSED or ticket.handling_cycle >= 3:
            raise RequestError(409, "reopen_unavailable", "This ticket cannot be reopened again.")
        ticket.feedback_entries.filter(active=True).update(active=False, updated_at=timezone.now())
        ticket.handling_cycle += 1
        ticket.status = Status.OPEN
        ticket.closed_at = None
        ticket.save(update_fields=["handling_cycle", "status", "closed_at", "updated_at"])
        record(ticket, request.user, TicketEvent.Kind.REOPENED, {"cycle": ticket.handling_cycle}, notify="team")
        return Response(status=204)
