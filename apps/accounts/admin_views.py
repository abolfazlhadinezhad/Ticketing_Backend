from django.conf import settings
from django.contrib.auth import login as django_login
from django.http import HttpResponse, HttpResponseNotFound
from django.shortcuts import render
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods
from rest_framework_simplejwt.settings import api_settings

from .admin_entry import ADMIN_ENTRY_MARK, INTERNAL_ENTRY, admin_binding, entry_marker
from .authentication import authenticate_credentials, issue_refresh
from .identifiers import login_name_for, normalize_identifier
from .models import Role
from .quotas import release_attempts, reserve_admin_attempt
from .views import set_refresh_cookie


def login_page(request, *, error=None, status=200, wait=None):
    response = render(request, "accounts/admin_entry.html", {"error": error}, status=status)
    if wait:
        response["Retry-After"] = str(wait)
    return response


@sensitive_post_parameters("username", "password")
@sensitive_variables("password")
@require_http_methods(["GET", "POST"])
def admin_entry_view(request):
    if not getattr(request, "admin_entry_allowed", False):
        return HttpResponseNotFound("صفحه پیدا نشد")
    if request.method == "GET":
        return login_page(request)

    username = normalize_identifier(request.POST.get("username", "")[:128]).lower()
    password = request.POST.get("password", "")
    wait, reservations = reserve_admin_attempt(request, username)
    if wait:
        return login_page(request, error="تعداد تلاش‌ها زیاد است. چند دقیقهٔ دیگر دوباره تلاش کنید.", status=429, wait=wait)

    login_name = login_name_for(Role.ADMIN, username)
    user = authenticate_credentials(Role.ADMIN, login_name, password[:128]) if len(password) <= 128 else None
    if user is None:
        return login_page(request, error="نام کاربری یا رمز عبور درست نیست.", status=401)

    release_attempts(reservations)
    django_login(request, user, backend=settings.AUTHENTICATION_BACKENDS[0])
    request.session[ADMIN_ENTRY_MARK] = entry_marker()
    request.session.set_expiry(api_settings.REFRESH_TOKEN_LIFETIME)
    response = HttpResponse(status=303, headers={"Location": "/app/admin/analytics"})
    set_refresh_cookie(response, issue_refresh(user, binding=admin_binding(request, user)))
    return response


def dashboard_page_access(request):
    return HttpResponse(status=204 if admin_binding(request) else 403, headers={"Cache-Control": "no-store"})


def csrf_failure(request, reason=""):
    if request.path_info == INTERNAL_ENTRY:
        return login_page(request, error="اعتبار فرم پایان یافته است. دوباره تلاش کنید.", status=403)
    from django.views.csrf import csrf_failure as default_csrf_failure
    return default_csrf_failure(request, reason=reason)
