import unittest

from fastapi.testclient import TestClient

from app.main import app


class ApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_slow_endpoint_returns_success(self):
        response = self.client.get("/api/slow", params={"seconds": 0})
        self.assertEqual(response.status_code, 200)

    def test_fail_endpoint_returns_requested_status(self):
        response = self.client.get("/api/fail", params={"code": 503})
        self.assertEqual(response.status_code, 503)