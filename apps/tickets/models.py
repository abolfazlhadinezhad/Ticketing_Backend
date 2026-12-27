from uuid import uuid4

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.accounts.models import Role
from apps.directory.routing import active_memberships


def ticket_number():
    return "TK-" + uuid4().hex[:16].upper()


class Priority(models.TextChoices):
    LOW = "LOW", _("Low")
    NORMAL = "NORMAL", _("Normal")
    HIGH = "HIGH", _("High")
    URGENT = "URGENT", _("Urgent")


class Status(models.TextChoices):
    OPEN = "OPEN", _("Open")
    IN_PROGRESS = "IN_PROGRESS", _("In progress")
    WAITING_FOR_STUDENT = "WAITING_FOR_STUDENT", _("Waiting for student")
    RESOLVED = "RESOLVED", _("Resolved")
    CLOSED = "CLOSED", _("Closed")


class TicketQuerySet(models.QuerySet):
    def visible_to(self, user):
        if not user.is_authenticated or not user.is_active:
            return self.none()
        if user.role == Role.ADMIN and user.is_staff:
            return self
        owned = models.Q(created_by_id=user.pk)
        if user.role == Role.SUPPORTER:
            member = active_memberships().filter(team_id=models.OuterRef("assigned_team_id"), supporter_id=user.pk)
            eligible = models.Q(assignee__isnull=True) | models.Q(assignee_id=user.pk)
            return self.filter(owned | (eligible & models.Q(models.Exists(member))))
        return self.filter(owned) if user.role == Role.STUDENT else self.none()


class Ticket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    ticket_number = models.CharField("شمارهٔ تیکت", max_length=19, unique=True, default=ticket_number, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="created_tickets", verbose_name="ثبت‌کننده")
    subject = models.CharField("موضوع", max_length=200)
    section = models.ForeignKey("directory.Section", models.PROTECT, verbose_name="بخش")
    subsection = models.ForeignKey("directory.Subsection", models.PROTECT, null=True, blank=True, verbose_name="زیربخش")
    assigned_team = models.ForeignKey("directory.SupportTeam", models.PROTECT, verbose_name="تیم مسئول")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="assigned_tickets", null=True, blank=True, verbose_name="مسئول رسیدگی")
    priority = models.CharField("اولویت", max_length=6, choices=Priority, default=Priority.NORMAL)
    status = models.CharField("وضعیت", max_length=19, choices=Status, default=Status.OPEN)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)
    closed_at = models.DateTimeField("زمان بسته شدن", null=True, blank=True)
    handling_cycle = models.PositiveSmallIntegerField("دورهٔ رسیدگی", default=1)

    objects = TicketQuerySet.as_manager()

    class Meta:
        verbose_name = "تیکت"
        verbose_name_plural = "تیکت‌ها"
        ordering = ["-updated_at", "id"]
        indexes = [
            models.Index(fields=["created_by", "-updated_at"]),
            models.Index(fields=["assigned_team", "status", "-updated_at"]),
            models.Index(fields=["assignee", "-updated_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status=Status.CLOSED, closed_at__isnull=False)
                | (~models.Q(status=Status.CLOSED) & models.Q(closed_at__isnull=True)),
                name="ticket_closed_time_matches_status",
            ),
        ]

    def __str__(self):
        return f"{self.ticket_number} · {self.subject}"


class TicketMessage(models.Model):
    def __str__(self):
        return f"{self.ticket.ticket_number} · {self.author}"

    class Kind(models.TextChoices):
        OWNER = "OWNER", _("Owner")
        SUPPORT = "SUPPORT", _("Support")
        ADMIN = "ADMIN", _("Administrator")

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="messages", verbose_name="تیکت")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, verbose_name="نویسنده")
    author_kind = models.CharField("نقش نویسنده", max_length=7, choices=Kind)
    body = models.TextField("متن")
    # Retain this marker to keep legacy notes out of public conversations.
    is_internal = models.BooleanField("داخلی", default=False)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        verbose_name = "پیام تیکت"
        verbose_name_plural = "پیام‌های تیکت"
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["ticket", "created_at"])]


class MessageRead(models.Model):
    def __str__(self):
        return f"{self.reader} · {self.message.ticket.ticket_number}"

    message = models.ForeignKey(TicketMessage, models.CASCADE, related_name="reads", verbose_name="پیام")
    reader = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, verbose_name="مشاهده‌کننده")
    read_at = models.DateTimeField("زمان مشاهده", auto_now_add=True)

    class Meta:
        verbose_name = "رسید مشاهده"
        verbose_name_plural = "رسیدهای مشاهده"
        constraints = [models.UniqueConstraint(fields=["message", "reader"], name="ticket_message_read_once")]


