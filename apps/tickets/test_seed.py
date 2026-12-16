from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.faq.models import FAQAnswer
from apps.notifications.models import Notification

from .models import SavedReply, Status, Ticket, TicketFeedback


class DemoSeedTests(TestCase):
    @override_settings(DEBUG=True)
    def test_seed_twice_preserves_existing_data(self):
        models = [User, Ticket, TicketFeedback, FAQAnswer, SavedReply, Notification]
        with patch.dict("os.environ", {"TICKETING_DEMO_PASSWORD": "Local-demo-fixture-only-42"}):
            call_command("seed_demo_data", stdout=StringIO())
            first = [model.objects.count() for model in models]
            call_command("seed_demo_data", stdout=StringIO())
        self.assertEqual(first, [model.objects.count() for model in models])
        self.assertTrue(all(first))
        self.assertEqual(set(Ticket.objects.values_list("status", flat=True)), set(Status.values))

    @override_settings(DEBUG=False)
    def test_seed_is_disabled_in_production(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo_data", stdout=StringIO())
