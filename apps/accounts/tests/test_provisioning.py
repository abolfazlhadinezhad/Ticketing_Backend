import csv
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from ..models import SupporterProfile, StudentProfile, User


class AcademicImportTests(TestCase):
    def import_csv(self, role, rows, **options):
        field = "student_number" if role == "student" else "supporter_code"
        with TemporaryDirectory() as directory:
            file = Path(directory) / "roster.csv"
            with file.open("w", newline="", encoding="utf-8-sig") as roster:
                writer = csv.writer(roster)
                writer.writerow([field, "display_name", "national_id"])
                writer.writerows(rows)
            call_command("import_academic_accounts", str(file), role=role, stdout=StringIO(), **options)

    def test_import_hashes_initial_password_and_preserves_a_changed_password(self):
        initial = str(8).zfill(10)
        student_number = str(4).zfill(10)
        self.import_csv("student", [(student_number, "Student Name", initial)])
        user = StudentProfile.objects.get(student_number=student_number).user
        self.assertNotEqual(user.password, initial)
        self.assertTrue(user.check_password(initial))
        user.set_password("changed-test-password")
        user.is_active = False
        user.save()
        self.import_csv("student", [(student_number, "Updated Name", str(5).zfill(10))])
        user.refresh_from_db()
        self.assertEqual(user.display_name, "Updated Name")
        self.assertFalse(user.is_active)
        self.assertTrue(user.check_password("changed-test-password"))

    def test_supporter_code_and_dry_run(self):
        self.import_csv("supporter", [("00-ab", "Supporter Name", str(7).zfill(10))], dry_run=True)
        self.assertFalse(SupporterProfile.objects.exists())
        self.import_csv("supporter", [("00-ab", "Supporter Name", str(7).zfill(10))])
        self.assertTrue(SupporterProfile.objects.filter(supporter_code="00-AB").exists())

    def test_malformed_row_rolls_back_previous_rows(self):
        with self.assertRaisesMessage(CommandError, "row 3"):
            self.import_csv("student", [
                (str(6).zfill(10), "Student Name", str(2).zfill(10)),
                ("123", "Invalid Name", str(2).zfill(10)),
            ])
        self.assertFalse(User.objects.exists())
