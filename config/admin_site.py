from django.http import Http404
from django_daisy.admin import DaisyAdminSite


class TicketingAdminSite(DaisyAdminSite):
    def upload_file(self, request):
        # Editor uploads would bypass the project's existing attachment validation.
        raise Http404
