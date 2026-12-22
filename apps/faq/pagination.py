from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError

from config.api_errors import RequestError
from config.pagination import StandardPagination


class FAQPagination(StandardPagination):
    """Keep FAQ pagination validation strict while sharing relative page links."""

    def get_schema_operation_parameters(self, view):
        parameters = super().get_schema_operation_parameters(view)
        for parameter in parameters:
            parameter["schema"]["minimum"] = 1
            if parameter["name"] == self.page_size_query_param:
                parameter["schema"].update(maximum=self.max_page_size, default=self.page_size)
        return parameters

    def paginate_queryset(self, queryset, request, view=None):
        try:
            if "page" in request.query_params:
                serializers.IntegerField(min_value=1).run_validation(request.query_params["page"])
        except ValidationError as exc:
            raise RequestError(400, "invalid_page", "Page must be a positive integer.") from exc
        try:
            return super().paginate_queryset(queryset, request, view)
        except NotFound as exc:
            raise RequestError(400, "invalid_page", "Page does not exist.") from exc

    def get_page_size(self, request):
        if self.page_size_query_param not in request.query_params:
            return self.page_size
        try:
            return serializers.IntegerField(min_value=1, max_value=self.max_page_size).run_validation(
                request.query_params[self.page_size_query_param],
            )
        except ValidationError as exc:
            raise ValidationError({"page_size": exc.detail}) from exc
