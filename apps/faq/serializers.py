from django.urls import reverse
from rest_framework import serializers

from .models import FAQAnswer, FAQAttachment, FAQCategory, FAQPost


class FAQCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQCategory
        fields = ("slug", "name")


class FAQPostSerializer(serializers.ModelSerializer):
    category = FAQCategorySerializer(read_only=True)
    answer_count = serializers.IntegerField(read_only=True)
    has_official_answer = serializers.BooleanField(read_only=True)
    cover_image = serializers.SerializerMethodField()

    class Meta:
        model = FAQPost
        fields = (
            "id", "slug", "question", "excerpt", "category", "published_at",
            "is_featured", "answer_count", "has_official_answer", "cover_image",
        )

    def get_cover_image(self, post) -> str | None:
        return reverse("faq-cover", args=[post.slug]) if post.cover_image else None


class FAQPostDetailSerializer(FAQPostSerializer):
    class Meta(FAQPostSerializer.Meta):
        fields = (*FAQPostSerializer.Meta.fields, "body")


class FAQAttachmentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = FAQAttachment
        fields = ("id", "file_name", "mime_type", "size", "download_url")

    def get_download_url(self, attachment) -> str | None:
        if self.context.get("public_files", True):
            return reverse("faq-attachment", args=[attachment.pk])
        return None


class FAQAnswerSerializer(serializers.ModelSerializer):
    viewer_is_author = serializers.SerializerMethodField()
    viewer_has_voted = serializers.BooleanField(read_only=True, default=False)
    vote_count = serializers.IntegerField(read_only=True, default=0)
    attachments = FAQAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = FAQAnswer
        fields = (
            "id", "author_display_name", "author_kind", "is_official", "body",
            "moderation_status", "viewer_is_author", "viewer_has_voted", "vote_count",
            "attachments", "created_at", "updated_at",
        )

    def get_viewer_is_author(self, answer) -> bool:
        request = self.context.get("request")
        return bool(request and request.user.is_authenticated and request.user.pk == answer.author_id)
