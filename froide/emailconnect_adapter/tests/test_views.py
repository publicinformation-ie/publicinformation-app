import json
import logging
from unittest import mock

from django.test import Client, override_settings
from django.urls import reverse

from .conftest import SIGNING_SECRET, _load, post_signed, sign

TOKEN = "test-token-abc123"
URL_NAME = "emailconnect-webhook"


def _post_raw(body, headers=None, query=""):
    return Client().post(
        reverse(URL_NAME) + query,
        data=body,
        content_type="application/json",
        headers=headers or {},
    )


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_webhook_accepts_valid_signature():
    response = post_signed(
        Client(),
        reverse(URL_NAME),
        {"type": "webhook_verification", "verification_token": "55976"},
    )
    assert response.status_code == 200
    assert response.json()["verification_token"] == "55976"


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_webhook_rejects_bad_signature():
    body = json.dumps({"type": "webhook_verification"})
    response = _post_raw(body, {"X-Webhook-Signature": sign(body, "other-secret")})
    assert response.status_code == 403


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_webhook_rejects_missing_signature_when_token_absent():
    response = _post_raw(json.dumps({"type": "webhook_verification"}))
    assert response.status_code == 403


@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN=TOKEN, EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET
)
def test_webhook_accepts_query_token_during_cutover():
    response = _post_raw(
        json.dumps({"type": "webhook_verification", "verification_token": "1"}),
        query=f"?token={TOKEN}",
    )
    assert response.status_code == 200


@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN=TOKEN, EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET
)
def test_wrong_query_token_rejected():
    response = _post_raw(
        json.dumps({"type": "webhook_verification"}), query="?token=wrong"
    )
    assert response.status_code == 403


@override_settings(
    EMAILCONNECT_WEBHOOK_TOKEN="", EMAILCONNECT_WEBHOOK_SIGNING_SECRET=""
)
def test_empty_secrets_never_authenticate():
    body = json.dumps({"type": "webhook_verification"})
    # An empty secret must not validate the signature an empty key would make.
    assert _post_raw(body, {"X-Webhook-Signature": sign(body, "")}).status_code == 403
    assert _post_raw(body, query="?token=").status_code == 403
    assert _post_raw(body).status_code == 403


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_signature_over_raw_body():
    payload = {"type": "webhook_verification", "verification_token": "1"}
    signed_body = json.dumps(payload)
    resent_body = json.dumps(payload, separators=(",", ":"))  # same data
    assert signed_body != resent_body
    response = _post_raw(resent_body, {"X-Webhook-Signature": sign(signed_body)})
    assert response.status_code == 403


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
@mock.patch("froide.emailconnect_adapter.views.process_mail")
def test_unauthenticated_smoketest_is_rejected_not_acknowledged(mock_process_mail):
    payload = _load("reply_no_attachment.json")
    payload["message"]["recipient"] = {"email": "smoketest@in.publicinformation.ie"}
    response = _post_raw(json.dumps(payload))
    assert response.status_code == 403
    assert b"smoke" not in response.content


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_token_not_logged(caplog):
    caplog.set_level(logging.DEBUG)
    nonce = "nonce-77123"
    body = json.dumps({"type": "webhook_verification", "verification_token": nonce})
    sig = sign(body)
    _post_raw(body, {"X-Webhook-Signature": sig})
    _post_raw(body, {"X-Webhook-Signature": sig[::-1]}, query="?token=leaky-token-1")
    text = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (nonce, sig, sig[::-1], "leaky-token-1", SIGNING_SECRET):
        assert secret not in text


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
@mock.patch("froide.emailconnect_adapter.views.process_mail")
def test_message_payload_dispatches_to_process_mail(mock_process_mail):
    response = post_signed(
        Client(), reverse(URL_NAME), _load("reply_no_attachment.json")
    )
    assert response.status_code == 200
    (mail_bytes,), _kwargs = mock_process_mail.delay.call_args
    assert b"Re: FOI request" in mail_bytes


@override_settings(EMAILCONNECT_WEBHOOK_SIGNING_SECRET=SIGNING_SECRET)
def test_payload_without_message_is_ignored():
    response = post_signed(Client(), reverse(URL_NAME), {"type": "some_other_event"})
    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}


@override_settings(EMAILCONNECT_WEBHOOK_TOKEN=TOKEN)
def test_token_in_url_path_is_no_longer_accepted():
    response = Client().post(
        f"/api/emailconnect-webhook/{TOKEN}/",
        data=json.dumps({"type": "webhook_verification"}),
        content_type="application/json",
    )
    assert response.status_code == 404


def test_get_request_not_allowed():
    assert Client().get(reverse(URL_NAME)).status_code == 405
