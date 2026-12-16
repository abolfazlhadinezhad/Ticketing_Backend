from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from ..models import Role, StudentProfile, SupporterProfile, User


class DemoSeedTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_provisions_three_roles_and_preserves_existing_credentials(self):
        password = "seed-fixture-strong-pw-91!"
        with patch.dict("os.environ", {"TICKETING_DEMO_PASSWORD": password}):
            call_command("seed_demo_accounts", stdout=StringIO())
            self.assertEqual(User.objects.count(), 4)
            self.assertEqual(set(User.objects.values_list("role", flat=True)), set(Role.values))
            self.assertEqual(StudentProfile.objects.count(), 1)
            self.assertEqual(set(SupporterProfile.objects.values_list("supporter_code", flat=True)), {"DEMO-IT", "DEMO-EDU"})
            self.assertTrue(User.objects.get(login_name="demo-admin").is_superuser)
            user = SupporterProfile.objects.get(supporter_code="DEMO-IT").user
            self.assertTrue(user.check_password(password))
            user.set_password("manually-changed-test-password")
            user.save(update_fields=["password"])
            call_command("seed_demo_accounts", stdout=StringIO())
            user.refresh_from_db()
            self.assertTrue(user.check_password("manually-changed-test-password"))
            self.assertEqual(User.objects.count(), 4)
