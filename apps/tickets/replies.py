from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Role
from apps.directory.routing import active_memberships
from config.pagination import StandardPagination

from .models import SavedReply, Ticket


class ReplySerializer(serializers.ModelSerializer):
    team_name = serializers.CharField(source="team.name", read_only=True, default=None)
    is_personal = serializers.SerializerMethodField()

    class Meta:
        model = SavedReply
        fields = ("id", "title", "category", "body", "team", "team_name", "is_personal", "updated_at")

    def get_is_personal(self, reply) -> bool:
        return bool(reply.owner_id)

    def validate(self, attrs):
        request = self.context["request"]
        if request.user.role == Role.SUPPORTER:
            if attrs.get("team") or (self.instance and self.instance.team_id):
                raise PermissionDenied("Team replies are managed by administrators.")
            attrs["owner"] = request.user
        elif request.user.role == Role.ADMIN and request.user.is_staff:
            if not attrs.get("team", getattr(self.instance, "team", None)):
                raise serializers.ValidationError({"team": "An administrator must choose a team."})
            attrs["owner"] = None
        else:
            raise PermissionDenied()
        return attrs


class SavedReplies:
    serializer_class = ReplySerializer

    def get_queryset(self):
        user = self.request.user
        base = SavedReply.objects.select_related("team")
        if user.role == Role.ADMIN and user.is_staff:
            return base.filter(team__isnull=False)
        if user.role != Role.SUPPORTER:
            raise PermissionDenied()
        if self.request.method in {"PATCH", "PUT", "DELETE"}:
            return base.filter(owner=user)
        teams = active_memberships().filter(supporter=user).values("team_id")
        return base.filter(Q(owner=user) | Q(team_id__in=teams))


class ReplyList(SavedReplies, generics.ListCreateAPIView):
    pagination_class = StandardPagination

    @extend_schema(parameters=[
        OpenApiParameter("q", str), OpenApiParameter("category", str), OpenApiParameter("ticket_id", str),
    ])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        result = super().get_queryset()
        params = self.request.query_params
        if raw_id := params.get("ticket_id"):
            pk = serializers.UUIDField().run_validation(raw_id)
            ticket = get_object_or_404(Ticket.objects.visible_to(self.request.user), pk=pk)
            result = result.filter(Q(owner=self.request.user) | Q(team_id=ticket.assigned_team_id))
        if query := params.get("q", "").strip()[:150]:
            result = result.filter(Q(title__icontains=query) | Q(body__icontains=query))
        if category := params.get("category", "").strip()[:80]:
            result = result.filter(category__iexact=category)
        return result


class ReplyDetail(SavedReplies, generics.RetrieveUpdateDestroyAPIView):
    pass
