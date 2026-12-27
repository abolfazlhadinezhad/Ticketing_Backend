import json
from secrets import token_urlsafe
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from ..admin_entry import valid_entry_path
from ..models import LoginQuota, Role, User
from ..provisioning import provision_academic_account


AUTH_ROOT = "/api/v1/auth/"


def enter_admin(client, path, username, password, **kwargs):
    client.get(path)
    return client.post(path, {"username": username, "password": password}, format="multipart",
                       HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value, **kwargs)


def refresh_admin(client):
    csrf = client.get(AUTH_ROOT + "csrf/").data["csrf_token"]
    return client.post(AUTH_ROOT + "refresh/", HTTP_X_CSRFTOKEN=csrf)


class AdminEntryTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "separate-auth-test-password"
        User.objects.create_superuser("private-admin", "Administrator", cls.password)
        provision_academic_account(Role.SUPPORTER, "ONLY-SUPPORT", "Test", "Supporter", cls.password)
        provision_academic_account(Role.STUDENT, str(12).zfill(10), "Test", "Student", cls.password)

    def setUp(self):
        self.entry = "/" + token_urlsafe(32)
        self.settings_context = override_settings(ADMIN_ENTRY_PATH=self.entry)
        self.settings_context.enable()
        self.addCleanup(self.settings_context.disable)
        self.client = APIClient(enforce_csrf_checks=True)

    def enter(self, username="private-admin", password=None, **kwargs):
        return enter_admin(self.client, self.entry, username, password or self.password, **kwargs)

    def test_only_configured_entry_serves_private_ui_and_security_headers(self):
        self.assertTrue(valid_entry_path(self.entry))
        page = self.client.get(self.entry)
        self.assertContains(page, 'name="username"')
        self.assertContains(page, 'name="password"')
        self.assertEqual(page["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(page["Referrer-Policy"], "no-referrer")
        self.assertEqual(page["Cache-Control"], "no-store")
        self.assertNotContains(page, self.entry)
        for path in ("/" + token_urlsafe(32), self.entry + "/", "/_private-admin-entry/", "/admin/login/"):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.post("/" + token_urlsafe(32)).status_code, 404)
        self.assertEqual(self.client.post(self.entry, {"username": "private-admin"}).status_code, 403)

    @override_settings(DEBUG=False)
    def test_empty_invalid_and_rotated_environment_fail_closed(self):
        for misconfigured in ("", "ordinary-login", "/short"):
            with override_settings(ADMIN_ENTRY_PATH=misconfigured):
                self.assertEqual(self.client.get(self.entry).status_code, 404)
        replacement = "/" + token_urlsafe(32)
        with override_settings(ADMIN_ENTRY_PATH=replacement):
            self.assertEqual(self.client.get(self.entry).status_code, 404)
            self.assertEqual(self.client.get(replacement).status_code, 200)

    @override_settings(DEBUG=True)
    def test_schema_errors_and_logs_do_not_publish_entry(self):
        schema = self.client.get("/api/v1/schema/?format=json")
        self.assertNotIn(self.entry, schema.content.decode())
        self.assertNotIn("_private-admin-entry", json.dumps(schema.json()["paths"]))
        with patch("apps.accounts.admin_views.login_page", side_effect=RuntimeError(self.entry)):
            with self.assertLogs("django.request", "ERROR") as records:
                error = self.client.get(self.entry)
        self.assertEqual(error.status_code, 500)
        self.assertNotIn(self.entry, error.content.decode())
        self.assertNotIn(self.entry, "\n".join(records.output))
        with patch("config.views.connection.cursor", side_effect=RuntimeError("public route error")):
            with self.assertLogs("django.request", "ERROR"):
                public_error = APIClient(raise_request_exception=False).get("/api/v1/health/")
        self.assertEqual(public_error.status_code, 500)
        self.assertNotIn(self.entry, public_error.content.decode())

    def test_admin_only_can_enter_without_public_tokens(self):
        self.assertEqual(self.enter("ONLY-SUPPORT").status_code, 401)
        self.assertEqual(self.enter(str(12).zfill(10)).status_code, 401)
        response = self.enter()
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response["Location"], "/admin/")
        admin = self.client.get("/admin/")
        self.assertContains(admin, "مدیریت پشتیبانی")
        self.assertContains(admin, "university-mark")
        self.assertContains(admin, "افزودن پاسخ آماده")
        self.assertContains(admin, "دسته‌های پرسش‌های متداول")
        self.assertNotContains(admin, "Token Blacklist")
        self.assertContains(admin, "/static/admin/css/app.")
        self.assertContains(admin, "/static/accounts/admin-theme.css")
        self.assertEqual(admin["X-Frame-Options"], "DENY")
        self.assertEqual(self.client.post("/admin/json-editor-upload-handler/").status_code, 403)
        csrf = self.client.cookies["csrftoken"].value
        self.assertEqual(self.client.post("/admin/json-editor-upload-handler/", HTTP_X_CSRFTOKEN=csrf).status_code, 404)
        self.assertEqual(self.client.get("/admin/login/").status_code, 404)
        self.assertEqual(refresh_admin(self.client).status_code, 401)

    def test_removed_management_endpoints(self):
        self.enter()
        schema = self.client.get("/api/v1/schema/?format=json").json()["paths"]
        for path in ("auth/admin-access/", "admin/analytics/overview/", "admin/analytics/reviews/", "admin/audit/"):
            url = "/api/v1/" + path
            self.assertNotIn(url, schema)
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_create_accounts_from_admin(self):
        from ..authentication import authenticate_credentials

        self.enter()
        url = "/admin/accounts/user/add/"
        self.assertContains(self.client.get(url), "شناسهٔ ورود")
        for role, identifier, key in [
            ("STUDENT", "۱۲۳۴۵۶۷۸۹۰", "student:1234567890"),
            ("SUPPORTER", "desk-20", "supporter:DESK-20"),
            ("ADMIN", "Desk-21", "desk-21"),
        ]:
            fields = {"role": role, "login_name": identifier, "first_name": "علی", "last_name": "رضایی",
                      "password1": self.password, "password2": self.password}
            csrf = self.client.cookies["csrftoken"].value
            result = self.client.post(url, fields, format="multipart", HTTP_X_CSRFTOKEN=csrf)
            self.assertEqual(result.status_code, 302, result.context["adminform"].form.errors if result.context else None)
            account = authenticate_credentials(role, key, self.password)
            self.assertEqual(account.display_name, "علی رضایی")
            self.assertEqual(account.is_staff, role == "ADMIN")
            self.assertContains(self.client.get(f"/admin/accounts/user/{account.pk}/change/"), "تغییر رمز عبور")
            duplicate = self.client.post(url, fields, format="multipart", HTTP_X_CSRFTOKEN=csrf)
            self.assertContains(duplicate, "قبلاً ثبت شده")

    def test_native_no_referrer_form_requires_same_origin_metadata_and_csrf(self):
        for metadata in ({}, {"HTTP_SEC_FETCH_SITE": "cross-site"}, {"HTTP_SEC_FETCH_SITE": "same-site"}):
            self.assertEqual(self.enter(HTTP_ORIGIN="null", **metadata).status_code, 403)
        self.assertEqual(self.client.post(self.entry, {"username": "private-admin"}, HTTP_ORIGIN="null",
                                          HTTP_SEC_FETCH_SITE="same-origin").status_code, 403)
        self.assertEqual(self.enter(HTTP_ORIGIN="null", HTTP_SEC_FETCH_SITE="same-origin").status_code, 303)

    def test_native_logout_invalidates_session(self):
        self.assertEqual(self.enter().status_code, 303)
        replay = APIClient()
        replay.cookies.update(self.client.cookies)
        self.client.post("/admin/logout/", HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)
        self.assertEqual(replay.get("/admin/").status_code, 404)
        self.assertEqual(self.client.get("/admin/").status_code, 404)

    def test_wrong_passwords_trigger_temporary_admin_limit_across_ips(self):
        for index in range(5):
            self.assertEqual(self.enter(password="incorrect", REMOTE_ADDR=f"192.0.2.{index + 1}").status_code, 401)
        limited = self.enter(REMOTE_ADDR="192.0.2.10")
        self.assertEqual(limited.status_code, 429)
        self.assertGreater(int(limited["Retry-After"]), 0)
        LoginQuota.objects.update(expires_at=timezone.now())
        self.assertEqual(self.enter().status_code, 303)

    def test_failures_from_one_ip_are_limited_across_usernames(self):
        for index in range(10):
            self.assertEqual(self.enter(username=f"unknown-{index}").status_code, 401)
        self.assertEqual(self.enter().status_code, 429)
