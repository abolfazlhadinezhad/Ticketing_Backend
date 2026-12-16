from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.admin_views import admin_entry_view, dashboard_page_access
from apps.audit.api import AuditList
from apps.reporting.api import Overview, Reviews

from .views import HealthView


handler404 = "config.api_errors.not_found"
handler500 = "config.api_errors.internal_error"

urlpatterns = [
    path("_private-admin-entry/", admin_entry_view),
    path("internal/admin-page-access/", dashboard_page_access),
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/faq/", include("apps.faq.urls")),
    path("api/v1/catalog/", include("apps.directory.urls")),
    path("api/v1/tickets/", include("apps.tickets.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/admin/audit/", AuditList.as_view(), name="audit-list"),
    path("api/v1/admin/analytics/overview/", Overview.as_view(), name="analytics-overview"),
    path("api/v1/admin/analytics/reviews/", Reviews.as_view(), name="analytics-reviews"),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
]
