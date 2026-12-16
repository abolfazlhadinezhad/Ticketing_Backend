from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User

from .models import Section, Subsection, SupportAssignment, SupportTeam, TeamMembership, UniversitySystem
from .routing import resolve_assignment


class CatalogTests(APITestCase):
    def test_active_catalog_and_assignment_precedence(self):
        system = UniversitySystem.objects.create(slug="edu", name="Education")
        section = Section.objects.create(system=system, slug="registration", name="Registration")
        subsection = Subsection.objects.create(section=section, slug="credits", name="Credits")
        other = UniversitySystem.objects.create(slug="disabled", name="Hidden", is_active=False)
        team = SupportTeam.objects.create(name="First")
        special = SupportTeam.objects.create(name="Special")
        supporter = User.objects.create_user("MEMBER", "Member", role=Role.SUPPORTER)
        other_supporter = User.objects.create_user("OTHER", "Other", role=Role.SUPPORTER)
        TeamMembership.objects.create(team=team, supporter=supporter)
        TeamMembership.objects.create(team=special, supporter=supporter)
        TeamMembership.objects.create(team=special, supporter=other_supporter)
        SupportAssignment.objects.create(team=team, section=section)
        specific = SupportAssignment.objects.create(team=special, subsection=subsection)
        self.assertEqual(self.client.get(reverse("catalog-systems")).status_code, 401)
        self.client.force_authenticate(supporter)
        self.assertEqual(self.client.get(reverse("catalog-systems")).data["results"][0]["id"], str(system.id))
        self.assertEqual(self.client.get(reverse("catalog-sections"), {"system_id": other.id}).data["count"], 0)
        data = {"system_id": system.id, "section_id": section.id, "subsection_id": subsection.id}
        people = self.client.get(reverse("catalog-assignees"), data).data["results"]
        self.assertEqual([person["display_name"] for person in people], ["Member", "Other"])
        self.assertEqual(resolve_assignment(section, subsection), special)
        specific.ended_at = timezone.now()
        specific.save()
        self.assertEqual(resolve_assignment(section, subsection), team)
        self.assertEqual(self.client.get(reverse("catalog-assignees"), data).data["count"], 1)
