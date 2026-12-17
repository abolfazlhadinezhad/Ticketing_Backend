from uuid import uuid4

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from apps.accounts.models import Role
from apps.directory.routing import active_memberships


def ticket_number():
    return "TK-" + uuid4().hex[:16].upper()


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    NORMAL = "NORMAL", "Normal"
    HIGH = "HIGH", "High"
    URGENT = "URGENT", "Urgent"


class Status(models.TextChoices):
    OPEN = "OPEN", "Open"
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    WAITING_FOR_STUDENT = "WAITING_FOR_STUDENT", "Waiting for student"
    RESOLVED = "RESOLVED", "Resolved"
    CLOSED = "CLOSED", "Closed"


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
    ticket_number = models.CharField(max_length=19, unique=True, default=ticket_number, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="created_tickets")
    subject = models.CharField(max_length=200)
    section = models.ForeignKey("directory.Section", models.PROTECT)
    subsection = models.ForeignKey("directory.Subsection", models.PROTECT, null=True, blank=True)
    assigned_team = models.ForeignKey("directory.SupportTeam", models.PROTECT)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="assigned_tickets", null=True, blank=True)
    priority = models.CharField(max_length=6, choices=Priority, default=Priority.NORMAL)
    status = models.CharField(max_length=19, choices=Status, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    handling_cycle = models.PositiveSmallIntegerField(default=1)

    objects = TicketQuerySet.as_manager()

    class Meta:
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
    class Kind(models.TextChoices):
        OWNER = "OWNER", "Owner"
        SUPPORT = "SUPPORT", "Support"
        ADMIN = "ADMIN", "Administrator"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT)
    author_kind = models.CharField(max_length=7, choices=Kind)
    body = models.TextField()
    # Retain this marker to keep legacy notes out of public conversations.
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["ticket", "created_at"])]


class MessageRead(models.Model):
    message = models.ForeignKey(TicketMessage, models.CASCADE, related_name="reads")
    reader = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["message", "reader"], name="ticket_message_read_once")]


class TicketEvent(models.Model):
    class Kind(models.TextChoices):
        CREATED = "CREATED", "Created"
        ASSIGNMENT_CHANGED = "ASSIGNMENT_CHANGED", "Assignment changed"
        MESSAGE_ADDED = "MESSAGE_ADDED", "Message added"
        PRIORITY_CHANGED = "PRIORITY_CHANGED", "Priority changed"
        STATUS_CHANGED = "STATUS_CHANGED", "Status changed"
        TRANSFERRED = "TRANSFERRED", "Transferred"
        CLOSED = "CLOSED", "Closed"
        REOPENED = "REOPENED", "Reopened"
        ATTACHMENT_REMOVED = "ATTACHMENT_REMOVED", "Attachment removed"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, models.SET_NULL, null=True)
    kind = models.CharField(max_length=18, choices=Kind)
    data = models.JSONField(default=dict)
    # Retain this marker to keep legacy note events out of public history.
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["ticket", "created_at"])]


class TicketAttachment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    message = models.ForeignKey(TicketMessage, models.CASCADE, related_name="attachments")
    file = models.FileField(upload_to="tickets/attachments/")
    original_name = models.CharField(max_length=120)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class TicketFeedback(models.Model):
    ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="feedback_entries")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    team = models.ForeignKey("directory.SupportTeam", models.PROTECT)
    supporter = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+")
    cycle = models.PositiveSmallIntegerField()
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True)
    tags = models.JSONField(default=list)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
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
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, null=True, blank=True)
    team = models.ForeignKey("directory.SupportTeam", models.PROTECT, null=True, blank=True)
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=80, blank=True)
    body = models.CharField(max_length=10000)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "title", "id"]
        constraints = [models.CheckConstraint(
            condition=models.Q(owner__isnull=False, team__isnull=True) | models.Q(owner__isnull=True, team__isnull=False),
            name="saved_reply_one_owner",
        )]
