from unittest import mock

from django.test import TestCase, override_settings

from froide.foirequest.models import DeliveryStatus
from froide.outbound_breaker import guard
from froide.outbound_breaker.models import BreakerState, HeldMessage, SendEvent
from froide.practice.constants import PRACTICE_MARKER_KEY
from froide.publicbody.factories import PublicBodyFactory

from .conftest_helpers import make_message

ALERT = "froide.outbound_breaker.guard.notify_maintainer"


class GuardTest(TestCase):
    def _hold(self, n=1, **kw):
        return [guard.should_hold(make_message(**kw), []) for _ in range(n)]

    @override_settings(OUTBOUND_BREAKER_HOURLY_LIMIT=20)
    def test_trips_at_hourly_limit(self):
        with mock.patch(ALERT) as alert:
            res = self._hold(21)
        self.assertEqual(res, [False] * 20 + [True])
        self.assertEqual(alert.call_count, 1)
        self.assertTrue(BreakerState.get().tripped)

    @override_settings(
        OUTBOUND_BREAKER_HOURLY_LIMIT=1000, OUTBOUND_BREAKER_DAILY_LIMIT=100
    )
    def test_trips_at_daily_limit(self):
        with mock.patch(ALERT) as alert:
            res = self._hold(101)
        self.assertEqual(res, [False] * 100 + [True])
        self.assertEqual(alert.call_count, 1)

    def test_tripped_holds_everything_until_released(self):
        BreakerState.get().trip("test")
        with mock.patch(ALERT):
            trusted = make_message()
            trusted.sender_user.is_trusted = True
            self.assertTrue(guard.should_hold(trusted, []))
            self.assertTrue(guard.should_hold(make_message(), []))
        self.assertEqual(SendEvent.objects.count(), 0)

    def test_held_message_not_sent_and_no_delivery_status(self):
        from froide.foirequest.message_handlers import EmailMessageHandler

        BreakerState.get().trip("test")
        msg = make_message()
        ts = msg.timestamp
        with mock.patch("froide.foirequest.message_handlers.send_foi_mail") as send:
            EmailMessageHandler(msg).run_send(attachments=[])
        send.assert_not_called()
        msg.refresh_from_db()
        self.assertFalse(msg.sent)
        self.assertEqual(msg.timestamp, ts)
        self.assertFalse(DeliveryStatus.objects.filter(message=msg).exists())
        self.assertTrue(HeldMessage.objects.filter(message=msg).exists())

    def test_held_message_persists_attachments(self):
        BreakerState.get().trip("test")
        msg = make_message()
        atts = [("proof.jpg", b"\xff\xd8binary", "image/jpeg")]
        with mock.patch(ALERT):
            self.assertTrue(guard.should_hold(msg, atts))
        held = HeldMessage.objects.get(message=msg)
        self.assertEqual(guard.decode_attachments(held.attachments_json), atts)

    def test_practice_mail_excluded(self):
        pb = PublicBodyFactory(extra_data={PRACTICE_MARKER_KEY: True})
        BreakerState.get().trip("test")
        self.assertFalse(guard.should_hold(make_message(public_body=pb), []))
        BreakerState.objects.update(tripped=False)
        self.assertFalse(guard.should_hold(make_message(public_body=pb), []))
        self.assertEqual(SendEvent.objects.count(), 0)

    def test_counter_failure_latches(self):
        msg = make_message()
        with (
            mock.patch(ALERT) as alert,
            mock.patch.object(
                guard, "_count_since", side_effect=RuntimeError("db down")
            ),
        ):
            self.assertTrue(guard.should_hold(msg, []))
        state = BreakerState.get()
        self.assertTrue(state.tripped)
        self.assertEqual(state.reason, "counter failure")
        self.assertTrue(HeldMessage.objects.filter(message=msg).exists())
        self.assertEqual(alert.call_count, 1)
        # counter healthy again: still held
        with mock.patch(ALERT):
            self.assertTrue(guard.should_hold(make_message(), []))
        self.assertEqual(SendEvent.objects.count(), 0)

    def test_alert_failure_does_not_unhold(self):
        from froide.outbound_breaker import alerts

        BreakerState.get().trip("test")
        with mock.patch.object(alerts.subprocess, "run", side_effect=OSError("x")):
            alerts.notify_maintainer("s", "b")  # must not raise
        BreakerState.objects.update(tripped=False)
        msg = make_message()
        with mock.patch(ALERT, side_effect=RuntimeError("alert boom")):
            with override_settings(OUTBOUND_BREAKER_HOURLY_LIMIT=0):
                held = guard.should_hold(msg, [])
        self.assertTrue(held)
        self.assertTrue(BreakerState.get().tripped)
        self.assertTrue(HeldMessage.objects.filter(message=msg).exists())
