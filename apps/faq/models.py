from uuid import uuid4

from django.db import models
from django.utils import timezone


class FAQCategory(models.Model):
    slug = models.SlugField(unique=True, allow_unicode=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "FAQ categories"

    def __str__(self):
        return self.name


class PostState(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    PUBLISHED = "PUBLISHED", "Published"
    HIDDEN = "HIDDEN", "Hidden"


class FAQPostQuerySet(models.QuerySet):
    def published(self):
        return self.filter(state=PostState.PUBLISHED, published_at__lte=timezone.now())


class FAQPost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    slug = models.SlugField(unique=True, max_length=160, allow_unicode=True)
    question = models.CharField(max_length=220)
    excerpt = models.CharField(max_length=360)
    body = models.TextField()
    category = models.ForeignKey(FAQCategory, on_delete=models.PROTECT, related_name="posts")
    state = models.CharField(max_length=9, choices=PostState, default=PostState.DRAFT)
    is_featured = models.BooleanField(default=False)
    featured_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = FAQPostQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at", "id"]
        indexes = [models.Index(fields=["state", "-published_at"])]
        constraints = [models.CheckConstraint(condition=~models.Q(slug="featured"), name="faq_post_slug_reserved")]

    def save(self, *args, **kwargs):
        if self.state == PostState.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "published_at"}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.question
