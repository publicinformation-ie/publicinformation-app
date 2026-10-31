import json
from unittest.mock import patch

from django.urls import reverse

import pytest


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
