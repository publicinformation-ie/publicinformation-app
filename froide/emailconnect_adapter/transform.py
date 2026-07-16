import base64
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, formatdate

from .classification import annotate_headers_from_classification


def _format_address(name, email_address):
    return formataddr((name or "", email_address or ""))


def _format_date(iso_date):
    if not iso_date:
        return formatdate(usegmt=True)
    dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
    return format_datetime(dt)


def build_mail_bytes_from_payload(payload: dict) -> bytes:
    """Reconstruct an RFC822 message from an emailconnect.eu webhook payload.

    emailconnect sends pre-parsed JSON, not raw RFC822 (confirmed in
    Spike 1a) — this rebuilds a message good enough for Froide's own
    ``froide.helper.email_parsing.parse_email`` to consume, so the rest
    of Froide's mail pipeline needs no changes.
    """
    message = payload.get("message") or {}
    sender = message.get("sender") or {}
    recipient = message.get("recipient") or {}
    content = message.get("content") or {}
    envelope = payload.get("envelope") or {}

    email_msg = EmailMessage()
    email_msg["Subject"] = message.get("subject", "")
    email_msg["From"] = _format_address(sender.get("name"), sender.get("email"))
    email_msg["To"] = _format_address(recipient.get("name"), recipient.get("email"))
    email_msg["Date"] = _format_date(message.get("date"))

    message_id = envelope.get("messageId")
    if message_id:
        email_msg["Message-Id"] = message_id

    email_msg.set_content(content.get("text") or "")
    html = content.get("html")
    if html:
        email_msg.add_alternative(html, subtype="html")

    for attachment in message.get("attachments") or []:
        if attachment.get("excluded") or not attachment.get("content"):
            continue
        data = base64.b64decode(attachment["content"])
        content_type = attachment.get("contentType") or "application/octet-stream"
        maintype, _, subtype = content_type.partition("/")
        email_msg.add_attachment(
            data,
            maintype=maintype or "application",
            subtype=subtype or "octet-stream",
            filename=attachment.get("filename") or "attachment",
        )

    annotate_headers_from_classification(email_msg, payload)

    return email_msg.as_bytes()
