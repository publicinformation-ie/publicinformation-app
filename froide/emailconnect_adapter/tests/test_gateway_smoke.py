import base64
import json
import os
from unittest.mock import patch

from django.urls import reverse

import pytest

from froide.emailconnect_adapter import views


def _payload(recipient, headers=None):
    return {
        "message": {
            "sender": {"email": "sender@example.com"},
            "recipient": {"email": recipient},
            "subject": "Gateway smoke",
            "content": {"text": "body", "html": ""},
            "date": "2026-10-31T00:00:00Z",
            "headers": headers or [],
            "attachments": [],
        },
        "classification": {"type": "normal", "confidence": "definite", "signals": []},
        "envelope": {"messageId": "<smoke-1@in.publicinformation.ie>"},
    }


def _post(client, payload, token="tok"):
    return client.post(
        reverse("emailconnect-webhook") + f"?token={token}",
        data=json.dumps(payload),
        content_type="application/json",
    )


@pytest.fixture
def mocks(settings):
    settings.EMAILCONNECT_WEBHOOK_TOKEN = "tok"
    with (
        patch("froide.emailconnect_adapter.views.process_mail") as process_mail,
        patch("froide.emailconnect_adapter.views.create_deferred") as create_deferred,
        patch(
            "froide.emailconnect_adapter.views.forward_to_practice_responder"
        ) as forward,
    ):
        yield process_mail, create_deferred, forward


@pytest.mark.django_db
@pytest.mark.parametrize(
    "recipient",
    [
        "smoketest@in.publicinformation.ie",
        "SmokeTest+abc@in.publicinformation.ie",
    ],
)
def test_smoketest_envelope_recipient_is_acknowledged_and_not_stored(
    client, mocks, recipient
):
    process_mail, create_deferred, forward = mocks
    response = _post(client, _payload(recipient))
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "smoke": True}
    process_mail.delay.assert_not_called()
    create_deferred.assert_not_called()
    forward.assert_not_called()


@pytest.mark.django_db
def test_smoketest_in_a_header_only_is_not_short_circuited(client, mocks):
    process_mail, _create_deferred, _forward = mocks
    payload = _payload(
        "someone@in.publicinformation.ie",
        headers=[{"name": "To", "value": "smoketest@in.publicinformation.ie"}],
    )
    response = _post(client, payload)
    assert response.status_code == 200
    assert "smoke" not in response.json()
    process_mail.delay.assert_called_once()


@pytest.mark.django_db
def test_wrong_token_is_rejected_before_the_smoketest_short_circuit(client, mocks):
    process_mail, create_deferred, forward = mocks
    response = _post(
        client, _payload("smoketest@in.publicinformation.ie"), token="wrong"
    )
    assert response.status_code == 401
    process_mail.delay.assert_not_called()
    create_deferred.assert_not_called()
    forward.assert_not_called()


@pytest.mark.django_db
def test_body_above_djangos_default_limit_is_accepted(client, mocks):
    # ~19 MiB of JSON, the size the gateway's maxPayloadBytes allows. No
    # DATA_UPLOAD_MAX_MEMORY_SIZE override: Django's 2.5 MiB default applies.
    process_mail, _create_deferred, _forward = mocks
    payload = _payload("request-42@in.publicinformation.ie")
    payload["message"]["attachments"] = [
        {
            "filename": "big.bin",
            "contentType": "application/octet-stream",
            "size": 14 * 1024 * 1024,
            "content": base64.b64encode(os.urandom(14 * 1024 * 1024)).decode(),
            "excluded": False,
        }
    ]
    response = _post(client, payload)
    assert response.status_code == 200
    process_mail.delay.assert_called_once()


@pytest.mark.django_db
def test_body_above_the_webhook_limit_is_rejected_with_413(client, mocks):
    process_mail, create_deferred, forward = mocks
    response = client.post(
        reverse("emailconnect-webhook") + "?token=tok",
        data=b"x" * (views.MAX_WEBHOOK_BODY_BYTES + 1),
        content_type="application/json",
    )
    assert response.status_code == 413
    process_mail.delay.assert_not_called()
    create_deferred.assert_not_called()
    forward.assert_not_called()


def test_global_upload_limit_is_left_at_djangos_default(settings):
    # Froide derives its tus chunk size from this; raising it is a deliberate
    # decision, not something to drift into.
    assert settings.DATA_UPLOAD_MAX_MEMORY_SIZE == 2621440
