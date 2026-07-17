import json
from unittest import mock

from django.test import Client, override_settings
from django.urls import reverse

from .conftest import _load


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_wrong_token_returns_401():
    client = Client()
    url = reverse("emailconnect-webhook")
    response = client.post(
        url,
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_missing_authorization_header_returns_401():
    client = Client()
    url = reverse("emailconnect-webhook")
    response = client.post(
        url,
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
    )
    assert response.status_code == 401


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_malformed_authorization_header_returns_401():
    client = Client()
    url = reverse("emailconnect-webhook")
    # Missing the required "Bearer " prefix.
    response = client.post(
        url,
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
        headers={"Authorization": "test-token-abc123"},
    )
    assert response.status_code == 401


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_token_in_url_path_is_no_longer_accepted():
    client = Client()
    # The old F2-vulnerable route shape must be gone entirely, not just
    # rejected by auth -- it should 404 at the URLconf.
    response = client.post(
        "/api/emailconnect-webhook/test-token-abc123/",
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
    )
    assert response.status_code == 404


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_verification_challenge_is_echoed_back():
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = {"type": "webhook_verification", "verification_token": "55976"}
    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )

    assert response.status_code == 200
    assert response.json()["verification_token"] == "55976"


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
@mock.patch("froide.emailconnect_adapter.views.process_mail")
def test_message_payload_dispatches_to_process_mail(mock_process_mail):
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = _load("reply_no_attachment.json")

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )

    assert response.status_code == 200
    assert mock_process_mail.delay.called
    (mail_bytes,), _kwargs = mock_process_mail.delay.call_args
    assert b"Re: FOI request" in mail_bytes


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_payload_without_message_is_ignored():
    client = Client()
    url = reverse("emailconnect-webhook")
    payload = {"type": "some_other_event"}

    response = client.post(
        url,
        data=json.dumps(payload),
        content_type="application/json",
        headers={"Authorization": "Bearer test-token-abc123"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN="test-token-abc123")
def test_get_request_not_allowed():
    client = Client()
    url = reverse("emailconnect-webhook")
    response = client.get(url, headers={"Authorization": "Bearer test-token-abc123"})
    assert response.status_code == 405
