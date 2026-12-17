from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.accounts.models import StudentProfile, SupporterProfile


class RosterTests(TestCase):
    def test_import_hashes_password_and_dry_run_discards_rows(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "roster.csv"
            file.write_text("student_id,national_id,first_name,last_name\n0000000081,0000012345,Sara,Samadi\n", encoding="utf-8")
            call_command("import_students", file=file, dry_run=True, stdout=StringIO())
            self.assertFalse(StudentProfile.objects.exists())
            call_command("import_students", file=file, stdout=StringIO())
            user = StudentProfile.objects.get().user
            self.assertTrue(user.check_password("0000012345"))
            self.assertNotEqual(user.password, "0000012345")
            self.assertEqual((user.first_name, user.last_name), ("Sara", "Samadi"))
            file.write_text("student_id,national_id,full_name\n0000000081,0000098765,Sara Samadi\n", encoding="utf-8")
            call_command("import_students", file=file, stdout=StringIO())
            user.refresh_from_db()
            self.assertTrue(user.check_password("0000012345"))

    def test_duplicate_rows_rollback_and_contact_is_optional(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "roster.csv"
            header = "supporter_code,national_id,full_name,email\n"
            row = "TEAM-1,0000012345,Demo User,demo@example.test\n"
            file.write_text(header + row * 2, encoding="utf-8")
            errors = StringIO()
            with self.assertRaises(CommandError):
                call_command("import_supporters", file=file, stderr=errors, stdout=StringIO())
            self.assertIn("Row 3", errors.getvalue())
            self.assertNotIn("0000012345", errors.getvalue())
            self.assertFalse(SupporterProfile.objects.exists())
            file.write_text(header + row, encoding="utf-8")
            call_command("import_supporters", file=file, stdout=StringIO())
            self.assertEqual(SupporterProfile.objects.get().contact_email, "demo@example.test")
