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
    help = "Create synthetic student, supporter and administrator accounts for development."

    def add_arguments(self, parser):
        parser.add_argument("--include-extra-student", action="store_true")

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
        provision_academic_account(Role.STUDENT, student_number, "آرمان", "رضایی", password)
        if options["include_extra_student"]:
            provision_academic_account(Role.STUDENT, str(2).zfill(10), "مریم", "احمدی", password)
        provision_academic_account(Role.SUPPORTER, "DEMO-IT", "سینا", "کریمی", password)
        provision_academic_account(Role.SUPPORTER, "DEMO-EDU", "نرگس", "محمدی", password)
        admin = User.objects.filter(login_name="demo-admin").first()
        if admin is None:
            User.objects.create_superuser("demo-admin", "مدیر آزمایشی سامانه", password)
        elif admin.role != Role.ADMIN:
            raise CommandError("The demo administrator username belongs to another account.")
        self.stdout.write(f"Demo accounts ready: Student {student_number}, Supporters DEMO-IT and DEMO-EDU, Admin demo-admin.")
