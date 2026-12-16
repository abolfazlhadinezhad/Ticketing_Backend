from rest_framework import serializers

from .models import FAQCategory, FAQPost


class FAQCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQCategory
        fields = ("slug", "name")


class FAQPostSerializer(serializers.ModelSerializer):
    category = FAQCategorySerializer(read_only=True)

    class Meta:
        model = FAQPost
        fields = ("id", "slug", "question", "excerpt", "category", "published_at", "is_featured")


class FAQPostDetailSerializer(FAQPostSerializer):
    class Meta(FAQPostSerializer.Meta):
        fields = (*FAQPostSerializer.Meta.fields, "body")
