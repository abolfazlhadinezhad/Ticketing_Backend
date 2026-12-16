from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef

from apps.accounts.models import Role
from config.api_errors import RequestError

from .models import Section, Subsection, SupportAssignment, TeamMembership


def active_memberships():
    return TeamMembership.objects.filter(
        is_active=True, team__is_active=True, supporter__is_active=True, supporter__role=Role.SUPPORTER,
    )


def effective_assignments(section, subsection):
    assignments = SupportAssignment.objects.filter(ended_at__isnull=True).filter(
        Exists(active_memberships().filter(team_id=OuterRef("team_id"))),
    )
    if subsection:
        specific = assignments.filter(subsection=subsection)
        if specific.exists():
            return specific
    return assignments.filter(section=section)


def validate_route(system_id, section_id, subsection_id=None):
    try:
        section = Section.objects.select_related("system").get(
            pk=section_id, system_id=system_id, is_active=True, system__is_active=True,
        )
        subsection = None
        if subsection_id is not None:
            subsection = Subsection.objects.get(pk=subsection_id, section=section, is_active=True)
    except (Section.DoesNotExist, Subsection.DoesNotExist) as exc:
        raise RequestError(400, "invalid_route", "The chosen university route is not active or valid.") from exc
    return section, subsection


def eligible_supporters(section, subsection):
    team_ids = effective_assignments(section, subsection).values("team_id")
    memberships = active_memberships().filter(team_id__in=team_ids, supporter_id=OuterRef("pk"))
    return get_user_model().objects.filter(Exists(memberships)).order_by("display_name", "id")


def resolve_assignment(section, subsection, assignee_id=None):
    assignments = effective_assignments(section, subsection)
    if assignee_id is not None:
        assignments = assignments.filter(
            Exists(active_memberships().filter(team_id=OuterRef("team_id"), supporter_id=assignee_id)),
        )
    assignment = assignments.select_related("team").first()
    if assignment is None:
        code = "invalid_assignee" if assignee_id else "route_unavailable"
        raise RequestError(400, code, "No eligible assignment exists for the chosen route.")
    return assignment.team
