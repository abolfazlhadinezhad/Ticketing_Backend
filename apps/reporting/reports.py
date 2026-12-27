from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django import forms

from config.jalali import JalaliDateField, calendar_years
from apps.tickets.models import Priority, Status, Ticket, TicketFeedback


TAG_LABELS = {
    "FAST_RESPONSE": "پاسخ سریع", "SLOW_RESPONSE": "پاسخ دیرهنگام",
    "ACCURATE_RESPONSE": "پاسخ دقیق", "INCOMPLETE_RESPONSE": "پاسخ ناقص",
    "ISSUE_RESOLVED": "رفع مشکل", "ISSUE_UNRESOLVED": "رفع نشدن مشکل",
    "COURTEOUS": "برخورد محترمانه", "MORE_FOLLOWUP": "نیاز به پیگیری بیشتر",
}


class Period(forms.Form):
    date_from = JalaliDateField(label="از تاریخ شمسی")
    date_to = JalaliDateField(label="تا تاریخ شمسی")

    def years(self):
        return calendar_years()

    def clean(self):
        data = super().clean()
        if not self.errors and not 0 <= (data["date_to"] - data["date_from"]).days <= 365:
            raise forms.ValidationError("بازهٔ زمانی باید به ترتیب و حداکثر ۳۶۶ روز باشد.")
        return data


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


def overview(period):
    dates = period["date_from"], period["date_to"]
    tickets = Ticket.objects.filter(created_at__date__range=dates)
    ratings = TicketFeedback.objects.filter(created_at__date__range=dates)
    feedback = ratings.aggregate(
        count=Count("pk"), average=Avg("rating"),
        **{f"star_{star}": Count("pk", filter=Q(rating=star)) for star in range(1, 6)},
        **{key: Count("pk", filter=Q(tags__contains=[key])) for key in TAG_LABELS},
    )
    daily = dict(tickets.order_by().annotate(day=TruncDate("created_at")).values_list("day").annotate(total=Count("pk")))
    days = (period["date_to"] - period["date_from"]).days + 1
    trends = [
        {"date": day, "count": daily.get(day, 0)}
        for index in range(days)
        for day in [period["date_from"] + timedelta(days=index)]
    ]
    status = totals(tickets, Status, "status")
    return {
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
            "tags": {TAG_LABELS[key]: feedback[key] for key in TAG_LABELS},
        },
    }


def report_context(request):
    today = timezone.localdate()
    defaults = {"date_from": today - timedelta(days=29), "date_to": today}
    form = Period(request.GET or None, initial=defaults)
    if form.is_bound and not form.is_valid():
        return {"period_form": form}
    data = overview(form.cleaned_data if form.is_bound else defaults)
    return {
        "period_form": form, "report": data,
        "breakdowns": [
            (title, [(item.label, data[key][item.value]) for item in enum])
            for title, key, enum in (("وضعیت تیکت‌ها", "status", Status), ("اولویت تیکت‌ها", "priority", Priority))
        ],
        "groups": [(label, data[key]) for label, key in (
            ("تیم‌ها", "teams"), ("پشتیبانان", "supporters"), ("سامانه‌ها", "systems"), ("بخش‌ها", "sections"),
        )],
    }
