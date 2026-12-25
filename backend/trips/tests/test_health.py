from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.throttling import AnonRateThrottle


class HealthTests(SimpleTestCase):
    def test_health_says_ok(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


@patch.dict(AnonRateThrottle.THROTTLE_RATES, anon="2/min")
class RequestLimitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()  # earlier requests are counted in the cache

    def test_too_many_requests_are_refused(self):
        # Two letters are too short to search for, so this asks no other service.
        answers = [self.client.get("/api/places/?q=da").status_code for _ in range(3)]

        self.assertEqual(answers, [200, 200, 429])

    def test_the_health_check_has_no_limit(self):
        answers = {self.client.get("/api/health/").status_code for _ in range(5)}

        self.assertEqual(answers, {200})
