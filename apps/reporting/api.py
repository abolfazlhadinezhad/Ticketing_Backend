from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.response import Response

from apps.accounts.permissions import IsAdministrator
from apps.tickets.feedback import TAGS
from apps.tickets.models import Priority, Status, Ticket, TicketFeedback
from config.pagination import StandardPagination


class Period(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        end = attrs.get("date_to", timezone.localdate())
        start = attrs.get("date_from", end - timedelta(days=29))
        if not 0 <= (end - start).days <= 365:
            raise serializers.ValidationError("Choose a chronological range of at most 366 days.")
        return {"date_from": start, "date_to": end}


class Summary(serializers.Serializer):
    period = Period()
    total = serializers.IntegerField()
    status = serializers.DictField(child=serializers.IntegerField())
    priority = serializers.DictField(child=serializers.IntegerField())
    systems = serializers.ListField(child=serializers.DictField())
    sections = serializers.ListField(child=serializers.DictField())
    teams = serializers.ListField(child=serializers.DictField())
    supporters = serializers.ListField(child=serializers.DictField())
    trends = serializers.ListField(child=serializers.DictField())
    feedback = serializers.DictField()


class Review(serializers.ModelSerializer):
    ticket_number = serializers.CharField(source="ticket.ticket_number")

    class Meta:
        model = TicketFeedback
        fields = ("id", "ticket_number", "rating", "comment", "tags", "cycle", "created_at")


class Analytics:
    permission_classes = [IsAdministrator]

    def period(self):
        period = Period(data=self.request.query_params)
        period.is_valid(raise_exception=True)
        return period.validated_data

    def ranged(self, queryset, period):
        return queryset.filter(created_at__date__range=(period["date_from"], period["date_to"]))


def totals(query, enum, field):
    counts = dict(query.order_by().values_list(field).annotate(total=Count("pk")))
    return {key: counts.get(key, 0) for key in enum.values}


def breakdown(query, identifier, label):
    return [
        {"id": key, "name": name, "count": total}
        for key, name, total in query.exclude(**{identifier + "__isnull": True}).order_by()
        .values_list(identifier, label).annotate(total=Count("pk")).order_by("-total", label, identifier)
    ]


def metrics(tickets, ratings, ticket_id, label, rating_id, rating_label):
    groups = {item["id"]: item for item in breakdown(tickets, ticket_id, label)}
    entries = ratings.order_by().values_list(rating_id, rating_label).annotate(count=Count("pk"), average=Avg("rating"))
    for entry_id, name, quantity, average in entries:
        groups.setdefault(entry_id, {"id": entry_id, "name": name, "count": 0}).update(
            feedback_count=quantity, average_rating=round(average, 2),
        )
    for item in groups.values():
        item.setdefault("feedback_count", 0)
        item.setdefault("average_rating", None)
    return list(groups.values())


class Overview(Analytics, generics.GenericAPIView):
    serializer_class = Summary

    @extend_schema(parameters=[Period], responses=Summary)
    def get(self, request):
        period = self.period()
        tickets = self.ranged(Ticket.objects.all(), period)
        ratings = self.ranged(TicketFeedback.objects.all(), period)
        feedback = ratings.aggregate(
            count=Count("pk"), average=Avg("rating"),
            **{f"star_{star}": Count("pk", filter=Q(rating=star)) for star in range(1, 6)},
            **{key: Count("pk", filter=Q(tags__contains=[key])) for key in TAGS},
        )
        daily = dict(tickets.order_by().annotate(day=TruncDate("created_at")).values_list("day").annotate(total=Count("pk")))
        days = (period["date_to"] - period["date_from"]).days + 1
        trends = [
            {"date": day, "count": daily.get(day, 0)}
            for index in range(days)
            for day in [period["date_from"] + timedelta(days=index)]
        ]
        status = totals(tickets, Status, "status")
        return Response({
            "period": period, "total": sum(status.values()), "status": status, "priority": totals(tickets, Priority, "priority"),
            "systems": breakdown(tickets, "section__system_id", "section__system__name"),
            "sections": breakdown(tickets, "section_id", "section__name"),
            "teams": metrics(tickets, ratings.filter(supporter__isnull=True), "assigned_team_id", "assigned_team__name",
                             "team_id", "team__name"),
            "supporters": metrics(tickets, ratings.filter(supporter__isnull=False), "assignee_id", "assignee__display_name",
                                  "supporter_id", "supporter__display_name"),
            "trends": trends,
            "feedback": {
                "count": feedback["count"], "average_rating": round(feedback["average"], 2) if feedback["average"] else None,
                "distribution": {star: feedback[f"star_{star}"] for star in range(1, 6)},
                "tags": {key: feedback[key] for key in TAGS},
            },
        })


class Reviews(Analytics, generics.ListAPIView):
    serializer_class = Review
    pagination_class = StandardPagination

    @extend_schema(parameters=[Period])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return self.ranged(TicketFeedback.objects.exclude(comment=""), self.period()).select_related("ticket").order_by(
            "-created_at", "-id",
        )
