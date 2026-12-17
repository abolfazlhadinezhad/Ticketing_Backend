from django.conf import settings
from django.contrib.auth import logout as django_logout
from django.middleware.csrf import get_token, rotate_token
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer, extend_schema
from rest_framework.authentication import CSRFCheck
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.settings import api_settings

from config.api_errors import ErrorSerializer, RequestError

from .admin_entry import ADMIN_ENTRY_MARK
from .authentication import authenticate_credentials, issue_refresh
from .identifiers import login_name_for
from .passwords import change_password
from .permissions import IsAdministrator, user_capabilities
from .quotas import enforce_login_quota
from .serializers import (
    LOGIN_SERIALIZERS, CSRFSerializer, LoginResultSerializer, LoginTypeSerializer, PasswordChangeSerializer,
    SessionSerializer, UserSelfSerializer,
)
from .sessions import revoke_refresh, rotate_refresh


REFRESH_COOKIE = "ticketing_refresh"
REFRESH_PATH = "/api/v1/auth/"
CSRF_HEADER = OpenApiParameter("X-CSRFToken", str, OpenApiParameter.HEADER, required=True)
REFRESH_PARAMETER = OpenApiParameter(REFRESH_COOKIE, str, OpenApiParameter.COOKIE)


def user_data(user):
    return UserSelfSerializer({
        "id": user.pk,
        "display_name": user.display_name,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.role,
        "capabilities": user_capabilities(user),
    }).data


def session_response(user, refresh, **extra):
    response = Response({
        "access": str(refresh.access_token),
        "expires_in": int(api_settings.ACCESS_TOKEN_LIFETIME.total_seconds()),
        "user": user_data(user),
        **extra,
    })
    set_refresh_cookie(response, refresh)
    return response


def set_refresh_cookie(response, refresh):
    response.set_cookie(
        REFRESH_COOKIE, str(refresh), path=REFRESH_PATH, httponly=True,
        secure=settings.SECURE_COOKIES, samesite="Lax",
        max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
    )
def clear_session_response(request):
    if ADMIN_ENTRY_MARK in request.session:
        django_logout(request._request)
    response = Response(status=204)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, samesite="Lax")
    return response


class AuthView(APIView):
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response


class CookiePostView(AuthView):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        check = CSRFCheck(lambda request: None)
        check.process_request(request)
        if check.process_view(request, None, (), {}):
            raise PermissionDenied("CSRF validation failed.", code="csrf_failed")


class CSRFView(AuthView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: CSRFSerializer})
    def get(self, request):
        return Response({"csrf_token": get_token(request)})


class LoginView(CookiePostView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[CSRF_HEADER],
        request=PolymorphicProxySerializer(
            component_name="AccountLogin",
            serializers=LOGIN_SERIALIZERS,
            resource_type_field_name="login_type",
        ),
        responses={200: LoginResultSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
                   403: ErrorSerializer, 429: ErrorSerializer},
    )
    def post(self, request):
        login_type = LoginTypeSerializer(data=request.data)
        login_type.is_valid(raise_exception=True)
        role = login_type.validated_data["login_type"]
        serializer = LOGIN_SERIALIZERS[role](data=request.data)
        serializer.is_valid(raise_exception=True)
        field = serializer.identifier_field
        login_name = login_name_for(role, serializer.validated_data[field])
        enforce_login_quota(request, login_name)
        if login_name is None:
            raise ValidationError({field: "Invalid identifier format."})

        user = authenticate_credentials(role, login_name, serializer.validated_data["password"])
        if user is None:
            raise RequestError(401, "invalid_credentials", "Invalid credentials.")
        if ADMIN_ENTRY_MARK in request.session:
            django_logout(request._request)
        rotate_token(request)
        return session_response(user, issue_refresh(user), csrf_token=get_token(request))


class CurrentUserView(AuthView):
    @extend_schema(responses={200: UserSelfSerializer, 401: ErrorSerializer})
    def get(self, request):
        return Response(user_data(request.user))


class RefreshView(CookiePostView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(parameters=[CSRF_HEADER, REFRESH_PARAMETER], request=None,
                   responses={200: SessionSerializer, 401: ErrorSerializer, 403: ErrorSerializer})
    def post(self, request):
        session = rotate_refresh(request.COOKIES.get(REFRESH_COOKIE), request)
        if session is None:
            raise RequestError(401, "invalid_refresh", "Invalid refresh session.")
        return session_response(*session)


class LogoutView(CookiePostView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(parameters=[CSRF_HEADER, REFRESH_PARAMETER], request=None,
                   responses={204: None, 403: ErrorSerializer})
    def post(self, request):
        revoke_refresh(request.COOKIES.get(REFRESH_COOKIE))
        return clear_session_response(request)


class PasswordChangeView(CookiePostView):
    @extend_schema(parameters=[CSRF_HEADER], request=PasswordChangeSerializer,
                   responses={204: None, 400: ErrorSerializer, 401: ErrorSerializer, 403: ErrorSerializer})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_password(request.user.pk, request.auth, **serializer.validated_data)
        return clear_session_response(request)


class AdminAccessView(AuthView):
    permission_classes = [IsAdministrator]

    @extend_schema(responses={204: None, 401: ErrorSerializer, 403: ErrorSerializer})
    def get(self, request):
        return Response(status=204)
