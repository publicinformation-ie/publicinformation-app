from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings

from froide.outbound_breaker import alerts, guard, tasks
from froide.outbound_breaker.models import BreakerState, HeldMessage

from .conftest_helpers import make_message

POST = "froide.outbound_breaker.alerts.requests.post"
URL = "https://hc.example/ping/abc"


@override_settings(
    OUTBOUND_BREAKER_HEALTHCHECKS_URL=URL,
    MANAGERS=[("Maintainer", "m@example.com")],
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class AlertTests(TestCase):
    def _trip(self):
        with override_settings(OUTBOUND_BREAKER_HOURLY_LIMIT=0):
            return guard.should_hold(make_message(), [])

    def test_trip_sends_email_and_fail_ping(self):
        with (
            mock.patch(POST) as post,
            mock.patch("froide.foirequest.foi_mail.send_foi_mail") as foi,
        ):
            self.assertTrue(self._trip())
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn("hourly limit", body)
        self.assertIn("Messages held: 1", body)
        self.assertIn("Top senders", body)
        self.assertIn("user id", body)
        self.assertIn("Release or Discard", body)
        self.assertEqual(mail.outbox[0].to, ["m@example.com"])
        foi.assert_not_called()
        self.assertEqual(post.call_args[0][0], URL + "/fail")
        self.assertEqual(post.call_args[1]["timeout"], 10)

    def test_email_failure_does_not_raise_or_unhold(self):
        with mock.patch.object(alerts, "mail_managers", side_effect=OSError("x")):
            self.assertTrue(self._trip())
        self.assertTrue(BreakerState.get().tripped)
        self.assertEqual(HeldMessage.objects.count(), 1)

    def test_ping_failure_does_not_raise_or_unhold(self):
        for exc in (OSError("x"), TimeoutError("t")):
            BreakerState.objects.update(tripped=False)
            with mock.patch(POST, side_effect=exc):
                alerts.ping_healthchecks(True, "m")
                self.assertTrue(self._trip())
            self.assertTrue(BreakerState.get().tripped)
        self.assertTrue(HeldMessage.objects.exists())

    def test_empty_url_no_http(self):
        with override_settings(OUTBOUND_BREAKER_HEALTHCHECKS_URL=""):
            with mock.patch(POST) as post:
                alerts.ping_healthchecks(True, "m")
                alerts.ping_healthchecks(False, "m")
        post.assert_not_called()

    def test_ping_ok_url_and_body_cap(self):
        with mock.patch(POST) as post:
            alerts.ping_healthchecks(True, "x" * 5000)
        self.assertEqual(post.call_args[0][0], URL)
        self.assertEqual(len(post.call_args[1]["data"]), 1000)

    def test_report_state_closed_does_not_create_row(self):
        with mock.patch(POST) as post:
            self.assertEqual(tasks.report_state(), "ok")
        self.assertEqual(post.call_args[0][0], URL)
        self.assertFalse(BreakerState.objects.exists())

    def test_report_state_tripped(self):
        BreakerState.get().trip("why")
        with mock.patch(POST) as post:
            self.assertEqual(tasks.report_state(), "tripped")
        self.assertEqual(post.call_args[0][0], URL + "/fail")
        self.assertIn("held 0", post.call_args[1]["data"].decode())

    def test_close_after_drain_pings_ok(self):
        BreakerState.get().trip("why")
        with mock.patch(POST) as post:
            tasks.release_held_messages()
        self.assertEqual(post.call_args[0][0], URL)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("closed", mail.outbox[0].subject)
        self.assertFalse(BreakerState.get().tripped)

    def test_close_after_discard_pings_ok(self):
        BreakerState.get().trip("why")
        with mock.patch(POST) as post:
            tasks.discard_and_ban()
        self.assertEqual(post.call_args[0][0], URL)
        self.assertEqual(len(mail.outbox), 1)
