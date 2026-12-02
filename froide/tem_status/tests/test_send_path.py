from unittest import mock

import pytest

from froide.foirequest.foi_mail import FoiMailResult, send_foi_mail
from froide.foirequest.message_handlers import EmailMessageHandler
from froide.foirequest.models import DeliveryStatus
from froide.foirequest.tests.factories import FoiMessageFactory

from ..models import TemDeliveryStatus

QUEUE_ID = "9a6ae492-1111-4222-8333-444455556666"
SEND = "froide.foirequest.message_handlers.send_foi_mail"


def _send(message):
    EmailMessageHandler(message).run_send()


@pytest.mark.django_db
def test_run_send_records_queue_id_when_tracking_enabled(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=FoiMailResult(1, QUEUE_ID)):
        _send(message)

    tracking = TemDeliveryStatus.objects.get(message=message)
    assert tracking.provider_message_id == QUEUE_ID
    assert DeliveryStatus.objects.get(message=message).status == "sending"
    message.refresh_from_db()
    assert message.sent is True


@pytest.mark.django_db
def test_run_send_without_queue_id_records_nothing(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=FoiMailResult(1, None)):
        _send(message)

    assert not TemDeliveryStatus.objects.filter(message=message).exists()
    assert DeliveryStatus.objects.get(message=message).status == "sending"
    message.refresh_from_db()
    assert message.sent is True


@pytest.mark.django_db
def test_run_send_with_backend_failure_records_no_queue_id(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=FoiMailResult(0, None)):
        _send(message)

    assert not TemDeliveryStatus.objects.filter(message=message).exists()


@pytest.mark.django_db
def test_run_send_tracking_disabled_records_nothing(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = False
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=FoiMailResult(1, QUEUE_ID)):
        _send(message)

    assert not TemDeliveryStatus.objects.filter(message=message).exists()
    assert DeliveryStatus.objects.get(message=message).status == "sending"


@pytest.mark.django_db
def test_run_send_tolerates_non_result_return_value(settings):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=1):
        _send(message)

    assert not TemDeliveryStatus.objects.filter(message=message).exists()


@pytest.mark.django_db
def test_run_send_tracking_write_failure_does_not_break_send(settings, caplog):
    settings.TEM_DELIVERY_TRACKING_ENABLED = True
    message = FoiMessageFactory.create()

    with mock.patch(SEND, return_value=FoiMailResult(1, QUEUE_ID)):
        with mock.patch(
            "froide.tem_status.models.TemDeliveryStatus.objects.update_or_create",
            side_effect=RuntimeError("db down"),
        ):
            with caplog.at_level("ERROR"):
                _send(message)

    message.refresh_from_db()
    assert message.sent is True
    assert "Could not store TEM provider id" in caplog.text


def test_send_foi_mail_returns_queue_id_from_provider_response(settings):
    backend = mock.Mock()
    backend.last_data_response = (
        250,
        b"2.0.0 OK: queued as " + QUEUE_ID.encode(),
    )
    backend.send_messages.return_value = 1

    with mock.patch("froide.foirequest.foi_mail.get_connection", return_value=backend):
        result = send_foi_mail(
            "Subject",
            "Body",
            "requester@publicinformation.ie",
            ["body@example.org"],
        )

    assert result == FoiMailResult(1, QUEUE_ID)


def test_send_foi_mail_without_provider_response_returns_no_queue_id(settings):
    result = send_foi_mail(
        "Subject",
        "Body",
        "requester@publicinformation.ie",
        ["body@example.org"],
    )

    assert result == FoiMailResult(1, None)
