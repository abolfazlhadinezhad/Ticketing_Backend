from django.conf import settings
from django.db import transaction

from apps.directory.routing import active_memberships
from .models import Notification


LABELS = {
    "CREATED": "تیکت جدید ثبت شد", "MESSAGE_ADDED": "پیام جدید دریافت شد",
    "STATUS_CHANGED": "وضعیت تیکت تغییر کرد", "PRIORITY_CHANGED": "اولویت تیکت تغییر کرد",
    "TRANSFERRED": "تیکت منتقل شد", "ASSIGNMENT_CHANGED": "تخصیص تیکت تغییر کرد",
    "CLOSED": "تیکت بسته شد", "REOPENED": "تیکت دوباره باز شد",
}


def notify_event(event, ticket, actor, target):
    recipients = set()
    if target in {"owner", "both"} and ticket.created_by.is_active:
        recipients.add(ticket.created_by_id)
    if target in {"team", "both"}:
        members = active_memberships().filter(team_id=ticket.assigned_team_id)
        if ticket.assignee_id:
            members = members.filter(supporter_id=ticket.assignee_id)
        recipients.update(members.values_list("supporter_id", flat=True))
    recipients.discard(actor.pk)
    if not recipients:
        return
    Notification.objects.bulk_create(
        Notification(recipient_id=recipient, event=event, kind=event.kind, title=LABELS[event.kind])
        for recipient in recipients
    )
    if settings.DEBUG:
        transaction.on_commit(lambda: print(f"Notification {event.kind}: {len(recipients)} recipient(s)", flush=True))
