from django.http import Http404
from django.template.response import TemplateResponse
from django.urls import path, resolve
from django_daisy.admin import DaisyAdminSite


class TicketingAdminSite(DaisyAdminSite):
    index_template = "admin/support_index.html"

    def get_urls(self):
        return [
            path("support-report/", self.admin_view(self.support_report), name="support_report"),
            *super().get_urls(),
        ]

    def support_report(self, request):
        from apps.reporting.reports import report_context

        if not request.user.has_perms(["tickets.view_ticket", "tickets.view_ticketfeedback"]):
            raise Http404
        request.current_app = self.name
        return TemplateResponse(request, "admin/support_report.html", {
            **self.each_context(request), "title": "گزارش پشتیبانی", **report_context(request),
        })

    def get_dashboard_actions(self, request, defaults):
        # Daisy uses the plural menu label even when adding a single record.
        for action in defaults:
            model_admin = resolve(action["url"]).func.model_admin
            action["label"] = f"افزودن {model_admin.opts.verbose_name}"
        return super().get_dashboard_actions(request, defaults)

    def upload_file(self, request):
        # Editor uploads would bypass the project's existing attachment validation.
        raise Http404
