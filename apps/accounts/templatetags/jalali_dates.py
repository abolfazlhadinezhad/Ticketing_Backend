from datetime import timedelta

from django import template
from django.utils import timezone

from config.jalali import jalali

register = template.Library()
register.filter("jalali", jalali)


@register.simple_tag
def localize_charts(dashboard):
    # Daisy provides preformatted labels for consecutive days ending today.
    today = timezone.localdate()
    for points in (dashboard.get("chart", []), (dashboard.get("user_chart") or {}).get("points", [])):
        for offset, point in enumerate(reversed(points)):
            point["label"] = jalali(today - timedelta(days=offset))
    return ""
