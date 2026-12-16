from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response

from apps.accounts.models import Role
from config.api_errors import ErrorSerializer

from .models import FAQAnswer, FAQPost
from .serializers import FAQAnswerSerializer
from .views import FAQPagination


class CanWriteFAQAnswer(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {Role.STUDENT, Role.SUPPORTER}


class WriteFAQAnswerSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=10000)

    def validate(self, attrs):
        unexpected = set(self.initial_data) - set(self.fields)
        if unexpected:
            raise serializers.ValidationError("Only documented input fields are accepted.", code="unknown_field")
        return attrs

    def create(self, validated_data):
        author = self.context["request"].user
        official = author.role == Role.SUPPORTER
        return FAQAnswer.objects.create(
            **validated_data, post=self.context["post"], author=author,
            author_display_name=author.display_name, author_kind=author.role, is_official=official,
            moderation_status=FAQAnswer.Status.APPROVED if official else FAQAnswer.Status.PENDING,
        )


def published_post(view, *, lock=False):
    queryset = FAQPost.objects.published()
    if lock:
        queryset = queryset.select_for_update()
    return get_object_or_404(queryset, slug=view.kwargs["slug"])


class PrivateAnswerResponse:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


class PublishedAnswerList(PrivateAnswerResponse, generics.ListCreateAPIView):
    serializer_class = FAQAnswerSerializer
    pagination_class = FAQPagination

    def get_permissions(self):
        permission = AllowAny if self.request.method in SAFE_METHODS else CanWriteFAQAnswer
        return [permission()]

    def get_queryset(self):
        return FAQAnswer.objects.visible().filter(post=published_post(self)).with_votes(self.request.user).order_by(
            "-is_official", "-vote_count", "-created_at", "id",
        )

    @extend_schema(
        request=WriteFAQAnswerSerializer,
        responses={201: FAQAnswerSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
                   403: ErrorSerializer, 404: ErrorSerializer},
    )
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        post = published_post(self, lock=True)
        serializer = WriteFAQAnswerSerializer(data=request.data, context={"request": request, "post": post})
        serializer.is_valid(raise_exception=True)
        return Response(self.get_serializer(serializer.save()).data, status=status.HTTP_201_CREATED)


class MyFAQAnswerList(PrivateAnswerResponse, generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = FAQAnswerSerializer
    pagination_class = FAQPagination

    def get_queryset(self):
        return FAQAnswer.objects.filter(
            post=published_post(self), author=self.request.user,
        ).exclude(moderation_status=FAQAnswer.Status.APPROVED).with_votes(self.request.user).order_by("-created_at", "id")


class PublishedAnswerDetail(PrivateAnswerResponse, generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = FAQAnswerSerializer

    def get_queryset(self):
        return FAQAnswer.objects.visible().with_votes(self.request.user)
