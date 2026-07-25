import pytest
from practice_responder.compose import (
    build_acknowledgement,
    build_decision,
    reply_subject,
)
from practice_responder.payload import InboundMail

MAIL = InboundMail(
    message_id="<msg-1@mail.example>",
    sender="abc123@in.publicinformation.ie",
    recipient="practice@publicinformation.ie",
    subject="Records about the fictional canal",
    text="Please send me all records.",
)


@pytest.fixture
def documents_dir(tmp_path):
    for name in (
        "decision-letter.pdf",
        "schedule-of-records.pdf",
        "redacted-record.pdf",
    ):
        (tmp_path / name).write_bytes(b"%PDF-1.4 fake")
    return str(tmp_path)


def test_reply_subject_prefixes_re_once():
    assert reply_subject("Records") == "Re: Records"
    assert reply_subject("Re: Records") == "Re: Records"
    assert reply_subject("re: Records") == "re: Records"


def test_acknowledgement_is_addressed_to_the_request_secret_address():
    msg = build_acknowledgement(
        MAIL,
        from_address="practice@publicinformation.ie",
        decision_delay_seconds=180,
    )
    # Threading needs no header manipulation: Froide matches inbound mail
    # on the recipient secret address, so replying here is the whole of it.
    assert msg["To"] == "abc123@in.publicinformation.ie"
    assert msg["From"] == "practice@publicinformation.ie"
    assert msg["Subject"] == "Re: Records about the fictional canal"


def test_acknowledgement_says_it_is_a_simulation():
    msg = build_acknowledgement(
        MAIL,
        from_address="practice@publicinformation.ie",
        decision_delay_seconds=180,
    )
    body = msg.get_content().lower()
    assert "practice" in body
    assert "not a real" in body


def test_decision_attaches_all_three_documents(documents_dir):
    msg = build_decision(
        reply_to="abc123@in.publicinformation.ie",
        subject="Records about the fictional canal",
        from_address="practice@publicinformation.ie",
        documents_dir=documents_dir,
    )
    filenames = {part.get_filename() for part in msg.iter_attachments()}
    assert filenames == {
        "decision-letter.pdf",
        "schedule-of-records.pdf",
        "redacted-record.pdf",
    }


def test_decision_body_cites_the_foi_act_and_appeal_rights(documents_dir):
    msg = build_decision(
        reply_to="abc123@in.publicinformation.ie",
        subject="Records about the fictional canal",
        from_address="practice@publicinformation.ie",
        documents_dir=documents_dir,
    )
    body = msg.get_body(preferencelist=("plain",)).get_content()
    assert "Freedom of Information Act 2014" in body
    assert "internal review" in body.lower()
    assert "Information Commissioner" in body


def test_decision_attachments_are_pdfs(documents_dir):
    msg = build_decision(
        reply_to="abc123@in.publicinformation.ie",
        subject="Subject",
        from_address="practice@publicinformation.ie",
        documents_dir=documents_dir,
    )
    for part in msg.iter_attachments():
        assert part.get_content_type() == "application/pdf"


def test_decision_raises_when_a_document_is_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_decision(
            reply_to="abc123@in.publicinformation.ie",
            subject="Subject",
            from_address="practice@publicinformation.ie",
            documents_dir=str(tmp_path),
        )
