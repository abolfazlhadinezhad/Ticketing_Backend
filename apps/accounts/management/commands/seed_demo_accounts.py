import os
from getpass import getpass

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from ...models import Role, User
from ...provisioning import provision_academic_account


class Command(BaseCommand):
    help = "Create synthetic student, professor and supporter accounts for development."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo accounts require DJANGO_DEBUG=1.")
        password = os.getenv("TICKETING_DEMO_PASSWORD") or getpass("Demo password: ")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None

        student_number = str(1).zfill(10)
        provision_academic_account(Role.STUDENT, student_number, "دانشجوی آزمایشی", password)
        provision_academic_account(Role.PROFESSOR, "DEMO-01", "استاد آزمایشی", password)
        if not User.objects.filter(login_name="demo-support").exists():
            User.objects.create_user("demo-support", "پشتیبان آزمایشی", password, role=Role.SUPPORTER)
        self.stdout.write(f"Demo accounts ready: Student {student_number}, Professor DEMO-01, Supporter demo-support.")
