from django.conf import settings
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.attachments.downloads import private_file
from apps.attachments.validation import IMAGE_TYPES, MIME_TYPES, extension
from config.api_errors import ErrorSerializer

from .models import FAQAnswer, FAQAttachment, FAQPost


class FAQCoverView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={
        **{(200, value[0]): OpenApiTypes.BINARY for value in IMAGE_TYPES.values()},
        404: ErrorSerializer,
    })
    def get(self, request, slug):
        post = get_object_or_404(FAQPost.objects.published().exclude(cover_image=""), slug=slug)
        return private_file(post.cover_image, "", MIME_TYPES[extension(post.cover_image.name)], attachment=False)


class FAQAttachmentView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={
        **{(200, mime): OpenApiTypes.BINARY for mime in sorted(set(MIME_TYPES.values()))},
        404: ErrorSerializer,
    })
    def get(self, request, pk):
        attachment = get_object_or_404(FAQAttachment, pk=pk, answer__in=FAQAnswer.objects.visible())
        return private_file(attachment.file, attachment.file_name, attachment.mime_type, attachment=True)


class FAQUploadOptionsSerializer(serializers.Serializer):
    max_bytes = serializers.IntegerField(min_value=1)
    max_files = serializers.IntegerField(min_value=1)
    extensions = serializers.ListField(child=serializers.CharField())


class FAQUploadOptions(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=FAQUploadOptionsSerializer)
    def get(self, request):
        return Response({
            "max_bytes": settings.FAQ_MAX_ATTACHMENT_BYTES,
            "max_files": settings.FAQ_MAX_ATTACHMENTS,
            "extensions": list(MIME_TYPES),
        })
