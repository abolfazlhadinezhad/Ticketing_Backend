import csv
import re
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from ...identifiers import STUDENT_NUMBER, normalize_identifier
from ...models import Role
from ...provisioning import academic_name, provision_academic_account


class Command(BaseCommand):
    help = "Import an authorized UTF-8 academic roster without retaining national IDs."

    def add_arguments(self, parser):
        parser.add_argument("file", type=Path)
        parser.add_argument("--role", choices=["student", "supporter"], required=True)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        role = Role(options["role"].upper())
        identifier_field = "student_number" if role == Role.STUDENT else "supporter_code"
        total = created = 0
        row_number = 1
        try:
            with options["file"].open(encoding="utf-8-sig", newline="") as roster, transaction.atomic():
                rows = csv.DictReader(roster, strict=True)
                required = {identifier_field, "display_name", "national_id"}
                if rows.fieldnames is None or len(rows.fieldnames) != 3 or set(rows.fieldnames) != required:
                    raise CommandError(f"Expected CSV headers: {identifier_field},display_name,national_id")
                for row_number, row in enumerate(rows, start=2):
                    if None in row or any(value is None for value in row.values()):
                        raise CommandError(f"Invalid columns on row {row_number}.")
                    national_id = normalize_identifier(row["national_id"])
                    if not re.fullmatch(STUDENT_NUMBER, national_id):
                        raise CommandError(f"Invalid name or initial password format on row {row_number}.")
                    first_name, last_name = academic_name(full_name=row["display_name"])
                    created += provision_academic_account(role, row[identifier_field], first_name, last_name, national_id)
                    total += 1
                if options["dry_run"]:
                    transaction.set_rollback(True)
        except (OSError, UnicodeError, csv.Error):
            raise CommandError("Could not read the UTF-8 CSV roster.") from None
        except (ValidationError, IntegrityError):
            raise CommandError(f"Invalid identifier or account conflict on row {row_number}.") from None

        prefix = "Dry run. " if options["dry_run"] else ""
        self.stdout.write(f"{prefix}Processed {total}; created {created}; existing {total - created}.")
