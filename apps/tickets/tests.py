from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Role, User
from apps.directory.models import Section, Subsection, SupportAssignment, SupportTeam, TeamMembership, UniversitySystem
from apps.notifications.models import Notification


class TicketTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("0000000001", "Owner", role=Role.STUDENT)
        cls.stranger = User.objects.create_user("0000000002", "Stranger", role=Role.STUDENT)
        cls.supporter = User.objects.create_user("FIRST", "First", role=Role.SUPPORTER)
        cls.colleague = User.objects.create_user("SECOND", "Second", role=Role.SUPPORTER)
        cls.destination = User.objects.create_user("DEST", "Destination", role=Role.SUPPORTER)
        cls.admin = User.objects.create_user("ticket-admin", "Administrator", role=Role.ADMIN)
        cls.system = UniversitySystem.objects.create(slug="edu", name="Education")
        cls.section = Section.objects.create(system=cls.system, slug="old", name="Old")
        cls.other_section = Section.objects.create(system=cls.system, slug="new", name="New")
        cls.subsection = Subsection.objects.create(section=cls.other_section, slug="child", name="Child")
        cls.team = SupportTeam.objects.create(name="Old team")
        cls.other_team = SupportTeam.objects.create(name="New team")
        SupportAssignment.objects.create(team=cls.team, section=cls.section)
        SupportAssignment.objects.create(team=cls.other_team, subsection=cls.subsection)
        for team, supporter in [(cls.team, cls.supporter), (cls.team, cls.colleague), (cls.other_team, cls.destination)]:
            TeamMembership.objects.create(team=team, supporter=supporter)
        cls.list_url = reverse("ticket-list")
        cls.route = {"system_id": cls.system.id, "section_id": cls.section.id}

    def as_user(self, user):
        self.client.force_authenticate(user)

    def create(self, **fields):
        self.as_user(self.owner)
        response = self.client.post(self.list_url, {
            **self.route, "subject": "Access request", "body": "Original message", **fields,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def verify_hidden(self, user, ticket_id):
        self.as_user(user)
        for endpoint in ("detail", "messages", "history"):
            self.assertEqual(self.client.get(reverse("ticket-" + endpoint, args=[ticket_id])).status_code, 404)
        self.assertEqual(
            self.client.post(reverse("ticket-messages", args=[ticket_id]), {"body": "Invalid"}, format="json").status_code,
            404,
        )
        self.assertEqual(self.client.get(self.list_url).data["count"], 0)

    def test_group_scope_pagination_and_owner_isolation(self):
        ticket = self.create(priority="URGENT")
        another = self.create()
        self.assertNotEqual(ticket["ticket_number"], another["ticket_number"])
        self.assertIsNone(ticket["route"]["subsection"])
        self.assertEqual(Notification.objects.filter(recipient=self.supporter, event__ticket_id=ticket["id"]).count(), 1)
        self.verify_hidden(self.stranger, ticket["id"])
        self.verify_hidden(self.destination, ticket["id"])
        for user in (self.supporter, self.colleague, self.admin):
            self.as_user(user)
            self.assertEqual(self.client.get(reverse("ticket-detail", args=[ticket["id"]])).status_code, 200)
            result = self.client.get(self.list_url, {"priority": "URGENT", "q": ticket["ticket_number"]})
            self.assertEqual(result.data["count"], 1)
        result = self.client.get(self.list_url, {"page_size": 1, "ordering": "-priority"})
        self.assertEqual(result.data["results"][0]["id"], ticket["id"])
        self.assertIsNotNone(result.data["next"])

    def test_individual_scope_and_disabled_membership(self):
        ticket = self.create(assignee_id=self.supporter.id)
        self.verify_hidden(self.colleague, ticket["id"])
        self.as_user(self.supporter)
        detail = reverse("ticket-detail", args=[ticket["id"]])
        self.assertEqual(self.client.get(detail).status_code, 200)
        TeamMembership.objects.filter(supporter=self.supporter, team=self.team).update(is_active=False)
        self.verify_hidden(self.supporter, ticket["id"])
        self.as_user(self.admin)
        self.assertEqual(self.client.get(detail).status_code, 200)

    def test_reply_status_priority_close_and_events(self):
        ticket = self.create()
        endpoint = lambda name: reverse("ticket-" + name, args=[ticket["id"]])
        self.as_user(self.supporter)
        self.assertEqual(self.client.post(endpoint("priority"), {"priority": "HIGH"}, format="json").data["priority"], "HIGH")
        result = self.client.post(endpoint("messages"), {"body": "Please provide more information"}, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(self.client.get(endpoint("detail")).data["status"], "WAITING_FOR_STUDENT")
        self.as_user(self.owner)
        self.assertEqual(self.client.post(endpoint("messages"), {"body": "Here is the detail"}, format="json").status_code, 201)
        self.assertEqual(self.client.get(endpoint("detail")).data["status"], "IN_PROGRESS")
        for _ in range(2):
            self.assertEqual(self.client.post(endpoint("status"), {"status": "CLOSED"}, format="json").data["status"], "CLOSED")
        self.assertEqual(self.client.post(endpoint("messages"), {"body": "Too late"}, format="json").status_code, 403)
        events = [row["kind"] for row in self.client.get(endpoint("history")).data["results"]]
        self.assertEqual(events.count("CLOSED"), 1)
        self.assertEqual(events.count("STATUS_CHANGED"), 3)
        self.assertIn("PRIORITY_CHANGED", events)
        self.assertEqual(self.client.get(endpoint("messages")).data["count"], 3)

    def test_transfer_requires_eligible_destination_and_changes_visibility(self):
        ticket = self.create()
        transfer = reverse("ticket-transfer", args=[ticket["id"]])
        detail = reverse("ticket-detail", args=[ticket["id"]])
        payload = {
            "system_id": self.system.id, "section_id": self.other_section.id,
            "subsection_id": self.subsection.id, "reason": "Correct organizational destination",
        }
        self.as_user(self.owner)
        self.assertEqual(self.client.post(transfer, payload, format="json").status_code, 403)
        self.as_user(self.supporter)
        self.assertEqual(self.client.post(transfer, {**payload, "assignee_id": self.colleague.id}, format="json").status_code, 400)
        self.assertEqual(self.client.post(transfer, {**payload, "reason": ""}, format="json").status_code, 400)
        self.assertEqual(self.client.post(transfer, payload, format="json").status_code, 204)
        self.verify_hidden(self.supporter, ticket["id"])
        self.verify_hidden(self.colleague, ticket["id"])
        for user in (self.destination, self.owner, self.admin):
            self.as_user(user)
            self.assertEqual(self.client.get(detail).data["assigned_team"]["id"], str(self.other_team.id))
        self.assertTrue(Notification.objects.filter(recipient=self.destination, event__kind="TRANSFERRED").exists())
        history = self.client.get(reverse("ticket-history", args=[ticket["id"]])).data["results"]
        transferred = next(event for event in history if event["kind"] == "TRANSFERRED")
        self.assertEqual(transferred["data"]["from"]["team"]["id"], str(self.team.id))
