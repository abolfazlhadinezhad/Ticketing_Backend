import csv
import re
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

from .identifiers import STUDENT_NUMBER, login_name_for, normalize_identifier
from .models import Role, StudentProfile, SupporterProfile
from .provisioning import provision_academic_account


class RosterCommand(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, required=True)
        parser.add_argument("--dry-run", action="store_true")

    def import_row(self, row, field, seen):
        code = login_name_for(self.role, row[field])
        if not code:
            raise ValidationError("Invalid academic identifier.")
        identifier = code.split(":", 1)[1]
        if identifier in seen:
            raise ValidationError("Duplicate identifier in this file.")
        seen.add(identifier)
        password = normalize_identifier(row["national_id"])
        if not re.fullmatch(STUDENT_NUMBER, password):
            raise ValidationError("Invalid national ID format.")
        full_name = row.get("full_name", "").strip()
        if self.role == Role.STUDENT and not full_name:
            existing = StudentProfile.objects.filter(student_number=identifier).select_related("user").first()
            full_name = existing.user.display_name if existing else "دانشجو"
        if not 1 <= len(full_name) <= 150:
            raise ValidationError("Invalid full name.")
        email = row.get("email", "").strip()
        phone = normalize_identifier(row.get("phone", ""))
        if email:
            try:
                validate_email(email)
            except ValidationError:
                raise ValidationError("Invalid contact email.") from None
        if phone and not re.fullmatch(r"[+0-9 ()-]{5,32}", phone):
            raise ValidationError("Invalid contact phone.")
        created = provision_academic_account(self.role, identifier, full_name, password)
        if self.role == Role.SUPPORTER:
            contacts = {key: value for key, value in {"contact_email": email, "contact_phone": phone}.items() if value}
            if contacts:
                SupporterProfile.objects.filter(supporter_code=identifier).update(**contacts)
        return created

    @transaction.atomic
    def handle(self, *args, **options):
        student = self.role == Role.STUDENT
        field = "student_id" if student else "supporter_code"
        required = {field, "national_id"} if student else {field, "national_id", "full_name"}
        allowed = required | ({"full_name"} if student else {"email", "phone"})
        seen = set()
        processed = created = errors = 0
        try:
            with options["file"].open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.DictReader(stream, strict=True)
                header = rows.fieldnames or []
                if len(set(header)) != len(header) or not required <= set(header) <= allowed:
                    raise CommandError("Invalid CSV headers.")
                for row in rows:
                    try:
                        if None in row or any(value is None for value in row.values()):
                            raise ValidationError("Invalid column count.")
                        with transaction.atomic():
                            created += self.import_row(row, field, seen)
                        processed += 1
                    except (ValidationError, IntegrityError) as error:
                        errors += 1
                        message = error.messages[0] if isinstance(error, ValidationError) else "Account conflict."
                        self.stderr.write(f"Row {rows.line_num}: {message}")
        except (OSError, UnicodeError, csv.Error):
            raise CommandError("Unable to read the UTF-8 roster.") from None
        if errors:
            raise CommandError(f"{errors} row(s) failed. No changes were imported.")
        if options["dry_run"]:
            transaction.set_rollback(True)
        mode = "dry run" if options["dry_run"] else "import"
        self.stdout.write(f"{mode}: {processed} processed; {created} new; {processed - created} existing.")
