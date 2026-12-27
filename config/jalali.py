from datetime import date, datetime
from functools import lru_cache

import jdatetime
from django import forms
from django.contrib import admin
from django.utils import timezone

PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def jalali(value):
    if not value:
        return "—"
    if isinstance(value, datetime) and timezone.is_aware(value):
        value = timezone.localtime(value)
    day = jdatetime.date.fromgregorian(date=value)
    text = f"{day.year:04}/{day.month:02}/{day.day:02}"
    if isinstance(value, datetime):
        text += value.strftime("  %H:%M")
    return text.translate(PERSIAN)


class JalaliDateField(forms.Field):
    widget = forms.TextInput

    def prepare_value(self, value):
        return jalali(value) if isinstance(value, date) else value

    def to_python(self, value):
        if not value:
            return None
        try:
            year, month, day = map(int, value.strip().replace("-", "/").split("/"))
            if not 1300 <= year <= 1499:
                raise ValueError
            return jdatetime.date(year, month, day).togregorian()
        except ValueError:
            raise forms.ValidationError("تاریخ شمسی معتبر بین سال‌های ۱۳۰۰ و ۱۴۹۹ وارد کنید. نمونه ۱۴۰۵/۰۱/۱۵")


@lru_cache(maxsize=1)
def calendar_years():
    # Keep the picker and server validation on the same leap-year rules.
    years = {}
    for year in range(1300, 1500):
        first = jdatetime.date(year, 1, 1)
        years[year] = (first.weekday(), first.isleap())
    return years


def date_column(field, label):
    @admin.display(description=label, ordering=field)
    def display(self, obj):
        return jalali(getattr(obj, field))
    return display


class JalaliDates:
    jalali_created_at = date_column("created_at", "زمان ایجاد")
    jalali_updated_at = date_column("updated_at", "آخرین تغییر")
    jalali_read_at = date_column("read_at", "زمان مشاهده")
    jalali_published_at = date_column("published_at", "زمان انتشار")
    jalali_started_at = date_column("started_at", "زمان شروع")
    jalali_ended_at = date_column("ended_at", "زمان پایان")
    jalali_joined_at = date_column("joined_at", "زمان عضویت")
    jalali_date_joined = date_column("date_joined", "تاریخ عضویت")
    jalali_last_login = date_column("last_login", "آخرین ورود")
