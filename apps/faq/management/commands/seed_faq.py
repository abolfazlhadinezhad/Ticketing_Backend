from django.core.management.base import BaseCommand
from django.db import transaction

from apps.faq.models import FAQCategory, FAQPost, PostState


QUESTIONS = (
    (
        "education", "آموزش", "requesting-academic-help",
        "برای طرح یک سؤال آموزشی از کجا شروع کنم؟",
        "برای پیگیری درخواست آموزشی، موضوع و مقطع تحصیلی خود را مشخص کنید.",
        "ابتدا همین پایگاه دانش را با کلیدواژه‌ای مثل «انتخاب واحد» یا «گواهی» جست‌وجو کنید. "
        "اگر پاسخ را پیدا نکردید، پس از ورود در درخواست خود موضوع، مقطع و نیم‌سال را بنویسید. "
        "گذرواژه یا اطلاعات هویتی خود را در متن سؤال یا پاسخ عمومی درج نکنید.",
    ),
    (
        "technology", "فناوری اطلاعات", "reporting-a-technical-problem",
        "برای گزارش مشکل یک سامانه چه جزئیاتی لازم است؟",
        "نام سامانه، زمان وقوع و متن خطا به بررسی سریع‌تر مشکل کمک می‌کند.",
        "نام سامانه و کاری را که هنگام خطا انجام می‌دادید بنویسید. زمان وقوع، نوع مرورگر و متن خطا "
        "را اضافه کنید. اگر تصویری می‌فرستید، پیش از ارسال اطلاعات شخصی و محرمانه را از آن حذف کنید.",
    ),
    (
        "support", "راهنمای پشتیبانی", "faq-or-private-request",
        "چه زمانی در پایگاه دانش پاسخ بدهم و چه زمانی درخواست خصوصی ثبت کنم؟",
        "راهنمایی عمومی را در پایگاه دانش بنویسید و موضوعات شخصی را خصوصی پیگیری کنید.",
        "پاسخ عمومی برای اطلاعاتی مناسب است که به بقیهٔ دانشجویان هم کمک کند. برای موضوع شخصی "
        "یا اطلاعات مربوط به پروندهٔ خود از مسیر درخواست خصوصی استفاده کنید. پاسخ دانشجو پیش از "
        "انتشار بررسی می‌شود و پاسخ پشتیبان با نشان رسمی نمایش داده می‌شود.",
    ),
)


class Command(BaseCommand):
    help = "Add three featured knowledge base articles without overwriting existing entries."

    @transaction.atomic
    def handle(self, *args, **options):
        for order, entry in enumerate(QUESTIONS, start=1):
            category_slug, category_name, slug, question, excerpt, body = entry
            category, _ = FAQCategory.objects.get_or_create(slug=category_slug, defaults={"name": category_name})
            FAQPost.objects.get_or_create(slug=slug, defaults={
                "category": category, "question": question, "excerpt": excerpt, "body": body,
                "state": PostState.PUBLISHED, "is_featured": True, "featured_order": order,
            })
        self.stdout.write(self.style.SUCCESS("Knowledge base seed completed."))
