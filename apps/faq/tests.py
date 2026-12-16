import subprocess
import wave
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image
from pypdf import PdfWriter
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import Role, User
from apps.accounts.tests.test_admin_entry import enter_admin

from .models import FAQAnswer, FAQAttachment, FAQCategory, FAQPost, PostState


class FAQCatalogTests(APITestCase):
    def test_seed_public_search_and_pagination(self):
        call_command("seed_faq", verbosity=0)
        call_command("seed_faq", verbosity=0)
        featured = self.client.get(reverse("faq-featured")).json()
        self.assertEqual(featured["count"], 3)
        response = self.client.get(reverse("faq-posts"), {"page_size": 1})
        self.assertEqual(len(response.json()["results"]), 1)
        self.assertTrue(response.json()["next"].startswith("/api/v1/faq/posts/?"))
        for page in ("last", 0, 4):
            invalid = self.client.get(reverse("faq-posts"), {"page_size": 1, "page": page})
            self.assertEqual(invalid.status_code, 400)
            self.assertEqual(invalid.data["code"], "invalid_page")
        response = self.client.get(reverse("faq-posts"), {"q": "مرورگر", "category": "technology"})
        self.assertEqual(response.json()["count"], 1)
        item = response.json()["results"][0]
        self.assertEqual(item["category"]["slug"], "technology")
        detail = self.client.get(reverse("faq-post", args=[item["slug"]])).json()
        self.assertIn("مرورگر", detail["body"])

    def test_nonpublic_questions_and_empty_categories_are_hidden(self):
        category = FAQCategory.objects.create(slug="private", name="Private")
        post = FAQPost.objects.create(
            slug="draft", category=category, question="Draft", excerpt="Draft", body="Hidden",
            is_featured=True,
        )
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse("faq-featured")).json()["count"], 0)
        self.assertEqual(self.client.get(reverse("faq-categories")).json(), [])
        post.state = PostState.PUBLISHED
        post.save(update_fields=["state"])
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 200)
        post.state = PostState.HIDDEN
        post.save(update_fields=["state"])
        self.assertEqual(self.client.get(reverse("faq-post", args=[post.slug])).status_code, 404)


class FAQAnswerTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        category = FAQCategory.objects.create(slug="it", name="IT")
        cls.post = FAQPost.objects.create(
            category=category, slug="question", question="Question", excerpt="Summary",
            body="Description", state=PostState.PUBLISHED,
        )
        cls.student = User.objects.create_user("0000000001", "Student", role=Role.STUDENT)
        cls.other = User.objects.create_user("0000000002", "Other student", role=Role.STUDENT)
        cls.supporter = User.objects.create_user("SUPPORT", "Supporter", role=Role.SUPPORTER)
        cls.admin = User.objects.create_superuser("faq-admin", "FAQ Admin", "test-moderation-password")
        cls.answers_url = reverse("faq-answers", args=[cls.post.slug])
        cls.own_url = reverse("faq-my-answers", args=[cls.post.slug])

    def answer(self, user, body="My answer"):
        self.client.force_authenticate(user)
        return self.client.post(self.answers_url, {"body": body}, format="json")

    def test_student_submission_is_private_and_role_cannot_be_forged(self):
        self.assertEqual(self.answer(None).status_code, 401)
        self.assertEqual(self.answer(self.admin).status_code, 403)
        self.client.force_authenticate(self.student)
        forgery = self.client.post(self.answers_url, {"body": "Hello", "author_kind": "SUPPORTER"}, format="json")
        self.assertEqual(forgery.status_code, 400)
        result = self.answer(self.student)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["moderation_status"], "PENDING")
        self.assertFalse(result.data["is_official"])
        detail = reverse("faq-answer", args=[result.data["id"]])
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.get(self.own_url).data["count"], 1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.own_url).data["count"], 0)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.answers_url).data["count"], 0)
        self.assertEqual(self.client.get(self.own_url).status_code, 401)
        self.assertEqual(self.client.get(reverse("faq-post", args=[self.post.slug])).data["answer_count"], 0)

    def test_django_admin_moderates_and_official_answers_appear_first(self):
        native_url = reverse("admin:faq_faqanswer_changelist")
        student = self.answer(self.student).data
        official = self.answer(self.supporter).data
        self.assertTrue(official["is_official"])
        self.assertEqual(official["author_display_name"], self.supporter.display_name)
        self.assertEqual(official["moderation_status"], "APPROVED")
        self.assertEqual(self.client.get(native_url).status_code, 404)

        entry = "/" + token_urlsafe(32)
        native = APIClient()
        with override_settings(ADMIN_ENTRY_PATH=entry):
            self.assertEqual(enter_admin(native, entry, "faq-admin", "test-moderation-password").status_code, 303)
            self.assertEqual(native.get(native_url).status_code, 200)
            for action, expected in (("approve", "APPROVED"), ("reject", "REJECTED"), ("hide", "HIDDEN")):
                response = native.post(native_url, {"action": action, "_selected_action": student["id"]}, format="multipart")
                self.assertEqual(response.status_code, 302)
                self.assertEqual(FAQAnswer.objects.get(pk=student["id"]).moderation_status, expected)
                public = APIClient().get(self.answers_url).data["results"]
                expected_ids = [official["id"], student["id"]] if action == "approve" else [official["id"]]
                self.assertEqual([answer["id"] for answer in public], expected_ids)

    def test_vote_is_unique_reversible_and_never_targets_hidden_or_own_answers(self):
        official = self.answer(self.supporter).data
        pending = self.answer(self.student).data
        vote = reverse("faq-vote", args=[official["id"]])
        self.client.force_authenticate(self.supporter)
        self.assertEqual(self.client.put(vote).data["code"], "self_vote")
        self.assertEqual(self.client.put(reverse("faq-vote", args=[pending["id"]])).status_code, 404)
        self.client.force_authenticate(self.student)
        for operation in (self.client.put, self.client.post):
            self.assertEqual(operation(vote).data, {"viewer_has_voted": True, "vote_count": 1})
        mine = self.client.get(self.answers_url).data["results"][0]
        self.assertTrue(mine["viewer_has_voted"])
        anonymous = APIClient().get(self.answers_url).data["results"][0]
        self.assertFalse(anonymous["viewer_has_voted"])
        self.assertEqual(anonymous["vote_count"], 1)
        for _ in range(2):
            self.assertEqual(self.client.delete(vote).data, {"viewer_has_voted": False, "vote_count": 0})

    def test_guest_voting_requires_csrf_and_survives_reload_without_duplicate_votes(self):
        official = self.answer(self.supporter).data
        pending = self.answer(self.student).data
        vote = reverse("faq-vote", args=[official["id"]])
        guest = APIClient(enforce_csrf_checks=True)
        guest.get(self.answers_url)
        self.assertTrue(guest.cookies["ticketing_faq_voter"]["httponly"])
        self.assertEqual(guest.put(vote).status_code, 403)
        csrf = guest.get(reverse("auth-csrf")).data["csrf_token"]
        headers = {"HTTP_X_CSRFTOKEN": csrf}
        self.assertEqual(guest.put(vote, HTTP_ORIGIN="https://other.invalid", **headers).status_code, 403)
        self.assertEqual(guest.put(reverse("faq-vote", args=[pending["id"]]), **headers).status_code, 404)
        for operation in (guest.put, guest.post):
            self.assertEqual(operation(vote, **headers).data, {"viewer_has_voted": True, "vote_count": 1})
        detail = reverse("faq-answer", args=[official["id"]])
        self.assertTrue(guest.get(detail).data["viewer_has_voted"])
        self.assertTrue(guest.get(self.answers_url).data["results"][0]["viewer_has_voted"])
        other_guest = APIClient()
        self.assertFalse(other_guest.get(detail).data["viewer_has_voted"])
        self.assertEqual(other_guest.delete(vote).data["vote_count"], 1)
        self.assertEqual(guest.delete(vote, **headers).data, {"viewer_has_voted": False, "vote_count": 0})

    def test_official_then_student_vote_count_then_recency(self):
        older = self.answer(self.student).data
        newer = self.answer(self.other).data
        official = self.answer(self.supporter).data
        FAQAnswer.objects.filter(pk__in=[older["id"], newer["id"]]).update(moderation_status="APPROVED")
        ordered_ids = lambda: [row["id"] for row in self.client.get(self.answers_url).data["results"]]
        self.assertEqual(ordered_ids(), [official["id"], newer["id"], older["id"]])
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.put(reverse("faq-vote", args=[older["id"]])).status_code, 200)
        self.assertEqual(ordered_ids(), [official["id"], older["id"], newer["id"]])

    def test_attachment_validation_visibility_and_cleanup(self):
        image = BytesIO()
        Image.new("RGB", (4, 4), "green").save(image, "PNG")
        upload = lambda name, blob: SimpleUploadedFile(name, blob, content_type="application/octet-stream")
        self.client.force_authenticate(self.student)
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            image_bytes = image.getvalue()
            invalid_files = [
                upload("image.svg", image_bytes), upload("mismatch.webp", image_bytes),
                upload("fake.pdf", b"%PDF-1.6 fake"), upload("bogus.mp4", b"0123ftyp" + b"\0" * 20),
            ]
            for invalid in invalid_files:
                rejected = self.client.post(self.answers_url, {"body": "Hello", "attachments": [invalid]}, format="multipart")
                self.assertEqual(rejected.status_code, 400, invalid.name)
            with override_settings(FAQ_MAX_ATTACHMENT_BYTES=4):
                rejected = self.client.post(self.answers_url, {"body": "Hello", "attachments": [upload("file.png", image_bytes)]}, format="multipart")
                self.assertEqual(rejected.data["fields"]["attachments"][0]["code"], "invalid_size")
            with override_settings(FAQ_MAX_ATTACHMENTS=1):
                files = [upload("one.png", image_bytes), upload("two.png", image_bytes)]
                rejected = self.client.post(self.answers_url, {"body": "Hello", "attachments": files}, format="multipart")
                self.assertEqual(rejected.data["fields"]["attachments"][0]["code"], "too_many_files")
            self.assertFalse(FAQAttachment.objects.exists())
            self.assertFalse(FAQAnswer.objects.exists())
            self.assertEqual(list(Path(directory).rglob("*")), [])
            result = self.client.post(
                self.answers_url, {"body": "Here is an image", "attachments": [upload("عکس !ایمن.png", image_bytes)]},
                format="multipart",
            )
            self.assertEqual(result.status_code, 201, result.data)
            self.assertIsNone(result.data["attachments"][0]["download_url"])
            item = FAQAttachment.objects.get()
            self.assertNotIn("ایمن", item.file.name)
            link = reverse("faq-attachment", args=[item.pk])
            self.assertEqual(APIClient().get(link).status_code, 404)
            answer = item.answer
            answer.moderation_status = FAQAnswer.Status.APPROVED
            answer.save(update_fields=["moderation_status"])
            download = APIClient().get(link)
            self.assertEqual(download["Content-Type"], "image/png")
            self.assertTrue(download["Content-Disposition"].startswith("attachment;"))
            self.assertEqual(download["X-Content-Type-Options"], "nosniff")
            self.assertEqual(b"".join(download.streaming_content), image_bytes)
            self.post.state = PostState.HIDDEN
            self.post.save(update_fields=["state"])
            self.assertEqual(APIClient().get(link).status_code, 404)
            with self.captureOnCommitCallbacks(execute=True):
                answer.delete()
            self.assertFalse(Path(directory, item.file.name).exists())

    def test_upload_pdf_audio_and_video_with_verified_types(self):
        pdf = BytesIO()
        document = PdfWriter()
        document.add_blank_page(width=100, height=100)
        document.write(pdf)
        audio = BytesIO()
        with wave.open(audio, "wb") as track:
            track.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            track.writeframes(b"\0" * 8192)
        self.client.force_authenticate(self.supporter)
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory):
            sample = Path(directory) / "test.mp4"
            subprocess.run(
                [get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.2",
                 "-c:v", "mpeg4", str(sample)],
                check=True, timeout=10,
            )
            files = [
                SimpleUploadedFile("guide.pdf", pdf.getvalue()),
                SimpleUploadedFile("hello.wav", audio.getvalue()),
                SimpleUploadedFile("clip.mp4", sample.read_bytes()),
            ]
            result = self.client.post(self.answers_url, {"body": "Official answer", "attachments": files}, format="multipart")
            self.assertEqual(result.status_code, 201, result.data)
            items = result.data["attachments"]
            self.assertEqual([item["mime_type"] for item in items], ["application/pdf", "audio/wav", "video/mp4"])
            self.assertTrue(all(item["download_url"] for item in items))
