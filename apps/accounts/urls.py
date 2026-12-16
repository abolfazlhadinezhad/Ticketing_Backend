from django.urls import path

from .views import AdminAccessView, CSRFView, CurrentUserView, LoginView, LogoutView, PasswordChangeView, RefreshView


urlpatterns = [
    path("csrf/", CSRFView.as_view(), name="auth-csrf"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", CurrentUserView.as_view(), name="auth-me"),
    path("admin-access/", AdminAccessView.as_view(), name="auth-admin-access"),
    path("password/change/", PasswordChangeView.as_view(), name="auth-password-change"),
]
