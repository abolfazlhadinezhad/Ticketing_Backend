import math
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import Throttled

from .models import LoginQuota


@transaction.atomic
def reserve_quota(scope, identity, limit):
    key = quota_key(scope, identity)
    now = timezone.now()
    quota, _ = LoginQuota.objects.select_for_update().get_or_create(key=key, defaults={"expires_at": now})
    if quota.expires_at <= now:
        quota.attempts = 0
        quota.expires_at = now + timedelta(minutes=5)
    if quota.attempts >= limit:
        return math.ceil((quota.expires_at - now).total_seconds()), None
    quota.attempts += 1
    quota.save(update_fields=("attempts", "expires_at"))
    return None, (key, quota.expires_at)


def spend_quota(scope, identity, limit):
    wait, _ = reserve_quota(scope, identity, limit)
    return wait


def release_attempts(reservations):
    for key, expires in reservations:
        LoginQuota.objects.filter(pk=key, expires_at=expires, attempts__gt=0).update(attempts=F("attempts") - 1)


def quota_key(scope, identity):
    return salted_hmac(f"ticketing.login.{scope}", identity, algorithm="sha256").hexdigest()


def client_address(request):
    client_ip = request.META.get("REMOTE_ADDR", "unknown")
    if settings.TRUST_PROXY:
        client_ip = request.META.get("HTTP_X_REAL_IP", client_ip)
    return client_ip


def enforce_login_quota(request, login_name):
    wait = spend_quota("client", client_address(request), limit=60)
    if wait is None and login_name:
        wait = spend_quota("account", login_name, limit=10)
    if wait is not None:
        raise Throttled(wait=wait)


def reserve_admin_attempt(request, username):
    wait = spend_quota("admin-requests", client_address(request), limit=20)
    if wait is not None:
        return wait, ()
    reserved = []
    limits = (("admin-ip-failures", client_address(request), 10), ("admin-account-failures", username, 5))
    for scope, identity, limit in limits:
        wait, reservation = reserve_quota(scope, identity, limit)
        if wait is not None:
            release_attempts(reserved)
            return wait, ()
        reserved.append(reservation)
    return None, reserved
