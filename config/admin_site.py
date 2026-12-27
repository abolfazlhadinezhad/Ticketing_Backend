from django.http import Http404
from django.urls import resolve
from django_daisy.admin import DaisyAdminSite


class TicketingAdminSite(DaisyAdminSite):
    def get_dashboard_actions(self, request, defaults):
        # Daisy uses the plural menu label even when adding a single record.
        for action in defaults:
            model_admin = resolve(action["url"]).func.model_admin
            action["label"] = f"افزودن {model_admin.opts.verbose_name}"
        return super().get_dashboard_actions(request, defaults)

    def upload_file(self, request):
        # Editor uploads would bypass the project's existing attachment validation.
        raise Http404
