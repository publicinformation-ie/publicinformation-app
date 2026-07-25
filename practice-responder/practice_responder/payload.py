"""emailconnect.eu webhook payload -> InboundMail.

The only module that knows the payload shape. Mirrors the field layout
consumed by froide/emailconnect_adapter/transform.py, which was derived
from the emailconnect payload spike.
"""

import hashlib
from dataclasses import dataclass

from .guard import normalise_address


@dataclass(frozen=True)
class InboundMail:
    message_id: str
    sender: str
    recipient: str
    subject: str
    text: str


def is_verification(body: dict) -> bool:
    return (body or {}).get("type") == "webhook_verification"


def parse_inbound(body: dict):
    message = (body or {}).get("message")
    if not message:
        return None

    sender = normalise_address((message.get("sender") or {}).get("email"))
    recipient = normalise_address((message.get("recipient") or {}).get("email"))
    subject = message.get("subject") or ""
    text = (message.get("content") or {}).get("text") or ""

    message_id = ((body or {}).get("envelope") or {}).get("messageId")
    if not message_id:
        # Deduplication is keyed on this, so it can never be empty. A
        # digest over the identifying fields is stable across the retries
        # of one delivery, which is exactly the property dedup needs.
        digest = hashlib.sha256(
            "|".join(
                [sender, recipient, subject, message.get("date") or "", text]
            ).encode("utf-8")
        ).hexdigest()
        message_id = f"<synthesised-{digest}@practice-responder>"

    return InboundMail(
        message_id=message_id,
        sender=sender,
        recipient=recipient,
        subject=subject,
        text=text,
    )
