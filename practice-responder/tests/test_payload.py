from practice_responder.payload import InboundMail, is_verification, parse_inbound

PAYLOAD = {
    "message": {
        "subject": "Records about the fictional canal",
        "date": "2026-07-25T10:00:00Z",
        "sender": {"name": "A Learner", "email": "Abc123@In.PublicInformation.IE"},
        "recipient": {"name": "Practice", "email": "PRACTICE@publicinformation.ie"},
        "content": {"text": "Please send me all records.", "html": "<p>x</p>"},
    },
    "envelope": {"messageId": "<msg-1@mail.example>"},
}


def test_parse_extracts_normalised_addresses():
    mail = parse_inbound(PAYLOAD)
    assert isinstance(mail, InboundMail)
    assert mail.sender == "abc123@in.publicinformation.ie"
    assert mail.recipient == "practice@publicinformation.ie"


def test_parse_extracts_subject_message_id_and_text():
    mail = parse_inbound(PAYLOAD)
    assert mail.subject == "Records about the fictional canal"
    assert mail.message_id == "<msg-1@mail.example>"
    assert mail.text == "Please send me all records."


def test_parse_returns_none_when_there_is_no_message():
    assert parse_inbound({"type": "something_else"}) is None


def test_parse_synthesises_a_message_id_when_absent():
    body = {"message": dict(PAYLOAD["message"])}
    mail = parse_inbound(body)
    # Dedup depends on a stable key; a missing envelope id must still
    # produce one derived from the message, never an empty string.
    assert mail.message_id


def test_parse_tolerates_missing_content():
    body = {"message": {"sender": {}, "recipient": {}}, "envelope": {}}
    mail = parse_inbound(body)
    assert mail.text == ""
    assert mail.subject == ""


def test_is_verification_detects_the_handshake():
    assert is_verification({"type": "webhook_verification"}) is True
    assert is_verification(PAYLOAD) is False


def test_parse_prefers_the_body_reply_to_over_the_visible_sender():
    # Froide's DJANGO_FOI_EMAIL_FIXED_FROM_ADDRESS=true means the visible
    # sender is always foi@in.publicinformation.ie; the real per-request
    # secret address only survives in a "Reply To:" line in the body,
    # since emailconnect's webhook payload carries no Reply-To header at
    # all. This must win over message.sender.email.
    body = {
        "message": {
            "sender": {"email": "foi@in.publicinformation.ie"},
            "recipient": {"email": "practice@in.publicinformation.ie"},
            "subject": "A request",
            "content": {
                "text": (
                    "Please send records.\n\n"
                    "Request Number: 4\n"
                    "Reply To: admin.3cs355ttr2@in.publicinformation.ie\n\n"
                    "Upload large files here: https://example.invalid/\n"
                ),
            },
        },
        "envelope": {"messageId": "<msg-2@mail.example>"},
    }
    mail = parse_inbound(body)
    assert mail.sender == "admin.3cs355ttr2@in.publicinformation.ie"


def test_parse_falls_back_to_visible_sender_without_a_reply_to_line():
    mail = parse_inbound(PAYLOAD)
    assert mail.sender == "abc123@in.publicinformation.ie"
