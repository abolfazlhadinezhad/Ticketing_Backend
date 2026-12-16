from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, StudentProfile, SupporterProfile
from apps.directory.models import Section
from apps.faq.models import FAQAnswer, FAQPost
from apps.tickets.models import Priority, SavedReply, Status, Ticket, TicketFeedback
from apps.tickets.workflow import add_message, apply_status, initial_ticket


class Command(BaseCommand):
    help = "Seed a complete set of synthetic accounts, routing, public FAQ, tickets and ratings on a development database."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data requires DJANGO_DEBUG=1.")
        call_command("seed_demo_accounts", include_extra_student=True, stdout=self.stdout)
        call_command("seed_ticket_catalog", stdout=self.stdout)
        call_command("seed_faq", stdout=self.stdout)
        student = StudentProfile.objects.get(student_number="0000000001").user
        second = StudentProfile.objects.get(student_number="0000000002").user
        supporter = SupporterProfile.objects.get(supporter_code="DEMO-IT").user
        education = SupporterProfile.objects.get(supporter_code="DEMO-EDU").user
        technology_route = Section.objects.get(system__slug="sample-systems", slug="accounts")
        education_route = Section.objects.get(system__slug="sample-education", slug="registration")

        for index, (phase, subject) in enumerate((
            (Status.OPEN, "دسترسی به حساب دانشگاهی"), (Status.IN_PROGRESS, "بررسی مشخصات حساب"),
            (Status.WAITING_FOR_STUDENT, "خطای ورود به گلستان"), (Status.RESOLVED, "مشکل نمایش برنامهٔ هفتگی"),
            (Status.CLOSED, "پیگیری پیام خطای سامانه"),
        ), start=1):
            number = f"DEMO-TK-{index:02}"
            if Ticket.objects.filter(ticket_number=number).exists():
                continue
            section = technology_route if index % 2 else education_route
            author = student if index % 2 else second
            who = supporter if section == technology_route else education
            assigned = who.pk if index == 5 else None
            ticket = initial_ticket(author, {
                "system_id": section.system_id, "section_id": section.pk,
                "subject": subject, "priority": Priority.HIGH if index == 3 else Priority.NORMAL,
                "assignee_id": assigned,
            })
            ticket.ticket_number = number
            ticket.save(update_fields=["ticket_number"])
            add_message(ticket, author, "این درخواست برای نمایش جریان نمونهٔ تیکت است.", initial=True)
            if phase != Status.OPEN:
                add_message(ticket, who, "درخواست بررسی شد. نتیجه از همین مکالمه پیگیری می‌شود.")
                if phase != ticket.status:
                    apply_status(ticket, who, phase, notify="owner")
            if phase == Status.CLOSED:
                TicketFeedback.objects.create(
                    ticket=ticket, student=author, team=ticket.assigned_team, supporter=who,
                    cycle=1, rating=5, comment="راهنمایی دقیق بود.", tags=["ACCURATE_RESPONSE"],
                )
        post = FAQPost.objects.get(slug="reporting-a-technical-problem")
        for author, role, official, body in (
            (supporter, Role.SUPPORTER, True, "نام سامانه و متن خطا را همراه درخواست اعلام کنید."),
            (second, Role.STUDENT, False, "تاریخ و مرورگر را هم در متن بنویسید."),
        ):
            FAQAnswer.objects.get_or_create(post=post, author=author, body=body, defaults={
                "author_display_name": author.display_name, "author_kind": role,
                "is_official": official, "moderation_status": FAQAnswer.Status.APPROVED,
            })
        team = technology_route.supportassignment_set.filter(ended_at__isnull=True).first().team
        SavedReply.objects.get_or_create(team=team, title="راهنمای رفع خطای حساب", defaults={
            "category": "فناوری اطلاعات", "body": "لطفاً از پیام خطا و زمان وقوع آن برای ما بنویسید.",
        })
        SavedReply.objects.get_or_create(owner=education, title="راهنمای پیش‌نیاز دروس", defaults={
            "category": "آموزش", "body": "نام درس و شمارهٔ نیم‌سال را در این تیکت درج کنید.",
        })
        self.stdout.write(self.style.SUCCESS("Synthetic demo dataset ready."))
