"""emailconnect.eu webhook payload -> InboundMail.

The only module that knows the payload shape. Mirrors the field layout
consumed by froide/emailconnect_adapter/transform.py, which was derived
from the emailconnect payload spike.
"""

import hashlib
import re
from dataclasses import dataclass

from .guard import normalise_address


@dataclass(frozen=True)
class InboundMail:
    message_id: str
    sender: str
    recipient: str
    subject: str
    text: str


# Froide sends outbound FOI mail with DJANGO_FOI_EMAIL_FIXED_FROM_ADDRESS=true:
# the visible From/sender is always foi@in.publicinformation.ie, and the
# per-request secret reply address only lives in the Reply-To header
# (froide/foirequest/foi_mail.py). The emailconnect free-tier webhook
# payload has no headers/replyTo field at all (confirmed live and via
# docs/superpowers/spikes/emailconnect-payload/RESULTS.md) - so
# message.sender.email is useless as a reply target. Froide's own outbound
# template (froide/foirequest/templates/foirequest/emails/
# mail_with_userinfo.txt) embeds "Reply To: <secret-address>" in the body
# text specifically so mail systems that drop Reply-To still work; this is
# the only place that address survives the emailconnect translation.
_REPLY_TO_RE = re.compile(r"(?im)^\s*Reply\s*To:\s*(\S+@\S+)\s*$")


def _extract_body_reply_to(text: str) -> str:
    match = _REPLY_TO_RE.search(text or "")
    return normalise_address(match.group(1)) if match else ""


def is_verification(body: dict) -> bool:
    return (body or {}).get("type") == "webhook_verification"


def parse_inbound(body: dict):
    message = (body or {}).get("message")
    if not message:
        return None

    text = (message.get("content") or {}).get("text") or ""
    sender = _extract_body_reply_to(text) or normalise_address(
        (message.get("sender") or {}).get("email")
    )
    recipient = normalise_address((message.get("recipient") or {}).get("email"))
    subject = message.get("subject") or ""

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
