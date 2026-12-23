from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.response import Response

from apps.tickets.models import Ticket
from config.pagination import StandardPagination

from .models import Notification


class NotificationOutput(serializers.ModelSerializer):
    link = serializers.SerializerMethodField()
    body = serializers.CharField(source="title", read_only=True)
    subject = serializers.CharField(source="event.ticket.subject", read_only=True)

    class Meta:
        model = Notification
        fields = ("id", "kind", "title", "body", "subject", "link", "created_at", "read_at")

    def get_link(self, notification) -> str:
        return f"/app/tickets/{notification.event.ticket_id}"


class UnreadOutput(serializers.Serializer):
    unread_count = serializers.IntegerField()


def own_notifications(user):
    return Notification.objects.filter(
        recipient=user, event__is_internal=False, event__ticket__in=Ticket.objects.visible_to(user),
    )


class Notifications(generics.ListAPIView):
    serializer_class = NotificationOutput
    pagination_class = StandardPagination

    @extend_schema(parameters=[OpenApiParameter("unread", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        result = own_notifications(self.request.user).select_related("event__ticket").order_by("-created_at", "id")
        unread = self.request.query_params.get("unread")
        if unread is not None:
            result = result.filter(read_at__isnull=serializers.BooleanField().run_validation(unread))
        return result


class UnreadCount(generics.GenericAPIView):
    serializer_class = UnreadOutput

    def get(self, request):
        return Response({"unread_count": own_notifications(request.user).filter(read_at__isnull=True).count()})


class TicketOpened(generics.GenericAPIView):
    serializer_class = serializers.Serializer

    @extend_schema(request=None, responses={204: None})
    def post(self, request, pk):
        ticket = get_object_or_404(Ticket.objects.visible_to(request.user), pk=pk)
        own_notifications(request.user).filter(
            event__ticket=ticket, read_at__isnull=True,
        ).update(read_at=timezone.now())
        return Response(status=204)
