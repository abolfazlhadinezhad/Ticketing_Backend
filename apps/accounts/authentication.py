from django.contrib.auth.hashers import check_password, make_password
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import ExpiredTokenError, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.utils import datetime_from_epoch, get_md5_hash_password

from .admin_entry import admin_binding
from .identifiers import login_name_for
from .models import Role, User


def has_allowed_identity(user):
    if not user.is_active:
        return False
    if user.role == Role.STUDENT:
        profile = getattr(user, "student_profile", None)
        return profile is not None and user.login_name == login_name_for(user.role, profile.student_number)
    if user.role == Role.SUPPORTER:
        return getattr(user, "supporter_profile", None) is not None
    return user.role == Role.ADMIN and user.is_staff


def authenticate_credentials(role, login_name, password):
    accounts = User.objects.select_related("student_profile", "supporter_profile").filter(role=role)
    if role == Role.SUPPORTER:
        accounts = accounts.filter(supporter_profile__supporter_code=login_name.split(":", 1)[1])
    else:
        accounts = accounts.filter(login_name=login_name)
    user = accounts.first()
    if user is None:
        # Match the password-hashing cost even when the allowlist has no account.
        make_password(password)
        return None
    valid_password = check_password(password, user.password)
    if valid_password and user.role == role and has_allowed_identity(user):
        return user
    return None


def issue_refresh(user, *, binding=None):
    if user.role == Role.ADMIN and not binding:
        raise ValueError("An administrator token requires a bound server session.")
    refresh = RefreshToken()
    refresh[api_settings.USER_ID_CLAIM] = str(user.pk)
    refresh[api_settings.REVOKE_TOKEN_CLAIM] = get_md5_hash_password(user.password)
    refresh["auth_version"] = user.auth_version
    if binding:
        refresh["admin_binding"] = binding
    OutstandingToken.objects.create(
        user=user,
        jti=refresh[api_settings.JTI_CLAIM],
        token="",
        created_at=refresh.current_time,
        expires_at=datetime_from_epoch(refresh["exp"]),
    )
    return refresh


def token_matches_user(token, user):
    return (
        token.get("auth_version") == user.auth_version
        and token.get(api_settings.REVOKE_TOKEN_CLAIM) == get_md5_hash_password(user.password)
        and has_allowed_identity(user)
    )


class AccountJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user, token = result
            if user.role == Role.ADMIN:
                binding = admin_binding(request, user)
                if not binding or token.get("admin_binding") != binding:
                    raise AuthenticationFailed("Invalid access token.", code="invalid_token")
        return result

    def get_validated_token(self, raw_token):
        try:
            return AccessToken(raw_token)
        except ExpiredTokenError:
            raise AuthenticationFailed("Access token has expired.", code="token_expired") from None
        except TokenError:
            raise AuthenticationFailed("Invalid access token.", code="invalid_token") from None

    def get_user(self, validated_token):
        user = User.objects.select_related("student_profile", "supporter_profile").filter(
            pk=validated_token.get(api_settings.USER_ID_CLAIM)
        ).first()
        if user is None or not token_matches_user(validated_token, user):
            raise AuthenticationFailed("Invalid access token.", code="invalid_token")
        return user
