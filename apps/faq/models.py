from uuid import uuid4

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.db import models, router, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from apps.accounts.models import Role

from .file_validation import attachment_path, cover_path, validate_cover


class FAQCategory(models.Model):
    slug = models.SlugField("نامک", unique=True, allow_unicode=True)
    name = models.CharField("نام", max_length=100, unique=True)

    class Meta:
        verbose_name = "دستهٔ پرسش‌های متداول"
        verbose_name_plural = "دسته‌های پرسش‌های متداول"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PostState(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    PUBLISHED = "PUBLISHED", _("Published")
    HIDDEN = "HIDDEN", _("Hidden")


class FAQPostQuerySet(models.QuerySet):
    def published(self):
        return self.filter(state=PostState.PUBLISHED, published_at__lte=timezone.now())


class FAQPost(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    slug = models.SlugField("نامک", unique=True, max_length=160, allow_unicode=True)
    question = models.CharField("پرسش", max_length=220)
    excerpt = models.CharField("خلاصه", max_length=360)
    body = models.TextField("متن")
    category = models.ForeignKey(FAQCategory, on_delete=models.PROTECT, related_name="posts", verbose_name="دسته‌بندی")
    state = models.CharField("وضعیت", max_length=9, choices=PostState, default=PostState.DRAFT)
    is_featured = models.BooleanField("منتخب", default=False)
    featured_order = models.PositiveIntegerField("ترتیب نمایش", default=0)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)
    published_at = models.DateTimeField("زمان انتشار", null=True, blank=True, editable=False)
    cover_image = models.FileField("تصویر روی جلد", upload_to=cover_path, validators=[validate_cover], blank=True)

    objects = FAQPostQuerySet.as_manager()

    class Meta:
        verbose_name = "پرسش متداول"
        verbose_name_plural = "پرسش‌های متداول"
        ordering = ["-published_at", "id"]
        indexes = [models.Index(fields=["state", "-published_at"])]
        constraints = [models.CheckConstraint(condition=~models.Q(slug="featured"), name="faq_post_slug_reserved")]

    def save(self, *args, **kwargs):
        if self.state == PostState.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "published_at"}
        update_fields = kwargs.get("update_fields")
        if self._state.adding or (update_fields is not None and "cover_image" not in update_fields):
            return super().save(*args, **kwargs)
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)
        with transaction.atomic(using=using):
            previous = type(self).objects.using(using).select_for_update().filter(pk=self.pk)
            old_name = previous.values_list("cover_image", flat=True).first()
            super().save(*args, **kwargs)
            if old_name and old_name != self.cover_image.name:
                transaction.on_commit(lambda: self.cover_image.storage.delete(old_name), using=using, robust=True)

    def __str__(self):
        return self.question


class FAQAnswerQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(
            moderation_status=FAQAnswer.Status.APPROVED, post__in=FAQPost.objects.published(),
        )

    def with_votes(self, user, guest=None):
        viewer_has_voted = models.Value(False)
        if user.is_authenticated:
            viewer_has_voted = models.Exists(FAQVote.objects.filter(answer=models.OuterRef("pk"), user=user))
        elif guest:
            viewer_has_voted = models.Exists(FAQVote.objects.filter(answer=models.OuterRef("pk"), guest=guest))
        return self.annotate(vote_count=models.Count("votes"), viewer_has_voted=viewer_has_voted)


class FAQAnswer(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        APPROVED = "APPROVED", _("Approved")
        REJECTED = "REJECTED", _("Rejected")
        HIDDEN = "HIDDEN", _("Hidden")

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    post = models.ForeignKey(FAQPost, on_delete=models.CASCADE, related_name="answers", verbose_name="پرسش")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False, verbose_name="نویسنده")
    author_display_name = models.CharField("نام نمایشی نویسنده", max_length=150, editable=False)
    author_kind = models.CharField("نقش نویسنده",
        max_length=12, choices=[(Role.STUDENT, Role.STUDENT.label), (Role.SUPPORTER, Role.SUPPORTER.label)], editable=False,
    )
    is_official = models.BooleanField("رسمی", default=False, editable=False)
    body = models.TextField("متن")
    moderation_status = models.CharField("وضعیت بررسی", max_length=8, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    objects = FAQAnswerQuerySet.as_manager()

    class Meta:
        verbose_name = "پاسخ"
        verbose_name_plural = "پاسخ‌ها"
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
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, verbose_name="کاربر")
    guest = models.UUIDField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["answer", "user"], name="faq_vote_once_per_user"),
            models.UniqueConstraint(fields=["answer", "guest"], name="faq_vote_once_per_guest"),
            models.CheckConstraint(
                condition=models.Q(user__isnull=False, guest__isnull=True)
                | models.Q(user__isnull=True, guest__isnull=False),
                name="faq_vote_one_identity",
            ),
        ]


class FAQAttachment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    answer = models.ForeignKey(FAQAnswer, on_delete=models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to=attachment_path)
    file_name = models.CharField(max_length=120)
    mime_type = models.CharField("نوع فایل", max_length=40)
    size = models.PositiveIntegerField("حجم")
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)

    class Meta:
        verbose_name = "پیوست"
        verbose_name_plural = "پیوست‌ها"
        ordering = ["created_at", "id"]


@receiver(post_delete, sender=FAQAttachment)
@receiver(post_delete, sender=FAQPost)
def remove_faq_file(sender, instance, using, **kwargs):
    field = instance.file if sender is FAQAttachment else instance.cover_image
    if field:
        transaction.on_commit(lambda: field.storage.delete(field.name), using=using, robust=True)
