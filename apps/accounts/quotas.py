import math
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import Throttled

from .models import LoginQuota


@transaction.atomic
def spend_quota(scope, identity, limit):
    key = salted_hmac(f"ticketing.login.{scope}", identity, algorithm="sha256").hexdigest()
    now = timezone.now()
    quota, _ = LoginQuota.objects.select_for_update().get_or_create(key=key, defaults={"expires_at": now})
    if quota.expires_at <= now:
        quota.attempts = 0
        quota.expires_at = now + timedelta(minutes=5)
    if quota.attempts >= limit:
        return math.ceil((quota.expires_at - now).total_seconds())
    quota.attempts += 1
    quota.save(update_fields=("attempts", "expires_at"))
    return None


def enforce_login_quota(request, login_name):
    client_ip = request.META.get("REMOTE_ADDR", "unknown")
    if settings.TRUST_PROXY:
        client_ip = request.META.get("HTTP_X_REAL_IP", client_ip)
    wait = spend_quota("client", client_ip, limit=60)
    if wait is None and login_name:
        wait = spend_quota("account", login_name, limit=10)
    if wait is not None:
        raise Throttled(wait=wait)
