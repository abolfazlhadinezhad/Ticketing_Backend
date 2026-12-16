from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from ...models import LoginQuota


class Command(BaseCommand):
    help = "Remove expired refresh records and login-rate buckets."

    def handle(self, *args, **options):
        call_command("flushexpiredtokens")
        removed, _ = LoginQuota.objects.filter(expires_at__lte=timezone.now()).delete()
        self.stdout.write(f"Removed {removed} expired login-rate buckets.")
