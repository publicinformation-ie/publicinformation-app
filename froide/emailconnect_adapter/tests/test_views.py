import json
from unittest import mock

from django.test import Client, override_settings
from django.urls import reverse

from .conftest import _load


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_wrong_token_returns_401():
    client = Client()
    url = reverse("emailconnect-webhook", kwargs={"token": "wrong-token"})
    response = client.post(
        url,
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
    )
    assert response.status_code == 401


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_verification_challenge_is_echoed_back():
    client = Client()
    url = reverse("emailconnect-webhook", kwargs={"token": "test-token-abc123"})
    payload = {"type": "webhook_verification", "verification_token": "55976"}
    response = client.post(
        url, data=json.dumps(payload), content_type="application/json"
    )

    assert response.status_code == 200
    assert response.json()["verification_token"] == "55976"


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
@mock.patch("froide.emailconnect_adapter.views.process_mail")
def test_message_payload_dispatches_to_process_mail(mock_process_mail):
    client = Client()
    url = reverse("emailconnect-webhook", kwargs={"token": "test-token-abc123"})
    payload = _load("reply_no_attachment.json")

    response = client.post(
        url, data=json.dumps(payload), content_type="application/json"
    )

    assert response.status_code == 200
    assert mock_process_mail.delay.called
    (mail_bytes,), _kwargs = mock_process_mail.delay.call_args
    assert b"Re: FOI request" in mail_bytes


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_payload_without_message_is_ignored():
    client = Client()
    url = reverse("emailconnect-webhook", kwargs={"token": "test-token-abc123"})
    payload = {"type": "some_other_event"}

    response = client.post(
        url, data=json.dumps(payload), content_type="application/json"
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_get_request_not_allowed():
    client = Client()
    url = reverse("emailconnect-webhook", kwargs={"token": "test-token-abc123"})
    response = client.get(url)
    assert response.status_code == 405
