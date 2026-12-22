from django.db.models import Count, Exists, OuterRef, Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny

from .models import FAQAnswer, FAQCategory, FAQPost
from .pagination import FAQPagination
from .serializers import FAQCategorySerializer, FAQPostDetailSerializer, FAQPostSerializer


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
