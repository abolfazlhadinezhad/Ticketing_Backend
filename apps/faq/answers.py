from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated, SAFE_METHODS
from rest_framework.response import Response

from apps.accounts.models import Role
from apps.attachments.validation import safe_download_name, validate_file
from config.api_errors import ErrorSerializer

from .guest_votes import guest_voter, set_guest_voter
from .models import FAQAnswer, FAQAttachment, FAQPost
from .serializers import FAQAnswerSerializer
from .pagination import FAQPagination


class CanWriteFAQAnswer(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in {Role.STUDENT, Role.SUPPORTER}


class WriteFAQAnswerSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=10000)
    attachments = serializers.ListField(child=serializers.FileField(), required=False)

    def validate_attachments(self, uploads):
        if len(uploads) > settings.FAQ_MAX_ATTACHMENTS:
            raise serializers.ValidationError("Too many attachments.", code="too_many_files")
        for upload in uploads:
            try:
                upload.detected_mime_type = validate_file(upload, max_bytes=settings.FAQ_MAX_ATTACHMENT_BYTES)
            except DjangoValidationError as exc:
                raise serializers.ValidationError(
                    f"{safe_download_name(upload.name)}: {exc.message}", code=exc.code,
                ) from exc
        return uploads

    def validate(self, attrs):
        unexpected = set(self.initial_data) - set(self.fields)
        if unexpected:
            raise serializers.ValidationError("Only documented input fields are accepted.", code="unknown_field")
        return attrs

    def create(self, validated_data):
        author = self.context["request"].user
        official = author.role == Role.SUPPORTER
        uploads = validated_data.pop("attachments", [])
        answer = FAQAnswer.objects.create(
            **validated_data, post=self.context["post"], author=author,
            author_display_name=author.display_name, author_kind=author.role, is_official=official,
            moderation_status=FAQAnswer.Status.APPROVED if official else FAQAnswer.Status.PENDING,
        )
        for upload in uploads:
            attachment = FAQAttachment(
                answer=answer, file_name=safe_download_name(upload.name),
                mime_type=upload.detected_mime_type, size=upload.size,
            )
            attachment.file.save(upload.name, upload, save=False)
            self.context["stored_files"].append(attachment.file)
            attachment.save()
        return answer


def published_post(view, *, lock=False):
    queryset = FAQPost.objects.published()
    if lock:
        queryset = queryset.select_for_update()
    return get_object_or_404(queryset, slug=view.kwargs["slug"])


class PrivateAnswerResponse:
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        if request.method == "GET" and response.status_code == 200 and not request.user.is_authenticated:
            if not guest_voter(request):
                set_guest_voter(response)
        return response


class PublishedAnswerList(PrivateAnswerResponse, generics.ListCreateAPIView):
    serializer_class = FAQAnswerSerializer
    pagination_class = FAQPagination
    parser_classes = [JSONParser, MultiPartParser]

    def get_permissions(self):
        permission = AllowAny if self.request.method in SAFE_METHODS else CanWriteFAQAnswer
        return [permission()]

    def get_queryset(self):
        return (
            FAQAnswer.objects.visible().filter(post=published_post(self))
            .with_votes(self.request.user, guest_voter(self.request))
            .prefetch_related("attachments").order_by("-is_official", "-vote_count", "-created_at", "id")
        )

    @extend_schema(
        request={
            "application/json": {
                "type": "object", "required": ["body"],
                "properties": {"body": {"type": "string", "maxLength": 10000}},
            },
            "multipart/form-data": {
                "type": "object", "required": ["body"],
                "properties": {
                    "body": {"type": "string", "maxLength": 10000},
                    "attachments": {"type": "array", "items": {"type": "string", "format": "binary"}},
                },
            },
        },
        responses={201: FAQAnswerSerializer, 400: ErrorSerializer, 401: ErrorSerializer,
                   403: ErrorSerializer, 404: ErrorSerializer},
    )
    def post(self, request, *args, **kwargs):
        published_post(self)
        serializer = WriteFAQAnswerSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        stored_files = []
        try:
            with transaction.atomic():
                serializer.context.update(post=published_post(self, lock=True), stored_files=stored_files)
                answer = serializer.save()
                context = self.get_serializer_context() | {"public_files": answer.is_official}
                data = self.get_serializer(answer, context=context).data
        except Exception:
            for file in stored_files:
                file.storage.delete(file.name)
            raise
        return Response(data, status=status.HTTP_201_CREATED)


class MyFAQAnswerList(PrivateAnswerResponse, generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = FAQAnswerSerializer
    pagination_class = FAQPagination

    def get_queryset(self):
        return (
            FAQAnswer.objects.filter(post=published_post(self), author=self.request.user)
            .exclude(moderation_status=FAQAnswer.Status.APPROVED).with_votes(self.request.user)
            .prefetch_related("attachments").order_by("-created_at", "id")
        )

    def get_serializer_context(self):
        return super().get_serializer_context() | {"public_files": False}


class PublishedAnswerDetail(PrivateAnswerResponse, generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = FAQAnswerSerializer

    def get_queryset(self):
        return FAQAnswer.objects.visible().with_votes(
            self.request.user, guest_voter(self.request),
        ).prefetch_related("attachments")
