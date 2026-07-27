import json
from unittest.mock import patch

from django.urls import reverse

import pytest

from froide.practice.constants import PRACTICE_BODY_EMAIL


@pytest.fixture
def practice_payload():
    return {
        "message": {
            "sender": {"email": "requester+abc123@in.publicinformation.ie"},
            "recipient": {"email": PRACTICE_BODY_EMAIL},
            "subject": "FOI Request",
            "content": {"text": "body", "html": ""},
            "date": "2026-07-27T00:00:00Z",
            "attachments": [],
        },
        "envelope": {"messageId": "test-1"},
    }


@pytest.mark.django_db
def test_practice_recipient_forwards_and_skips_process_mail(
    client, settings, practice_payload
):
    settings.EMAILCONNECT_WEBHOOK_TOKEN = "tok"
    with (
        patch(
            "froide.emailconnect_adapter.views.forward_to_practice_responder",
            return_value=True,
        ) as forward,
        patch("froide.emailconnect_adapter.views.process_mail") as process_mail,
    ):
        response = client.post(
            reverse("emailconnect-webhook") + "?token=tok",
            data=json.dumps(practice_payload),
            content_type="application/json",
        )
    assert response.status_code == 200
    forward.assert_called_once_with(practice_payload)
    process_mail.delay.assert_not_called()


def test_forward_to_practice_responder_posts_the_payload_as_json(settings):
    from froide.emailconnect_adapter.practice_forward import (
        forward_to_practice_responder,
    )

    settings.PRACTICE_RESPONDER_URL = "http://127.0.0.1:8090/inbound"
    settings.PRACTICE_RESPONDER_TOKEN = "shared-secret"
    payload = {"message": {"recipient": {"email": PRACTICE_BODY_EMAIL}}}

    with patch("froide.emailconnect_adapter.practice_forward.requests.post") as post:
        post.return_value.raise_for_status.return_value = None
        assert forward_to_practice_responder(payload) is True

    post.assert_called_once_with(
        "http://127.0.0.1:8090/inbound",
        params={"token": "shared-secret"},
        json=payload,
        timeout=5,
    )