class TicketEvent(models.Model):
    def __str__(self):
        return f"{self.ticket.ticket_number} · {self.get_kind_display()}"

    class Kind(models.TextChoices):
        CREATED = "CREATED", _("Created")
        ASSIGNMENT_CHANGED = "ASSIGNMENT_CHANGED", _("Assignment changed")
        MESSAGE_ADDED = "MESSAGE_ADDED", _("Message added")
        PRIORITY_CHANGED = "PRIORITY_CHANGED", _("Priority changed")
        STATUS_CHANGED = "STATUS_CHANGED", _("Status changed")
        TRANSFERRED = "TRANSFERRED", _("Transferred")
        CLOSED = "CLOSED", _("Closed")
        REOPENED = "REOPENED", _("Reopened")
        ATTACHMENT_REMOVED = "ATTACHMENT_REMOVED", _("Attachment removed")

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="events", verbose_name="تیکت")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True, verbose_name="انجام‌دهنده")
    kind = models.CharField("نوع", max_length=18, choices=Kind)
    data = models.JSONField("داده‌ها", default=dict)
    # Retain this marker to keep legacy note events out of public history.
    is_internal = models.BooleanField("داخلی", default=False)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)

    class Meta:
        verbose_name = "رویداد تیکت"
        verbose_name_plural = "رویدادهای تیکت"
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["ticket", "created_at"])]


class TicketAttachment(models.Model):
    def __str__(self):
        return self.original_name

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    message = models.ForeignKey(TicketMessage, models.CASCADE, related_name="attachments", verbose_name="پیام")
    file = models.FileField(upload_to="tickets/attachments/")
    original_name = models.CharField("نام فایل", max_length=120)
    content_type = models.CharField("نوع فایل", max_length=100)
    size_bytes = models.PositiveIntegerField("حجم به بایت")
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)

    class Meta:
        verbose_name = "پیوست تیکت"
        verbose_name_plural = "پیوست‌های تیکت"
        ordering = ["created_at", "id"]


class TicketFeedback(models.Model):
    def __str__(self):
        return f"{self.ticket.ticket_number} · {self.rating}"

    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="feedback_entries", verbose_name="تیکت")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+", verbose_name="دانشجو")
    team = models.ForeignKey("directory.SupportTeam", models.PROTECT, verbose_name="تیم")
    supporter = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+", verbose_name="پشتیبان")
    cycle = models.PositiveSmallIntegerField("دورهٔ رسیدگی")
    rating = models.PositiveSmallIntegerField("امتیاز")
    comment = models.TextField("نظر", blank=True)
    tags = models.JSONField("برچسب‌ها", default=list)
    active = models.BooleanField("فعال", default=True)
    created_at = models.DateTimeField("زمان ایجاد", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        verbose_name = "بازخورد تیکت"
        verbose_name_plural = "بازخوردهای تیکت"
        ordering = ["-cycle"]
        constraints = [
            models.UniqueConstraint(fields=["ticket", "cycle"], name="ticket_feedback_per_cycle"),
            models.UniqueConstraint(fields=["ticket"], condition=models.Q(active=True), name="ticket_feedback_one_active"),
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="ticket_feedback_rating_range"),
        ]


@receiver(post_delete, sender=TicketAttachment)
def remove_ticket_file(sender, instance, using, **kwargs):
    if instance.file:
        storage, name = instance.file.storage, instance.file.name
        transaction.on_commit(lambda: storage.delete(name), using=using, robust=True)


class SavedReply(models.Model):
    def __str__(self):
        return self.title

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, null=True, blank=True, verbose_name="مالک")
    team = models.ForeignKey("directory.SupportTeam", models.PROTECT, null=True, blank=True, verbose_name="تیم")
    title = models.CharField("عنوان", max_length=150)
    category = models.CharField("دسته‌بندی", max_length=80, blank=True)
    body = models.CharField("متن", max_length=10000)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        verbose_name = "پاسخ آماده"
        verbose_name_plural = "پاسخ‌های آماده"
        ordering = ["category", "title", "id"]
        constraints = [models.CheckConstraint(
            condition=models.Q(owner__isnull=False, team__isnull=True) | models.Q(owner__isnull=True, team__isnull=False),
            name="saved_reply_one_owner",
        )]
