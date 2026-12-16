import json
import unittest
from urllib.request import urlopen


class GatewayTests(unittest.TestCase):
    def test_health_through_gateway(self):
        with urlopen("http://127.0.0.1:10000/health", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.load(response)["status"], "healthy")
            self.assertIn(
                response.headers.get("x-backend-instance"),
                ("instance-1", "instance-2"),
            )