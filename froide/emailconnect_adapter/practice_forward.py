"""Forwards inbound mail addressed to the practice body to the practice
responder, instead of running it through the real FoiRequest pipeline.

The practice responder is not internet-reachable — it listens on
127.0.0.1 only (see infra/ansible/roles/froide/templates/compose-prod.yaml.j2).
This module is the only thing that talks to it.
"""

import logging

from django.conf import settings

import requests

logger = logging.getLogger(__name__)


def is_practice_recipient(recipient_email: str) -> bool:
    from froide.practice.constants import PRACTICE_BODY_EMAIL

    return recipient_email.strip().lower() == PRACTICE_BODY_EMAIL.lower()


def forward_to_practice_responder(mail_bytes: bytes) -> bool:
    """POST the raw mail to the responder. Returns True on a 2xx response.

    Failures are logged, not raised - a practice-responder outage must
    never take down the real inbound mail webhook it shares a view with.
    """
    try:
        response = requests.post(
            settings.PRACTICE_RESPONDER_URL,
            params={"token": settings.PRACTICE_RESPONDER_TOKEN},
            data=mail_bytes,
            headers={"Content-Type": "message/rfc822"},
            timeout=5,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("practice responder forward failed")
        return False
