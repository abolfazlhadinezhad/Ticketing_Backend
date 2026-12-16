from django.db import transaction
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .authentication import issue_refresh, token_matches_user
from .models import User


def read_refresh(raw):
    if not raw:
        return None
    try:
        return RefreshToken(raw)
    except TokenError:
        return None


@transaction.atomic
def rotate_refresh(raw):
    token = read_refresh(raw)
    if token is None:
        return None
    user = User.objects.select_for_update().filter(pk=token.get(api_settings.USER_ID_CLAIM)).first()
    if user is None or not token_matches_user(token, user):
        return None

    record = OutstandingToken.objects.select_for_update().filter(
        user=user, jti=token[api_settings.JTI_CLAIM]
    ).first()
    if record is None or BlacklistedToken.objects.filter(token=record).exists():
        return None

    BlacklistedToken.objects.create(token=record)
    return user, issue_refresh(user)


@transaction.atomic
def revoke_refresh(raw):
    token = read_refresh(raw)
    if token is None:
        return
    record = OutstandingToken.objects.select_for_update().filter(jti=token[api_settings.JTI_CLAIM]).first()
    if record is not None:
        BlacklistedToken.objects.get_or_create(token=record)
