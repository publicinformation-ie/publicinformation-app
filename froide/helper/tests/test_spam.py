from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings

from froide.helper.spam import too_many_actions


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-too-many-actions",
        }
    }
)
class TooManyActionsLoggingTest(TestCase):
    def setUp(self):
        cache.clear()
        self.factory = RequestFactory()

    def test_logs_warning_when_threshold_exceeded(self):
        request = self.factory.post("/", REMOTE_ADDR="203.0.113.5")
        for _ in range(4):
            too_many_actions(request, "signup", threshold=3, increment=True)

        with self.assertLogs("froide.helper.spam", level="WARNING") as logs:
            result = too_many_actions(request, "signup", threshold=3, increment=False)

        self.assertTrue(result)
        self.assertIn("signup", logs.output[0])
        self.assertIn("203.0.113.5", logs.output[0])

    def test_no_log_when_under_threshold(self):
        request = self.factory.post("/", REMOTE_ADDR="203.0.113.6")
        too_many_actions(request, "signup", threshold=3, increment=True)

        with self.assertNoLogs("froide.helper.spam", level="WARNING"):
            result = too_many_actions(request, "signup", threshold=3, increment=False)

        self.assertFalse(result)
