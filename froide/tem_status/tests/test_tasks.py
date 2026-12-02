import threading
from datetime import timedelta
from unittest import mock

from django.db import connection
from django.utils import timezone

import pytest

from froide.foirequest.models import DeliveryStatus
from froide.foirequest.signals import record_delivery_status
from froide.foirequest.tests.factories import FoiMessageFactory
from froide.problem.models import ProblemReport

from ..client import TemApiError
from ..models import TemDeliveryStatus
from ..tasks import poll_delivery_status

POLL = "froide.tem_status.tasks.poll_delivery_status"
CLIENT = "froide.tem_status.tasks.get_client"
PROVIDER_ID = "00000000-0000-4000-8000-0000000000%02d"


class FakeClient:
    def __init__(self, recent=None, by_id=None, error=None):
        self.recent = recent or []
        self.by_id = by_id or {}
        self.error = error
        self.list_since = None
        self.id_lookups = []

    def list_emails(self, since=None):
        self.list_since = since
        if self.error is not None:
            raise self.error
        return iter(self.recent)

    def get_email(self, message_id):
        self.id_lookups.append(message_id)
        return self.by_id.get(message_id)


def make_tracked(number, status="sending", created=None, provider_id=None):
    message = FoiMessageFactory.create()
    DeliveryStatus.objects.create(message=message, status=status)
    tracking = TemDeliveryStatus.objects.create(
        message=message,
        provider_message_id=provider_id or PROVIDER_ID % number,
        created=created or timezone.now(),
    )
    return message, tracking


def delivered(provider_id):
    return {
        "message_id": provider_id,
        "status": "sent",
        "status_details": "success",
        "flags": [],
        "last_tries": [{"code": 250, "message": "accepted"}],
    }


def soft_bounce(provider_id):
    return {
        "message_id": provider_id,
        "status": "sending",
        "status_details": "",
        "flags": ["soft_bounce"],
        "last_tries": [{"code": 451, "message": "try later"}],
    }


def hard_bounce(provider_id):
    return {
        "message_id": provider_id,
        "status": "failed",
        "status_details": "dropped",
        "flags": ["mailbox_not_found"],
        "last_tries": [{"code": -1, "message": "recipient doesn't accept emails"}],
    }


@pytest.fixture
def tracking_enabled(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    settings.TEM_DELIVERY_LOOKBACK_HOURS = 48
    settings.TEM_DELIVERY_MAX_OLDER_LOOKUPS = 50
    return settings


@pytest.mark.django_db
def test_poll_matches_recent_and_checks_older_by_id(tracking_enabled):
    message_a, _ = make_tracked(1)
    message_b, _ = make_tracked(2, created=timezone.now() - timedelta(days=3))
    client = FakeClient(
        recent=[delivered(PROVIDER_ID % 1)],
        by_id={PROVIDER_ID % 2: soft_bounce(PROVIDER_ID % 2)},
    )

    with mock.patch(CLIENT, return_value=client):
        summary = poll_delivery_status()

    assert DeliveryStatus.objects.get(message=message_a).status == "sent"
    assert DeliveryStatus.objects.get(message=message_b).status == "deferred"
    assert client.id_lookups == [PROVIDER_ID % 2]
    assert summary == {"tracked": 2, "updated": 2}


@pytest.mark.django_db
def test_poll_updates_only_on_change(tracking_enabled):
    message, _ = make_tracked(1)
    client = FakeClient(recent=[delivered(PROVIDER_ID % 1)])

    with mock.patch(CLIENT, return_value=client):
        with mock.patch(
            "froide.tem_status.tasks.record_delivery_status",
            wraps=record_delivery_status,
        ) as record:
            first = poll_delivery_status()
            second = poll_delivery_status()

    assert first["updated"] == 1
    assert second["updated"] == 0
    assert record.call_count == 1
    assert DeliveryStatus.objects.get(message=message).status == "sent"


@pytest.mark.django_db
def test_policy_failure_records_failed_without_bounce_report(tracking_enabled):
    message, _ = make_tracked(1)
    blocked = {
        "message_id": PROVIDER_ID % 1,
        "status": "failed",
        "status_details": "blocked",
        "flags": ["blocklisted"],
        "last_tries": [],
    }
    client = FakeClient(recent=[blocked])

    with mock.patch(CLIENT, return_value=client):
        poll_delivery_status()
        poll_delivery_status()

    assert DeliveryStatus.objects.get(message=message).status == "failed"
    assert not ProblemReport.objects.filter(
        message=message, kind=ProblemReport.PROBLEM.BOUNCE_PUBLICBODY
    ).exists()


@pytest.mark.django_db
def test_hard_bounce_creates_one_report_across_polls(tracking_enabled):
    message, _ = make_tracked(1)
    client = FakeClient(recent=[hard_bounce(PROVIDER_ID % 1)])

    with mock.patch(CLIENT, return_value=client):
        poll_delivery_status()
        poll_delivery_status()

    assert DeliveryStatus.objects.get(message=message).status == "bounced"
    assert (
        ProblemReport.objects.filter(
            message=message, kind=ProblemReport.PROBLEM.BOUNCE_PUBLICBODY
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_delivered_transition_sends_one_confirmation(tracking_enabled):
    message, _ = make_tracked(1)
    client = FakeClient(recent=[delivered(PROVIDER_ID % 1)])

    with mock.patch(CLIENT, return_value=client):
        with mock.patch(
            "froide.foirequest.signals.send_foimessage_sent_confirmation"
        ) as confirm:
            poll_delivery_status()
            poll_delivery_status()

    assert confirm.call_count == 1


@pytest.mark.django_db
def test_final_messages_are_not_polled(tracking_enabled):
    make_tracked(1, status="sent")
    client = FakeClient(recent=[])

    with mock.patch(CLIENT, return_value=client) as get_client:
        summary = poll_delivery_status()

    get_client.assert_not_called()
    assert summary == {"tracked": 0, "updated": 0}


@pytest.mark.django_db
def test_api_failure_leaves_status_unchanged(tracking_enabled, caplog):
    message, _ = make_tracked(1)
    client = FakeClient(error=TemApiError("boom"))

    with mock.patch(CLIENT, return_value=client):
        with caplog.at_level("ERROR"):
            poll_delivery_status()

    assert DeliveryStatus.objects.get(message=message).status == "sending"
    assert "recent listing failed" in caplog.text


@pytest.mark.django_db
def test_disabled_poll_is_a_noop(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = False
    message, _ = make_tracked(1)

    with mock.patch(CLIENT) as get_client:
        summary = poll_delivery_status()

    get_client.assert_not_called()
    assert summary == {"tracked": 0, "updated": 0}
    assert DeliveryStatus.objects.get(message=message).status == "sending"


@pytest.mark.django_db(transaction=True)
def test_overlapping_polls_create_one_bounce_report(tracking_enabled):
    message, _ = make_tracked(1)
    client = FakeClient(recent=[hard_bounce(PROVIDER_ID % 1)])
    barrier = threading.Barrier(2)
    errors = []

    def run():
        try:
            barrier.wait(timeout=5)
            poll_delivery_status()
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)
        finally:
            connection.close()

    with mock.patch(CLIENT, return_value=client):
        threads = [threading.Thread(target=run) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

    assert errors == []
    assert (
        ProblemReport.objects.filter(
            message=message, kind=ProblemReport.PROBLEM.BOUNCE_PUBLICBODY
        ).count()
        == 1
    )
