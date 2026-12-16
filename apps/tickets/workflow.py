from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Role
from apps.directory.routing import active_memberships, resolve_assignment, validate_route
from apps.notifications.models import Notification
from config.api_errors import RequestError

from .models import Status, Ticket, TicketEvent, TicketMessage


TRANSITIONS = {
    Status.OPEN: [Status.IN_PROGRESS, Status.WAITING_FOR_STUDENT, Status.RESOLVED],
    Status.IN_PROGRESS: [Status.WAITING_FOR_STUDENT, Status.RESOLVED],
    Status.WAITING_FOR_STUDENT: [Status.IN_PROGRESS, Status.RESOLVED],
    Status.RESOLVED: [Status.IN_PROGRESS, Status.CLOSED],
    Status.CLOSED: [],
}
CONVERSATION = {Status.OPEN, Status.IN_PROGRESS, Status.WAITING_FOR_STUDENT}


def can_view_internal(ticket, user):
    return (user.role == Role.ADMIN and user.is_staff) or (
        user.role == Role.SUPPORTER and ticket.created_by_id != user.pk
    )


def allowed_actions(ticket, user):
    owner = ticket.created_by_id == user.pk
    admin = user.role == Role.ADMIN and user.is_staff
    staff = can_view_internal(ticket, user)
    actions = []
    if ticket.status != Status.CLOSED:
        if ticket.status in CONVERSATION:
            actions.append("REPLY")
            if staff:
                actions.append("ADD_NOTE")
        if owner:
            actions.append("CLOSE")
        if staff:
            actions.extend(["CHANGE_STATUS", "CHANGE_PRIORITY", "TRANSFER"])
        if admin:
            actions.append("ASSIGN")
    elif owner and user.role == Role.STUDENT:
        actions.append("FEEDBACK")
        if ticket.handling_cycle < 3:
            actions.append("REOPEN")
    return actions


def require_action(ticket, user, action):
    if action not in allowed_actions(ticket, user):
        raise PermissionDenied()


def label(item):
    return {"id": str(item.pk), "name": item.name} if item else None


def route_snapshot(ticket):
    return {
        "system": label(ticket.section.system), "section": label(ticket.section),
        "subsection": label(ticket.subsection), "team": label(ticket.assigned_team),
        "assignee": (
            {"id": str(ticket.assignee_id), "display_name": ticket.assignee.display_name}
            if ticket.assignee_id else None
        ),
    }


def record(ticket, actor, kind, data=None, notify=None, *, internal=False):
    event = TicketEvent.objects.create(ticket=ticket, actor=actor, kind=kind, data=data or {}, is_internal=internal)
    if notify:
        recipients = set()
        if notify in {"owner", "both"}:
            if ticket.created_by.is_active:
                recipients.add(ticket.created_by_id)
        if notify in {"team", "both"}:
            members = active_memberships().filter(team_id=ticket.assigned_team_id)
            if ticket.assignee_id:
                members = members.filter(supporter_id=ticket.assignee_id)
            recipients.update(members.values_list("supporter_id", flat=True))
        recipients.discard(actor.pk)
        Notification.objects.bulk_create(
            Notification(recipient_id=recipient, event=event, kind=kind, title="به‌روزرسانی تیکت")
            for recipient in recipients
        )
    return event


def determine_destination(data):
    section, subsection = validate_route(data["system_id"], data["section_id"], data.get("subsection_id"))
    assignee = data.get("assignee_id")
    return section, subsection, resolve_assignment(section, subsection, assignee), assignee


def initial_ticket(actor, data):
    if actor.role not in {Role.STUDENT, Role.SUPPORTER}:
        raise PermissionDenied()
    section, subsection, team, assignee = determine_destination(data)
    ticket = Ticket.objects.create(
        created_by=actor, section=section, subsection=subsection, assigned_team=team, assignee_id=assignee,
        subject=data["subject"], priority=data["priority"],
    )
    record(ticket, actor, TicketEvent.Kind.CREATED, route_snapshot(ticket))
    record(ticket, actor, TicketEvent.Kind.ASSIGNMENT_CHANGED, {"from": None, "to": route_snapshot(ticket)}, notify="team")
    return ticket


