from urllib.parse import urlsplit, urlunsplit

from django.db.models import Count, Exists, OuterRef, Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny

from config.api_errors import RequestError

from .models import FAQAnswer, FAQCategory, FAQPost
from .serializers import FAQCategorySerializer, FAQPostDetailSerializer, FAQPostSerializer


class FAQPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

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

    def get_next_link(self):
        return self._relative(super().get_next_link())

    def get_previous_link(self):
        return self._relative(super().get_previous_link())

    @staticmethod
    def _relative(link):
        if link:
            parts = urlsplit(link)
            return urlunsplit(("", "", parts.path, parts.query, ""))


class FAQFilterSerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=200)
    category = serializers.SlugField(required=False, allow_unicode=True, max_length=50)
    featured = serializers.BooleanField(required=False)


def public_posts():
    approved = FAQAnswer.objects.filter(post=OuterRef("pk"), moderation_status=FAQAnswer.Status.APPROVED)
    return FAQPost.objects.published().select_related("category").annotate(
        answer_count=Count("answers", filter=Q(answers__moderation_status=FAQAnswer.Status.APPROVED)),
        has_official_answer=Exists(approved.filter(is_official=True)),
    ).order_by("-published_at", "id")


class FAQPostList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = FAQPostSerializer
    pagination_class = FAQPagination
    featured_only = False

    @extend_schema(parameters=[FAQFilterSerializer])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        filters = FAQFilterSerializer(data=self.request.query_params.dict())
        filters.is_valid(raise_exception=True)
        filters = filters.validated_data
        queryset = public_posts()
        if query := filters.get("q"):
            queryset = queryset.filter(Q(question__icontains=query) | Q(body__icontains=query))
        if category := filters.get("category"):
            queryset = queryset.filter(category__slug=category)
        if self.featured_only or filters.get("featured"):
            return queryset.filter(is_featured=True).order_by("featured_order", "-published_at", "id")
        if filters.get("featured") is False:
            return queryset.filter(is_featured=False)
        return queryset


class FAQPostDetail(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = FAQPostDetailSerializer
    lookup_field = "slug"

    def get_queryset(self):
        return public_posts()


class FAQCategoryList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = FAQCategorySerializer

    def get_queryset(self):
        return FAQCategory.objects.filter(posts__in=FAQPost.objects.published()).distinct()
