from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import SupporterProfile
from apps.directory.models import Section, Subsection, SupportAssignment, SupportTeam, TeamMembership, UniversitySystem


class Command(BaseCommand):
    help = "Create an example development catalog and route tickets to the existing demo supporters."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("The demo catalog requires DJANGO_DEBUG=1.")
        profiles = {
            profile.supporter_code: profile for profile in SupporterProfile.objects.select_related("user").filter(
                supporter_code__in=["DEMO-IT", "DEMO-EDU"],
            )
        }
        if len(profiles) != 2:
            raise CommandError("Run seed_demo_accounts before the example catalog.")
        routes = (
            ("sample-systems", "سامانه فناوری اطلاعات", "accounts", "حساب کاربری", None, "پشتیبانی فناوری اطلاعات", "DEMO-IT"),
            ("sample-systems", "سامانه فناوری اطلاعات", "network", "شبکهٔ دانشگاه", "اتصال به شبکه", "پشتیبانی فناوری اطلاعات", "DEMO-IT"),
            ("sample-education", "سامانه گلستان", "registration", "انتخاب واحد", "پیش‌نیاز دروس",
             "پشتیبانی آموزش", "DEMO-EDU"),
        )
        for order, route in enumerate(routes):
            slug, name, section_slug, section_name, subsection_name, team_name, code = route
            system, _ = UniversitySystem.objects.get_or_create(slug=slug, defaults={"name": name, "display_order": order})
            section, _ = Section.objects.get_or_create(system=system, slug=section_slug, defaults={"name": section_name})
            team, _ = SupportTeam.objects.get_or_create(name=team_name)
            TeamMembership.objects.get_or_create(team=team, supporter=profiles[code].user)
            SupportAssignment.objects.get_or_create(team=team, section=section, ended_at=None)
            if subsection_name:
                subsection, _ = Subsection.objects.get_or_create(
                    section=section, slug="prerequisites", defaults={"name": subsection_name},
                )
                SupportAssignment.objects.get_or_create(team=team, subsection=subsection, ended_at=None)
        self.stdout.write(self.style.SUCCESS("Ticket catalog ready."))
