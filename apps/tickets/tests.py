from io import BytesIO
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Role, User
from apps.accounts.tests.test_admin_entry import enter_admin
from apps.directory.models import Section, Subsection, SupportAssignment, SupportTeam, TeamMembership, UniversitySystem
from apps.notifications.models import Notification

from .models import MessageRead, Ticket, TicketAttachment, TicketEvent, TicketMessage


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
            self.assertEqual(
                self.client.get(reverse("ticket-filter-options")).data["team_id"][0]["id"], self.team.id,
            )
        result = self.client.get(self.list_url, {"page_size": 1, "ordering": "-priority"})
        self.assertEqual(result.data["results"][0]["id"], ticket["id"])
        self.assertIsNotNone(result.data["next"])

    def test_number_search_accepts_persian_and_arabic_digits_and_preserves_subject(self):
        ticket = self.create(subject="درخواست ۱۲۳")
        Ticket.objects.filter(pk=ticket["id"]).update(ticket_number="TK-123ABC456DEF7890")
        self.create()
        for query in ("tk-۱۲۳abc", "١٢٣ABC", "درخواست ۱۲۳"):
            with self.subTest(query=query):
                response = self.client.get(self.list_url, {"q": query})
                self.assertEqual([row["id"] for row in response.data["results"]], [ticket["id"]])

    def test_combined_filters_and_invalid_date_range(self):
        urgent = self.create(priority="URGENT")
        self.create()
        filters = {"closed": "false", "priority": "URGENT", "system_id": self.system.id, "team_id": self.team.id}
        response = self.client.get(self.list_url, filters)
        self.assertEqual([row["id"] for row in response.data["results"]], [urgent["id"]])
        response = self.client.get(self.list_url, {"date_from": "2026-03-04", "date_to": "2026-03-03"})
        self.assertEqual(response.status_code, 400)

    def test_only_students_can_create_tickets_and_supporters_keep_existing_requests(self):
        previous = Ticket.objects.create(
            created_by=self.supporter, subject="Earlier request", section=self.section, assigned_team=self.team,
        )
        request = {**self.route, "subject": "New request", "body": "Request details"}
        for user in (self.supporter, self.admin):
            self.as_user(user)
            response = self.client.post(self.list_url, request, format="json")
            self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(Ticket.objects.count(), 1)
        self.as_user(self.supporter)
        mine = self.client.get(self.list_url, {"scope": "mine"}).data["results"]
        self.assertEqual([row["id"] for row in mine], [str(previous.pk)])
        self.create()
        self.assertEqual(Ticket.objects.count(), 2)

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

    def test_attachment_validation_and_private_download_permissions(self):
        image = BytesIO()
        Image.new("RGB", (4, 4), "green").save(image, "PNG")
        zip_data = BytesIO()
        with ZipFile(zip_data, "w") as archive:
            archive.writestr("../outside.txt", "unsafe path")
        docx = BytesIO()
        with ZipFile(docx, "w") as archive:
            archive.writestr("[Content_Types].xml", (
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Override PartName="/word/document.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                '</Types>'
            ))
            archive.writestr("word/document.xml", "<document/>")
        self.as_user(self.owner)
        default = {"system_id": self.system.id, "section_id": self.section.id, "assignee_id": self.supporter.id,
                   "subject": "Access request", "body": "Original message"}
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            for name, content in [("unsafe.zip", zip_data.getvalue()), ("wrong.png", b"plain text")]:
                result = self.client.post(self.list_url, {
                    **default, "attachments": [SimpleUploadedFile(name, content)],
                }, format="multipart")
                self.assertEqual(result.status_code, 400, result.data)
            self.assertEqual(self.client.get(self.list_url).data["count"], 0)
            result = self.client.post(self.list_url, {
                **default, "attachments": [SimpleUploadedFile("proof.png", image.getvalue())],
            }, format="multipart")
            self.assertEqual(result.status_code, 201, result.data)
            ticket_id = result.data["id"]
            messages = reverse("ticket-messages", args=[ticket_id])
            link = self.client.get(messages).data["results"][0]["attachments"][0]["download_url"]
            self.as_user(self.colleague)
            self.assertEqual(self.client.get(link).status_code, 404)
            self.as_user(self.stranger)
            self.assertEqual(self.client.get(link).status_code, 404)
            self.as_user(None)
            self.assertEqual(self.client.get(link).status_code, 401)
            self.as_user(self.supporter)
            download = self.client.get(link)
            self.assertEqual(download["Content-Type"], "image/png")
            self.assertEqual(b"".join(download.streaming_content), image.getvalue())
            reply = self.client.post(messages, {
                "body": "Reply", "attachments": [SimpleUploadedFile("guide.docx", docx.getvalue())],
            }, format="multipart")
            self.assertEqual(reply.status_code, 201, reply.data)
            self.assertEqual(reply.data["attachments"][0]["original_name"], "guide.docx")

    def test_legacy_note_requests_cannot_create_public_messages(self):
        ticket = self.create()
        messages = reverse("ticket-messages", args=[ticket["id"]])
        detail = reverse("ticket-detail", args=[ticket["id"]])
        for user in (self.owner, self.supporter, self.admin):
            self.as_user(user)
            for format in ("json", "multipart"):
                response = self.client.post(messages, {"body": "Private draft", "is_internal": True}, format=format)
                self.assertEqual(response.status_code, 400, response.data)
            self.assertEqual(self.client.get(messages).data["count"], 1)
            current = self.client.get(detail).data
            self.assertNotIn("ADD_NOTE", current["allowed_actions"])
            self.assertEqual(current["status"], ticket["status"])
            self.assertEqual(current["updated_at"], ticket["updated_at"])
        response = self.client.post(messages, {"body": "Public reply", "is_internal": False}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("is_internal", response.data)

    def test_legacy_notes_are_hidden_from_all_roles(self):
        ticket = self.create()
        ticket_id = ticket["id"]
        messages = reverse("ticket-messages", args=[ticket_id])
        history = reverse("ticket-history", args=[ticket_id])
        receipt = reverse("ticket-message-reads", args=[ticket_id])
        note = TicketMessage.objects.create(
            ticket_id=ticket_id, author=self.supporter, author_kind=TicketMessage.Kind.SUPPORT,
            body="Private text", is_internal=True,
        )
        event = TicketEvent.objects.create(
            ticket_id=ticket_id, actor=self.supporter, kind=TicketEvent.Kind.MESSAGE_ADDED,
            data={"message_id": str(note.pk)}, is_internal=True,
        )
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            attachment = TicketAttachment.objects.create(
                message=note, file=SimpleUploadedFile("private.txt", b"Private file"),
                original_name="private.txt", content_type="text/plain", size_bytes=12,
            )
            download = reverse("ticket-download", args=[ticket_id, attachment.pk])
            for user in (self.owner, self.supporter, self.colleague, self.admin):
                self.as_user(user)
                public = self.client.get(messages).data
                self.assertEqual(public["count"], 1)
                self.assertNotIn("is_internal", public["results"][0])
                events = self.client.get(history).data["results"]
                self.assertNotIn(str(event.pk), [row["id"] for row in events])
                self.assertNotIn("is_internal", events[0])
                self.assertEqual(self.client.get(download).status_code, 404)
                self.assertEqual(self.client.post(receipt, {"message_ids": [str(note.pk)]}, format="json").status_code, 204)
        self.assertFalse(MessageRead.objects.filter(message=note).exists())

    def test_receipts_and_unread_inbox_respect_visibility(self):
        ticket = self.create()
        messages = reverse("ticket-messages", args=[ticket["id"]])
        receipt = reverse("ticket-message-reads", args=[ticket["id"]])
        first = self.client.get(messages).data["results"][0]["id"]
        self.as_user(self.supporter)
        self.assertEqual(self.client.get(self.list_url, {"unread": "true"}).data["count"], 1)
        self.assertEqual(self.client.post(receipt, {"message_ids": [first]}, format="json").status_code, 204)
        self.assertEqual(self.client.get(self.list_url, {"unread": "true"}).data["count"], 0)
        self.as_user(self.owner)
        timestamp = self.client.get(messages).data["results"][0]["read_at"]
        self.assertIsNotNone(timestamp)
        self.assertEqual(self.client.get(self.list_url, {"unread": "true"}).data["count"], 0)
        self.as_user(self.supporter)
        self.client.post(receipt, {"message_ids": [first]}, format="json")
        self.as_user(self.owner)
        self.assertEqual(self.client.get(messages).data["results"][0]["read_at"], timestamp)

    def test_feedback_attribution_and_permanent_closure(self):
        from .models import TicketFeedback

        ticket = self.create(assignee_id=self.supporter.id)
        endpoint = lambda name: reverse("ticket-" + name, args=[ticket["id"]])
        payload = {"rating": 5, "comment": "Resolved", "tags": ["ISSUE_RESOLVED"]}
        self.assertEqual(self.client.put(endpoint("feedback"), payload, format="json").status_code, 409)
        self.client.post(endpoint("status"), {"status": "CLOSED"}, format="json")
        self.as_user(self.supporter)
        self.assertEqual(self.client.put(endpoint("feedback"), payload, format="json").status_code, 403)
        self.assertEqual(self.client.post(endpoint("reopen")).status_code, 403)
        self.as_user(self.owner)
        self.assertEqual(self.client.put(endpoint("feedback"), payload, format="json").status_code, 201)
        duplicate = self.client.put(endpoint("feedback"), {"rating": 1}, format="json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(TicketFeedback.objects.get(ticket_id=ticket["id"]).rating, 5)
        self.assertNotIn("FEEDBACK", self.client.get(endpoint("detail")).data["allowed_actions"])
        self.assertEqual(TicketFeedback.objects.get(ticket_id=ticket["id"]).supporter_id, self.supporter.id)
        self.assertEqual(self.client.post(endpoint("reopen")).status_code, 409)
        detail = self.client.get(endpoint("detail")).data
        self.assertEqual(detail["status"], "CLOSED")
        self.assertNotIn("REOPEN", detail["allowed_actions"])

    def test_supporter_closure_is_final(self):
        ticket = self.create(assignee_id=self.supporter.id)
        self.as_user(self.supporter)
        status = reverse("ticket-status", args=[ticket["id"]])
        for value in ("RESOLVED", "CLOSED"):
            self.assertEqual(self.client.post(status, {"status": value}, format="json").status_code, 200)
        self.as_user(self.owner)
        self.assertEqual(self.client.post(reverse("ticket-reopen", args=[ticket["id"]])).status_code, 409)
        self.assertEqual(self.client.post(status, {"status": "OPEN"}, format="json").status_code, 403)
        detail = self.client.get(reverse("ticket-detail", args=[ticket["id"]])).data
        self.assertEqual(detail["allowed_actions"], ["FEEDBACK"])
        feedback = reverse("ticket-feedback", args=[ticket["id"]])
        self.assertEqual(self.client.put(feedback, {"rating": 4}, format="json").status_code, 201)

    def test_admin_closure_does_not_enable_student_feedback(self):
        ticket = self.create(assignee_id=self.supporter.id)
        self.as_user(self.admin)
        status = reverse("ticket-status", args=[ticket["id"]])
        for value in ("RESOLVED", "CLOSED"):
            self.assertEqual(self.client.post(status, {"status": value}, format="json").status_code, 200)
        self.as_user(self.owner)
        feedback = reverse("ticket-feedback", args=[ticket["id"]])
        self.assertEqual(self.client.put(feedback, {"rating": 4}, format="json").status_code, 403)
        detail = self.client.get(reverse("ticket-detail", args=[ticket["id"]])).data
        self.assertNotIn("FEEDBACK", detail["allowed_actions"])

    def test_saved_replies_enforce_personal_and_team_scope(self):
        listing = reverse("saved-reply-list")
        payload = {"title": "Registration", "category": "Academic", "body": "Review your course list."}
        self.as_user(self.owner)
        self.assertEqual(self.client.post(listing, payload, format="json").status_code, 403)
        self.as_user(self.supporter)
        personal = self.client.post(listing, payload, format="json")
        self.assertEqual(personal.status_code, 201)
        self.assertEqual(self.client.post(listing, {**payload, "team": self.team.id}, format="json").status_code, 403)
        self.as_user(self.admin)
        shared = self.client.post(listing, {**payload, "team": self.team.id}, format="json")
        self.assertEqual(shared.status_code, 201)
        self.as_user(self.colleague)
        self.assertEqual(self.client.get(listing, {"q": "course"}).data["count"], 1)
        self.assertEqual(self.client.delete(reverse("saved-reply-detail", args=[shared.data["id"]])).status_code, 404)
        self.as_user(self.destination)
        self.assertEqual(self.client.get(listing).data["count"], 0)

    def test_notification_inbox_only_returns_authorized_recipients(self):
        ticket = self.create(assignee_id=self.supporter.id)
        inbox = reverse("notification-list")
        count = reverse("notification-count")
        self.as_user(self.supporter)
        self.assertEqual(self.client.get(count).data["unread_count"], 1)
        item = self.client.get(inbox, {"unread": "true"}).data["results"][0]
        self.assertEqual(item["link"], f"/app/tickets/{ticket['id']}")
        opened = reverse("notification-ticket-opened", args=[ticket["id"]])
        self.assertEqual(self.client.get(count).data["unread_count"], 1)
        self.as_user(self.colleague)
        self.assertEqual(self.client.post(opened).status_code, 404)
        self.as_user(self.owner)
        self.client.post(reverse("ticket-messages", args=[ticket["id"]]), {"body": "Additional details"}, format="json")
        self.create(assignee_id=self.supporter.id)
        self.as_user(self.supporter)
        self.assertEqual(self.client.get(count).data["unread_count"], 3)
        self.assertEqual(self.client.post(opened).status_code, 204)
        self.assertEqual(self.client.get(count).data["unread_count"], 1)
        first = self.client.get(inbox, {"unread": "false"}).data["results"]
        self.assertEqual(len(first), 2)
        self.assertEqual(self.client.post(opened).status_code, 204)
        self.assertEqual(self.client.get(inbox, {"unread": "false"}).data["results"], first)
        self.as_user(self.owner)
        self.client.post(reverse("ticket-messages", args=[ticket["id"]]), {"body": "New reply"}, format="json")
        self.as_user(self.supporter)
        self.assertEqual(self.client.get(count).data["unread_count"], 2)

    def test_native_admin_can_remove_private_attachment_and_preserves_audit(self):
        from apps.audit.models import AuditLog
        from .models import TicketAttachment, TicketEvent

        user = User.objects.create_superuser("file-admin", "File Admin", "test-admin-only-password")
        entry = "/" + token_urlsafe(32)
        image = BytesIO()
        Image.new("RGB", (4, 4), "green").save(image, "PNG")
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory, ADMIN_ENTRY_PATH=entry):
            self.as_user(self.owner)
            created = self.client.post(self.list_url, {
                **self.route, "subject": "Access request", "body": "Original message",
                "attachments": [SimpleUploadedFile("proof.png", image.getvalue())],
            }, format="multipart")
            self.assertEqual(created.status_code, 201)
            item = TicketAttachment.objects.get()
            name, storage = item.file.name, item.file.storage
            native = APIClient()
            url = reverse("admin:tickets_attachment_download", args=[item.pk])
            self.assertEqual(native.get(url).status_code, 404)
            self.assertEqual(enter_admin(native, entry, user.login_name, "test-admin-only-password").status_code, 303)
            download = native.get(url)
            self.assertEqual(b"".join(download.streaming_content), image.getvalue())
            with self.captureOnCommitCallbacks(execute=True):
                result = native.post(reverse("admin:tickets_ticketattachment_delete", args=[item.pk]), {"post": "yes"})
            self.assertEqual(result.status_code, 302)
            self.assertFalse(TicketAttachment.objects.exists())
            self.assertFalse(storage.exists(name))
            self.assertTrue(AuditLog.objects.filter(entity_type="tickets.ticketattachment", action="DELETE").exists())
            self.assertTrue(TicketEvent.objects.filter(kind=TicketEvent.Kind.ATTACHMENT_REMOVED).exists())

    def test_admin_ticket_operation_is_audited_without_request_data(self):
        ticket = self.create()
        self.as_user(self.admin)
        priority = reverse("ticket-priority", args=[ticket["id"]])
        self.assertEqual(self.client.post(priority, {"priority": "URGENT", "token": "private-value"}, format="json").status_code, 200)
        from apps.audit.models import AuditLog
        audit = AuditLog.objects.get(action="ChangePriority")
        self.assertEqual(audit.entity_id, ticket["id"])
        self.assertNotIn("private-value", str(audit.metadata))

    def test_analytics_respects_period_attribution_and_admin_permission(self):
        from .models import TicketFeedback

        individual = self.create(assignee_id=self.supporter.id)
        group = self.create(priority="HIGH")
        for ticket in (individual, group):
            self.client.post(reverse("ticket-status", args=[ticket["id"]]), {"status": "CLOSED"}, format="json")
            self.client.put(reverse("ticket-feedback", args=[ticket["id"]]), {"rating": 4, "comment": "Works"}, format="json")
        from apps.reporting.reports import overview
        from django.utils import timezone
        today = timezone.localdate()
        data = overview({"date_from": today, "date_to": today})
        self.assertEqual(data["status"]["CLOSED"], 2)
        self.assertEqual(data["feedback"]["count"], TicketFeedback.objects.count())
        self.assertEqual(data["teams"][0]["feedback_count"], 1)
        self.assertEqual(data["supporters"][0]["feedback_count"], 1)

    def test_native_ticket_workflow(self):
        user = User.objects.create_superuser("desk-admin", "مدیر", "private-test-password")
        entry = "/" + token_urlsafe(32)
        with override_settings(ADMIN_ENTRY_PATH=entry):
            native = APIClient(enforce_csrf_checks=True)
            enter_admin(native, entry, user.login_name, "private-test-password")
            native.credentials(HTTP_ORIGIN="http://testserver", HTTP_X_CSRFTOKEN=native.cookies["csrftoken"].value)
            dashboard = native.get("/admin/")
            report_url = reverse("admin:support_report")
            self.assertContains(dashboard, report_url)
            self.assertNotContains(dashboard, "date_from")
            self.assertContains(native.get(report_url), "وضعیت تیکت‌ها")
            invalid = native.get(report_url, {"date_from": "۱۴۰۵/۰۱/۱۳", "date_to": "۱۴۰۵/۰۱/۱۲"})
            self.assertContains(invalid, "بازهٔ زمانی")
            leap = native.get(report_url, {"date_from": "۱۴۰۳/۱۲/۳۰", "date_to": "1404/01/01"})
            self.assertContains(leap, "۱۴۰۴/۰۱/۰۱")
            self.assertEqual(leap.context["report"]["trends"][0]["date"].isoformat(), "2025-03-20")
            bad = native.get(report_url, {"date_from": "1404/12/30", "date_to": "1405/01/01"})
            self.assertContains(bad, "تاریخ شمسی معتبر")
            user.is_superuser = False
            user.save()
            self.assertNotContains(native.get("/admin/"), report_url)
            self.assertEqual(native.get(report_url).status_code, 404)
            user.is_superuser = True
            user.save()
            url = reverse("admin:tickets_ticket_add")
            page = native.get(url)
            self.assertContains(page, "دانشجوی صاحب تیکت")
            self.assertEqual(page["Referrer-Policy"], "same-origin")
            self.assertContains(page, "ticket-routes")
            fields = {"owner": self.owner.pk, "system": self.system.pk, "destination": "team", "section": self.section.pk, "body": "درخواست",
                      "priority": "NORMAL", "subject": "آزمایش"}
            another = UniversitySystem.objects.create(name="Second", slug="second")
            for changes, error in [
                ({"system": another.pk}, "متعلق به این سامانه نیست"),
                ({"section": self.other_section.pk}, "زیربخش را انتخاب کنید"),
                ({"subsection": self.subsection.pk}, "متعلق به این بخش نیست"),
                ({"destination": "person"}, "پشتیبان را انتخاب کنید"),
                ({"assignee": self.supporter.pk}, "پشتیبان خاص انتخاب نکنید"),
                ({"destination": "person", "assignee": self.destination.pk}, "عضو تیم فعال"),
            ]:
                response = native.post(url, {**fields, **changes})
                self.assertIn(error, str(response.context["form"].errors))
            csrf = native.cookies["csrftoken"].value
            native.credentials(HTTP_ORIGIN="https://invalid.example", HTTP_X_CSRFTOKEN=csrf)
            self.assertEqual(native.post(url, fields).status_code, 403)
            native.credentials(HTTP_ORIGIN="http://testserver", HTTP_X_CSRFTOKEN=csrf)
            self.assertFalse(Ticket.objects.exists())
            self.assertEqual(native.post(url, fields).status_code, 302)
            ticket = Ticket.objects.get()
            from config.jalali import jalali
            history = native.get(reverse("admin:tickets_ticket_history", args=[ticket.pk]))
            self.assertContains(history, jalali(ticket.created_at.date())[:4])
            self.assertEqual(ticket.created_by, self.owner)
            self.assertEqual(ticket.messages.get().author, user)
            self.assertTrue(Notification.objects.filter(recipient=self.supporter).exists())
            url = reverse("admin:tickets_ticket_change", args=[ticket.pk])
            self.assertContains(native.get(url), "درخواست")
            changes = {"system": self.system.pk, "destination": "person", "section": self.section.pk, "priority": "URGENT", "assignee": self.supporter.pk,
                       "status": "OPEN", "body": "پاسخ", "version": ticket.updated_at.isoformat()}
            self.assertEqual(native.post(url, changes).status_code, 302)
            ticket.refresh_from_db()
            self.assertEqual(ticket.status, "WAITING_FOR_STUDENT")
            self.assertEqual(ticket.assignee, self.supporter)
            self.assertEqual(ticket.priority, "URGENT")
            self.assertContains(native.post(url, changes), "دوباره بارگذاری")
            changes.update(destination="team", section=self.other_section.pk, subsection=self.subsection.pk, assignee="",
                           reason="تغییر بخش", body="", version=ticket.updated_at.isoformat(), status="RESOLVED")
            self.assertEqual(native.post(url, changes).status_code, 302)
            ticket.refresh_from_db()
            self.assertEqual(ticket.assigned_team, self.other_team)
            self.assertEqual(ticket.status, "RESOLVED")
            changes.update(version=ticket.updated_at.isoformat(), status="CLOSED")
            self.assertEqual(native.post(url, changes).status_code, 302)
            self.assertEqual(native.post(url, changes).status_code, 403)
            self.assertNotContains(native.get(url), "ذخیرهٔ تغییرات")
            self.assertEqual(ticket.messages.count(), 2)
