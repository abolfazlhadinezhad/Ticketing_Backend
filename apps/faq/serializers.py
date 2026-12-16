from rest_framework import serializers

from .models import FAQAnswer, FAQCategory, FAQPost


class FAQCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQCategory
        fields = ("slug", "name")


class FAQPostSerializer(serializers.ModelSerializer):
    category = FAQCategorySerializer(read_only=True)
    answer_count = serializers.IntegerField(read_only=True)
    has_official_answer = serializers.BooleanField(read_only=True)

    class Meta:
        model = FAQPost
        fields = (
            "id", "slug", "question", "excerpt", "category", "published_at",
            "is_featured", "answer_count", "has_official_answer",
        )


class FAQPostDetailSerializer(FAQPostSerializer):
    class Meta(FAQPostSerializer.Meta):
        fields = (*FAQPostSerializer.Meta.fields, "body")


class FAQAnswerSerializer(serializers.ModelSerializer):
    viewer_is_author = serializers.SerializerMethodField()
    viewer_has_voted = serializers.BooleanField(read_only=True, default=False)
    vote_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = FAQAnswer
        fields = (
            "id", "author_display_name", "author_kind", "is_official", "body",
            "moderation_status", "viewer_is_author", "viewer_has_voted", "vote_count", "created_at", "updated_at",
        )

    def get_viewer_is_author(self, answer) -> bool:
        request = self.context.get("request")
        return bool(request and request.user.is_authenticated and request.user.pk == answer.author_id)
