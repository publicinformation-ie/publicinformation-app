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
    forward.assert_called_once()
    process_mail.delay.assert_not_called()
