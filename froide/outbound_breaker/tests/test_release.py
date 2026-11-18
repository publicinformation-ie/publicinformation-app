from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.utils import timezone

from froide.account.factories import UserFactory
from froide.foirequest.models import DeliveryStatus
from froide.outbound_breaker import guard, tasks
from froide.outbound_breaker.models import BreakerState, HeldMessage, SendEvent

from .conftest_helpers import make_message

SEND = "froide.foirequest.message_handlers.send_foi_mail"


def hold(msg, atts=()):
    BreakerState.get().trip("test")
    with mock.patch("froide.outbound_breaker.guard.notify_maintainer"):
        assert guard.should_hold(msg, list(atts))


@override_settings(OUTBOUND_BREAKER_RELEASE_PER_MINUTE=10)
class ReleaseTest(TestCase):
    def test_release_drains_at_pace(self):
        BreakerState.get().trip("test")
        for _ in range(25):
            hold(make_message())
        with (
            mock.patch(SEND) as send,
            mock.patch.object(tasks.release_held_messages, "apply_async") as again,
        ):
            tasks.release_held_messages()
            self.assertEqual(send.call_count, 10)
            self.assertEqual(again.call_args.kwargs["countdown"], 60)
            tasks.release_held_messages()
            tasks.release_held_messages()
        self.assertEqual(send.call_count, 25)
        self.assertEqual(again.call_count, 2)
        self.assertEqual(HeldMessage.objects.count(), 0)

    def test_release_recalculates_timestamp_and_due_date_and_keeps_attachments(self):
        msg = make_message()
        old = timezone.now() - timedelta(days=3)
        msg.timestamp = old
        msg.save()
        req = msg.request
        req.due_date = old + timedelta(days=28)
        req.save()
        atts = [("proof.jpg", b"bytes", "image/jpeg")]
        hold(msg, atts)
        with mock.patch(SEND) as send:
            tasks.release_held_messages()
        msg.refresh_from_db()
        req.refresh_from_db()
        self.assertTrue(msg.sent)
        self.assertGreater(msg.timestamp, old + timedelta(days=2))
        self.assertGreater(req.due_date, timezone.now() + timedelta(days=1))
        self.assertGreater(req.due_date, old + timedelta(days=28))
        self.assertEqual(send.call_args.kwargs["attachments"], atts)
        self.assertEqual(
            DeliveryStatus.objects.get(message=msg).status,
            DeliveryStatus.Delivery.STATUS_SENDING,
        )

    def test_release_does_not_count_toward_windows(self):
        hold(make_message())
        with mock.patch(SEND):
            tasks.release_held_messages()
        self.assertEqual(SendEvent.objects.count(), 0)

    def test_breaker_closes_only_after_drain(self):
        for _ in range(3):
            hold(make_message())
        with (
            mock.patch(SEND),
            mock.patch.object(tasks.release_held_messages, "apply_async"),
        ):
            tasks.release_held_messages(batch=2)
            self.assertTrue(BreakerState.get().tripped)
            tasks.release_held_messages(batch=2)
        self.assertFalse(BreakerState.get().tripped)

    def test_discard_blocks_accounts_and_depublishes(self):
        user = UserFactory()
        msg = make_message(user=user)
        hold(msg)
        with mock.patch(SEND) as send:
            tasks.discard_and_ban()
        send.assert_not_called()
        user.refresh_from_db()
        msg.request.refresh_from_db()
        self.assertTrue(user.is_blocked)
        self.assertFalse(user.is_active)
        self.assertEqual(msg.request.visibility, msg.request.VISIBILITY.INVISIBLE)
        self.assertEqual(HeldMessage.objects.count(), 0)
        self.assertFalse(BreakerState.get().tripped)

    def test_held_mail_survives_restart(self):
        msg = make_message()
        hold(msg, [("a.pdf", b"x", "application/pdf")])
        held = HeldMessage.objects.get(message_id=msg.pk)  # fresh query
        self.assertFalse(held.message.sent)
        self.assertEqual(
            guard.decode_attachments(held.attachments_json),
            [("a.pdf", b"x", "application/pdf")],
        )