def change_status(ticket, actor, status):
    if ticket.status == Status.CLOSED and status == Status.CLOSED and ticket.created_by_id == actor.pk:
        return
    owner_close = ticket.created_by_id == actor.pk and status == Status.CLOSED
    require_action(ticket, actor, "CLOSE" if owner_close else "CHANGE_STATUS")
    if status == ticket.status:
        return
    if not owner_close and status not in TRANSITIONS[ticket.status]:
        raise RequestError(409, "invalid_transition", "This status change is not allowed.")
    apply_status(ticket, actor, status, notify="team" if owner_close else "owner")


def apply_status(ticket, actor, status, *, notify=None):
    previous = ticket.status
    ticket.status = status
    ticket.closed_at = timezone.now() if status == Status.CLOSED else None
    ticket.save(update_fields=["status", "closed_at", "updated_at"])
    data = {"from": previous, "to": status}
    record(ticket, actor, TicketEvent.Kind.STATUS_CHANGED, data, notify=notify)
    if status == Status.CLOSED:
        record(ticket, actor, TicketEvent.Kind.CLOSED, {**route_snapshot(ticket), "cycle": ticket.handling_cycle})


def add_message(ticket, actor, body, *, initial=False, internal=False):
    owner = ticket.created_by_id == actor.pk
    if not initial:
        require_action(ticket, actor, "ADD_NOTE" if internal else "REPLY")
    kind = TicketMessage.Kind.OWNER if owner else (
        TicketMessage.Kind.ADMIN if actor.role == Role.ADMIN else TicketMessage.Kind.SUPPORT
    )
    message = ticket.messages.create(author=actor, author_kind=kind, body=body, is_internal=internal)
    if internal:
        record(ticket, actor, TicketEvent.Kind.MESSAGE_ADDED, {"message_id": str(message.pk)}, internal=True)
        return message
    if not initial:
        if owner and ticket.status == Status.WAITING_FOR_STUDENT:
            apply_status(ticket, actor, Status.IN_PROGRESS)
        elif not owner and ticket.status in {Status.OPEN, Status.IN_PROGRESS}:
            apply_status(ticket, actor, Status.WAITING_FOR_STUDENT)
        ticket.save(update_fields=["updated_at"])
    record(ticket, actor, TicketEvent.Kind.MESSAGE_ADDED, {"message_id": str(message.pk)},
           notify=None if initial else ("team" if owner else "owner"))
    return message


def change_priority(ticket, actor, priority):
    require_action(ticket, actor, "CHANGE_PRIORITY")
    if ticket.priority != priority:
        previous = ticket.priority
        ticket.priority = priority
        ticket.save(update_fields=["priority", "updated_at"])
        record(ticket, actor, TicketEvent.Kind.PRIORITY_CHANGED, {"from": previous, "to": priority})


def transfer(ticket, actor, data):
    require_action(ticket, actor, "TRANSFER")
    section, subsection, team, assignee = determine_destination(data)
    previous = route_snapshot(ticket)
    ticket.section, ticket.subsection, ticket.assigned_team, ticket.assignee_id = section, subsection, team, assignee
    current = route_snapshot(ticket)
    if previous != current:
        ticket.save(update_fields=["section", "subsection", "assigned_team", "assignee", "updated_at"])
        record(ticket, actor, TicketEvent.Kind.TRANSFERRED, {
            "from": previous, "to": current, "reason": data["reason"],
        }, notify="both")


def assign(ticket, actor, assignee_id):
    require_action(ticket, actor, "ASSIGN")
    if assignee_id and not active_memberships().filter(team_id=ticket.assigned_team_id, supporter_id=assignee_id).exists():
        raise RequestError(400, "invalid_assignee", "The chosen supporter is not an active member of this team.")
    if ticket.assignee_id != assignee_id:
        previous = route_snapshot(ticket)
        ticket.assignee_id = assignee_id
        ticket.save(update_fields=["assignee", "updated_at"])
        record(ticket, actor, TicketEvent.Kind.ASSIGNMENT_CHANGED, {"from": previous, "to": route_snapshot(ticket)}, notify="both")
