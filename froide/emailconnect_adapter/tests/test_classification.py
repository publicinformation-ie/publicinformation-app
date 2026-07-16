from email.message import EmailMessage

from froide.emailconnect_adapter.classification import (
    annotate_headers_from_classification,
    is_spam_classified,
)


def test_autoreply_classification_adds_auto_submitted_header():
    msg = EmailMessage()
    payload = {"classification": {"type": "autoresponder", "confidence": "definite"}}

    annotate_headers_from_classification(msg, payload)

    assert msg["Auto-Submitted"] == "auto-replied"


def test_bounce_classification_adds_status_header():
    msg = EmailMessage()
    payload = {"classification": {"type": "bounce", "confidence": "definite"}}

    annotate_headers_from_classification(msg, payload)

    assert msg["Status"] == "5.1.1"


def test_normal_classification_adds_no_headers():
    msg = EmailMessage()
    payload = {"classification": {"type": "normal", "confidence": "definite"}}

    annotate_headers_from_classification(msg, payload)

    assert "Auto-Submitted" not in msg
    assert "Status" not in msg


def test_missing_classification_is_a_no_op():
    msg = EmailMessage()
    payload = {}

    annotate_headers_from_classification(msg, payload)

    assert "Auto-Submitted" not in msg
    assert "Status" not in msg


def test_spam_classification_is_detected():
    payload = {"classification": {"type": "spam", "confidence": "definite"}}
    assert is_spam_classified(payload) is True


def test_normal_classification_is_not_spam():
    payload = {"classification": {"type": "normal", "confidence": "definite"}}
    assert is_spam_classified(payload) is False


def test_missing_classification_is_not_spam():
    assert is_spam_classified({}) is False
