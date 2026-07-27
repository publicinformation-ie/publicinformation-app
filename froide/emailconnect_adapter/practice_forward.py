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


def forward_to_practice_responder(payload: dict) -> bool:
    """POST the emailconnect webhook payload to the responder as JSON.

    Returns True on a 2xx response. Failures are logged, not raised - a
    practice-responder outage must never take down the real inbound mail
    webhook it shares a view with.

    The responder's own payload.py parses the same emailconnect JSON shape
    this Django view already received, not RFC822 bytes - it was built
    (Task 8) to parse emailconnect's webhook format directly, before this
    task's forwarding hop existed. Sending it anything else (e.g. the
    RFC822 bytes built for the real FoiRequest pipeline's process_mail
    path) fails responder-side JSON parsing with a 400.
    """
    try:
        response = requests.post(
            settings.PRACTICE_RESPONDER_URL,
            params={"token": settings.PRACTICE_RESPONDER_TOKEN},
            json=payload,
            timeout=5,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("practice responder forward failed")
        return False
