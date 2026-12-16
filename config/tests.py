from unittest.mock import patch

from django.test import Client, TestCase, override_settings


@override_settings(DEBUG=False)
class APIInfrastructureTests(TestCase):
    def test_health_and_unknown_api_route(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        response = self.client.get("/api/v1/unknown/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "not_found")

    @patch("config.views.connection.cursor", side_effect=RuntimeError("test-only internal diagnostic"))
    def test_production_api_error_omits_internal_details(self, cursor):
        with self.assertLogs("django.request", level="ERROR"):
            response = Client(raise_request_exception=False).get("/api/v1/health/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"code": "internal_error", "detail": "Request failed.", "fields": {}})
