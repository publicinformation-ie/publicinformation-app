import json
import os

from froide.helper.email_parsing import parse_email

from ..transform import build_mail_bytes_from_payload

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def _load(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return json.load(f)


def test_reply_no_attachment_round_trips_through_froide_parser():
    payload = _load("reply_no_attachment.json")
    mail_bytes = build_mail_bytes_from_payload(payload)

    from io import BytesIO

    parsed = parse_email(BytesIO(mail_bytes))

    assert parsed.subject == "Re: FOI request"
    assert parsed.from_.email == "dave+testbody1@gingertechie.com"
    assert parsed.to[0].email == "request-42@in.publicinformation.ie"
    assert "Here's a reply" in parsed.body
    assert parsed.attachments == []


def test_reply_with_attachment_round_trips_through_froide_parser():
    payload = _load("reply_with_attachment.json")
    mail_bytes = build_mail_bytes_from_payload(payload)

    from io import BytesIO

    parsed = parse_email(BytesIO(mail_bytes))

    assert len(parsed.attachments) == 1
    attachment = parsed.attachments[0]
    assert attachment.name == "decision.pdf"
    assert attachment.read() == b"%PDF-1.4 test"


def test_missing_html_and_attachments_still_produces_valid_mail():
    payload = _load("reply_no_attachment.json")
    payload["message"]["content"]["html"] = None
    mail_bytes = build_mail_bytes_from_payload(payload)

    from io import BytesIO

    parsed = parse_email(BytesIO(mail_bytes))
    assert "Here's a reply" in parsed.body
