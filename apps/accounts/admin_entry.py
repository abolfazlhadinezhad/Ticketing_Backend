import re
from base64 import urlsafe_b64decode, urlsafe_b64encode
from secrets import compare_digest

from django.conf import settings
from django.contrib.auth import get_user
from django.http import HttpResponse, HttpResponseNotFound
from django.utils import timezone, translation
from django.utils.crypto import salted_hmac

from .models import Role


INTERNAL_ENTRY = "/_private-admin-entry/"
ENTRY_CANDIDATE = re.compile(r"^/[A-Za-z0-9_-]{20,}(?:/.*)?$")
ADMIN_ENTRY_MARK = "ticketing_admin_entry"


def valid_entry_path(value):
    if not re.fullmatch(r"/[A-Za-z0-9_-]{43}", value or ""):
        return False
    raw = urlsafe_b64decode(value[1:] + "=")
    return len(raw) == 32 and urlsafe_b64encode(raw).decode().rstrip("=") == value[1:]


def entry_marker():
    return salted_hmac("ticketing.admin.entry", settings.ADMIN_ENTRY_PATH, algorithm="sha256").hexdigest()


def admin_binding(request, user=None):
    if request is None or not valid_entry_path(settings.ADMIN_ENTRY_PATH):
        return None
    request = getattr(request, "_request", request)
    native_user = get_user(request)
    if (
        not native_user.is_authenticated or not native_user.is_active or native_user.role != Role.ADMIN
        or not native_user.is_staff or (user is not None and native_user.pk != user.pk)
        or not compare_digest(request.session.get(ADMIN_ENTRY_MARK, ""), entry_marker())
        or not request.session.session_key
    ):
        return None
    return salted_hmac("ticketing.admin.session", request.session.session_key, algorithm="sha256").hexdigest()


class MaskAdminEntry:
    """Resolve the entry before Django routing and discard the original request URI."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        original = request.path_info
        if ENTRY_CANDIDATE.fullmatch(original) or original == INTERNAL_ENTRY:
            configured = settings.ADMIN_ENTRY_PATH
            request.admin_entry_allowed = valid_entry_path(configured) and compare_digest(
                original.encode("utf-8"), configured.encode("ascii"),
            )
            request.path = request.path_info = request.META["PATH_INFO"] = INTERNAL_ENTRY
            for key in ("RAW_URI", "REQUEST_URI"):
                request.META.pop(key, None)
            request.META["QUERY_STRING"] = ""
            # A native form with no-referrer may send Origin: null. Check the
            # browser's same-origin metadata and still require Django's CSRF token.
            if (
                request.admin_entry_allowed and request.method == "POST"
                and request.META.get("HTTP_ORIGIN") == "null"
                and request.META.get("HTTP_SEC_FETCH_SITE") == "same-origin"
            ):
                request.META["HTTP_ORIGIN"] = f"{request.scheme}://{request.get_host()}"
            response = (
                self.get_response(request) if request.admin_entry_allowed
                else HttpResponseNotFound("صفحه پیدا نشد")
            )
            response["X-Robots-Tag"] = "noindex, nofollow"
            response["Referrer-Policy"] = "no-referrer"
            response["Cache-Control"] = "no-store"
            response["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
            )
            return response
        return self.get_response(request)

    def process_exception(self, request, exception):
        if request.path_info == INTERNAL_ENTRY:
            return HttpResponse("خطای سامانه", status=500)
        return None


class GateDjangoAdmin:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info == "/admin" or request.path_info.startswith("/admin/"):
            if request.path_info.rstrip("/") == "/admin/login" or not admin_binding(request):
                return HttpResponseNotFound("صفحه پیدا نشد")
            with translation.override("fa"), timezone.override("Asia/Tehran"):
                response = self.get_response(request)
            response["Cache-Control"] = "no-store"
            response["Referrer-Policy"] = "same-origin"
            return response
        return self.get_response(request)
