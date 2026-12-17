from secrets import token_urlsafe

from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from ..models import LoginQuota, Role, User
from ..provisioning import provision_academic_account
from .test_admin_entry import enter_admin, refresh_admin


AUTH = "/api/v1/auth/"
LOGIN_FIELDS = {Role.STUDENT: "student_id", Role.SUPPORTER: "supporter_code", Role.ADMIN: "username"}


class LoginTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.initial_password = str(9).zfill(10)
        cls.student_number = str(1234).zfill(10)
        provision_academic_account(Role.STUDENT, cls.student_number, "Test", "Student", cls.initial_password)
        provision_academic_account(Role.SUPPORTER, "00-AB", "Test", "Supporter", cls.initial_password)
        provision_academic_account(Role.SUPPORTER, "test-support", "Test", "Support", "test-support-password")
        # The same identifier can exist in the admin and supporter realms.
        User.objects.create_superuser("test-support", "Test Admin", "test-admin-password")

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        self.csrf = self.client.get(AUTH + "csrf/").data["csrf_token"]

    def login(self, role, identifier, password=None):
        return self.client.post(AUTH + "login/", {
            "login_type": role, LOGIN_FIELDS[role]: identifier,
            "password": self.initial_password if password is None else password,
        }, format="json", HTTP_X_CSRFTOKEN=self.csrf)

    @override_settings(SECURE_COOKIES=True)
    def test_allowed_student_can_log_in_and_read_current_user(self):
        persian_digits = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
        response = self.login(Role.STUDENT, self.student_number.translate(persian_digits))
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["expires_in"], 300)
        self.assertEqual(response["Cache-Control"], "no-store")
        cookie = response.cookies["ticketing_refresh"]
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], AUTH)
        self.assertNotEqual(response.data["csrf_token"], self.csrf)
        self.assertEqual(OutstandingToken.objects.get().token, "")
        current = self.client.get(AUTH + "me/", HTTP_AUTHORIZATION="Bearer " + response.data["access"])
        self.assertEqual(current.status_code, 200, current.data)
        self.assertEqual(current.data["role"], Role.STUDENT)
        self.assertEqual((current.data["first_name"], current.data["last_name"]), ("Test", "Student"))
        self.assertTrue(current.data["capabilities"]["can_create_ticket"])
        self.assertFalse(current.data["capabilities"]["can_view_admin_dashboard"])
        self.assertNotIn("login_name", current.data)

    def test_supporter_code_preserves_leading_zeroes(self):
        response = self.login(Role.SUPPORTER, "۰۰-ab")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["user"]["role"], Role.SUPPORTER)
        self.assertEqual((response.data["user"]["first_name"], response.data["user"]["last_name"]), ("Test", "Supporter"))
        self.assertTrue(response.data["user"]["capabilities"]["can_support_tickets"])
        self.assertFalse(response.data["user"]["capabilities"]["can_create_ticket"])

    def test_supporter_without_an_allowlisted_profile_is_rejected(self):
        User.objects.create_user("unlisted", "Unlisted", self.initial_password, role=Role.SUPPORTER)
        response = self.login(Role.SUPPORTER, "unlisted")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "invalid_credentials")

    def test_number_format_and_roster_are_both_checked(self):
        response = self.login(Role.STUDENT, self.student_number[1:])
        self.assertEqual(response.status_code, 400)
        self.assertIn("student_id", response.data["fields"])
        same_year = self.student_number[:3] + "8765432"
        self.assertEqual(self.login(Role.STUDENT, same_year).data["code"], "invalid_credentials")
        User.objects.create_user("7".zfill(10), "No profile", self.initial_password, role=Role.STUDENT)
        self.assertEqual(self.login(Role.STUDENT, "7".zfill(10)).status_code, 401)

    def test_wrong_password_or_role_does_not_disclose_the_account(self):
        wrong_password = self.login(Role.STUDENT, self.student_number, "wrong")
        wrong_role = self.login(Role.SUPPORTER, self.student_number, self.initial_password)
        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(wrong_password.data, wrong_role.data)
        self.assertNotIn("ticketing_refresh", wrong_password.cookies)

    def test_admin_username_is_separate_from_supporter_code(self):
        self.assertEqual(self.login(Role.ADMIN, "test-support", "test-admin-password").status_code, 400)
        path = "/" + token_urlsafe(32)
        with override_settings(ADMIN_ENTRY_PATH=path):
            self.assertEqual(enter_admin(self.client, path, "test-support", "test-admin-password").status_code, 303)
            admin = refresh_admin(self.client)
        self.assertEqual(admin.status_code, 200, admin.data)
        self.assertEqual(admin.data["user"]["role"], Role.ADMIN)
        self.assertTrue(admin.data["user"]["capabilities"]["can_view_admin_dashboard"])

    def test_removed_role_and_credentials_from_another_role_are_rejected(self):
        for payload, field in (
            ({"login_type": "PROFESSOR", "supporter_code": "00-AB"}, "login_type"),
            ({"login_type": "STUDENT", "identifier": self.student_number}, "student_id"),
            ({"login_type": "ADMIN", "supporter_code": "test-support"}, "login_type"),
            ({"login_type": "SUPPORTER", "username": "test-support"}, "supporter_code"),
            ({"login_type": "STUDENT", "username": "test-support", "student_id": self.student_number}, "non_field_errors"),
        ):
            with self.subTest(field=field):
                result = self.client.post(AUTH + "login/", {**payload, "password": self.initial_password},
                                          format="json", HTTP_X_CSRFTOKEN=self.csrf)
                self.assertEqual(result.status_code, 400, result.data)
                self.assertIn(field, result.data["fields"])

    @override_settings(DEBUG=True)
    def test_openapi_declares_public_login_variants_only(self):
        result = self.client.get("/api/v1/schema/?format=json")
        self.assertEqual(result.status_code, 200)
        schema = result.json()
        body = schema["paths"][AUTH + "login/"]["post"]["requestBody"]["content"]["application/json"]["schema"]
        components = schema["components"]["schemas"]
        login = components[body["$ref"].split("/")[-1]]
        variants = login["discriminator"]["mapping"]
        self.assertEqual(set(variants), {Role.STUDENT, Role.SUPPORTER})
        for role in variants:
            field = LOGIN_FIELDS[role]
            variant = components[variants[role].split("/")[-1]]
            self.assertEqual(set(variant["required"]), {"login_type", field, "password"})

    def test_write_requires_csrf_and_current_user_requires_bearer(self):
        missing_csrf = self.client.post(AUTH + "login/", {}, format="json")
        self.assertEqual(missing_csrf.status_code, 403)
        self.assertEqual(missing_csrf.data["code"], "csrf_failed")
        bad_origin = self.client.post(AUTH + "login/", {}, format="json",
                                       HTTP_X_CSRFTOKEN=self.csrf, HTTP_ORIGIN="https://invalid.example")
        self.assertEqual(bad_origin.status_code, 403)
        self.assertEqual(self.client.get(AUTH + "me/").status_code, 401)

    def test_quota_is_shared_across_clients_and_contains_no_identifier(self):
        for _ in range(10):
            self.assertEqual(self.login(Role.STUDENT, self.student_number, "incorrect").status_code, 401)
        response = self.login(Role.STUDENT, self.student_number)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "rate_limited")
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertTrue(all(self.student_number not in key for key in LoginQuota.objects.values_list("key", flat=True)))
