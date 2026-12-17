from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient, APITestCase

from ..authentication import issue_refresh
from ..models import Role, User
from ..provisioning import provision_academic_account
from ..sessions import rotate_refresh
from .test_login import AUTH


class SessionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.password = "session-test-password"
        provision_academic_account(Role.SUPPORTER, "test-support", "Test", "Supporter", cls.password)

    def setUp(self):
        self.client = APIClient(enforce_csrf_checks=True)
        csrf = self.client.get(AUTH + "csrf/").data["csrf_token"]
        response = self.client.post(AUTH + "login/", {
            "login_type": Role.SUPPORTER, "supporter_code": "test-support", "password": self.password,
        }, format="json", HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200, response.data)
        self.csrf = response.data["csrf_token"]
        self.refresh = response.cookies["ticketing_refresh"].value

    def test_refresh_rotates_and_replay_does_not_clear_new_cookie(self):
        rotated = self.client.post(AUTH + "refresh/", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(rotated.status_code, 200, rotated.data)
        new_refresh = rotated.cookies["ticketing_refresh"].value
        self.assertNotEqual(new_refresh, self.refresh)
        self.client.cookies["ticketing_refresh"] = self.refresh
        replay = self.client.post(AUTH + "refresh/", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(replay.status_code, 401)
        self.assertEqual(replay.data["code"], "invalid_refresh")
        self.assertNotIn("ticketing_refresh", replay.cookies)
        self.client.cookies["ticketing_refresh"] = new_refresh
        self.assertEqual(self.client.post(AUTH + "refresh/", HTTP_X_CSRFTOKEN=self.csrf).status_code, 200)

    def test_logout_revokes_refresh_and_can_be_repeated(self):
        for _ in range(2):
            response = self.client.post(AUTH + "logout/", HTTP_X_CSRFTOKEN=self.csrf)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response.cookies["ticketing_refresh"]["max-age"], 0)
        self.client.cookies["ticketing_refresh"] = self.refresh
        self.assertEqual(self.client.post(AUTH + "refresh/", HTTP_X_CSRFTOKEN=self.csrf).status_code, 401)

    def test_refresh_and_logout_require_csrf(self):
        self.assertEqual(self.client.post(AUTH + "refresh/").status_code, 403)
        self.assertEqual(self.client.post(AUTH + "logout/").status_code, 403)


class RefreshConcurrencyTests(TransactionTestCase):
    def test_only_one_request_can_rotate_the_same_refresh(self):
        provision_academic_account(Role.SUPPORTER, "test-race", "Test", "Supporter", "test-race-password")
        user = User.objects.get(login_name="supporter:TEST-RACE")
        refresh = str(issue_refresh(user))
        barrier = Barrier(2, timeout=10)

        def attempt():
            try:
                barrier.wait()
                return rotate_refresh(refresh) is not None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: attempt(), range(2)))
        self.assertEqual(sorted(results), [False, True])
