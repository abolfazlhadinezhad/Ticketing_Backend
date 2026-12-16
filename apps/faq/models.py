from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.models import Role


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


class FAQAnswerQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(
            moderation_status=FAQAnswer.Status.APPROVED, post__in=FAQPost.objects.published(),
        )

    def with_votes(self, user):
        viewer_has_voted = models.Value(False)
        if user.is_authenticated:
            viewer_has_voted = models.Exists(FAQVote.objects.filter(answer=models.OuterRef("pk"), user=user))
        return self.annotate(vote_count=models.Count("votes"), viewer_has_voted=viewer_has_voted)


class FAQAnswer(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        HIDDEN = "HIDDEN", "Hidden"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    post = models.ForeignKey(FAQPost, on_delete=models.CASCADE, related_name="answers")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    author_display_name = models.CharField(max_length=150, editable=False)
    author_kind = models.CharField(
        max_length=12, choices=[(Role.STUDENT, "Student"), (Role.SUPPORTER, "Supporter")], editable=False,
    )
    is_official = models.BooleanField(default=False, editable=False)
    body = models.TextField()
    moderation_status = models.CharField(max_length=8, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = FAQAnswerQuerySet.as_manager()

    class Meta:
        ordering = ["-is_official", "-created_at", "id"]
        indexes = [models.Index(fields=["post", "moderation_status", "-created_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(author_kind=Role.SUPPORTER, is_official=True)
                | models.Q(author_kind=Role.STUDENT, is_official=False),
                name="faq_answer_official_supporters_only",
            ),
        ]

    def __str__(self):
        return f"{self.author_display_name} · {self.post}"


class FAQVote(models.Model):
    answer = models.ForeignKey(FAQAnswer, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["answer", "user"], name="faq_vote_once_per_user")]
