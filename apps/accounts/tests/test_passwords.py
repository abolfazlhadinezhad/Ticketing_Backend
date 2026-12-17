from secrets import token_urlsafe

from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from ..models import Role, User
from ..provisioning import provision_academic_account
from .test_admin_entry import enter_admin, refresh_admin
from .test_login import AUTH, LOGIN_FIELDS


class PasswordAndRoleTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.initial = str(4).zfill(10)
        cls.new_password = "new-phrase-for-tests-80!"
        provision_academic_account(Role.SUPPORTER, "TEST-02", "Test", "Supporter", cls.initial)
        User.objects.create_superuser("test-admin", "Administrator", cls.new_password)

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)

    def login(self, role, identifier, password):
        csrf = self.client.get(AUTH + "csrf/").data["csrf_token"]
        return self.client.post(AUTH + "login/", {
            "login_type": role, LOGIN_FIELDS[role]: identifier, "password": password,
        }, format="json", HTTP_X_CSRFTOKEN=csrf)

    def test_password_change_invalidates_access_and_refresh_and_preserves_exact_password(self):
        old = self.login(Role.SUPPORTER, "TEST-02", self.initial)
        headers = {"HTTP_AUTHORIZATION": "Bearer " + old.data["access"],
                   "HTTP_X_CSRFTOKEN": old.data["csrf_token"]}
        exact_new_password = self.new_password + " "
        change = self.client.post(AUTH + "password/change/", {
            "current_password": self.initial, "new_password": exact_new_password,
        }, format="json", **headers)
        self.assertEqual(change.status_code, 204, getattr(change, "data", None))
        self.assertEqual(self.client.get(AUTH + "me/", **headers).status_code, 401)
        self.client.cookies["ticketing_refresh"] = old.cookies["ticketing_refresh"].value
        self.assertEqual(self.client.post(AUTH + "refresh/", **headers).status_code, 401)
        self.assertEqual(self.login(Role.SUPPORTER, "TEST-02", self.initial).status_code, 401)
        self.assertEqual(self.login(Role.SUPPORTER, "TEST-02", exact_new_password).status_code, 200)

    def test_password_change_validation_does_not_log_out_user(self):
        old = self.login(Role.SUPPORTER, "TEST-02", self.initial)
        headers = {"HTTP_AUTHORIZATION": "Bearer " + old.data["access"],
                   "HTTP_X_CSRFTOKEN": old.data["csrf_token"]}
        weak = self.client.post(AUTH + "password/change/", {
            "current_password": self.initial, "new_password": "123",
        }, format="json", **headers)
        self.assertEqual(weak.status_code, 400)
        self.assertIn("new_password", weak.data["fields"])
        self.assertEqual(self.client.get(AUTH + "me/", **headers).status_code, 200)

    @override_settings(DEBUG=False)
    def test_production_schema_respects_the_role_from_database(self):
        supporter = self.login(Role.SUPPORTER, "TEST-02", self.initial)
        supporter_header = "Bearer " + supporter.data["access"]
        self.assertEqual(self.client.get("/api/v1/schema/", HTTP_AUTHORIZATION=supporter_header).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/auth/admin-access/", HTTP_AUTHORIZATION=supporter_header).status_code, 403)
        path = "/" + token_urlsafe(32)
        with override_settings(ADMIN_ENTRY_PATH=path):
            self.assertEqual(enter_admin(self.client, path, "test-admin", self.new_password).status_code, 303)
            admin = refresh_admin(self.client)
            self.assertTrue(admin.data["user"]["capabilities"]["can_view_admin_dashboard"])
            admin_header = "Bearer " + admin.data["access"]
            self.assertEqual(self.client.get("/api/v1/schema/", HTTP_AUTHORIZATION=admin_header).status_code, 200)
            User.objects.filter(login_name="test-admin").update(is_active=False)
            self.assertIn(self.client.get("/api/v1/schema/", HTTP_AUTHORIZATION=admin_header).status_code, {401, 403})
