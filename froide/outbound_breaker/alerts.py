import logging

from django.conf import settings
from django.core.mail import mail_managers

import requests

logger = logging.getLogger(__name__)

PING_BODY_LIMIT = 1000


def notify_maintainer(subject: str, body: str) -> None:
    """Email MANAGERS via Django's default EMAIL_BACKEND (not the FOI backend).

    Never raises: holding mail must not depend on the alert.
    """
    try:
        mail_managers(subject, body, fail_silently=False)
    except Exception:
        logger.exception("Breaker alert failed: %s", subject)


def ping_healthchecks(ok: bool, message: str = "") -> None:
    """Ping Healthchecks.io: success when ok, /fail otherwise. Never raises."""
    try:
        url = settings.OUTBOUND_BREAKER_HEALTHCHECKS_URL
        if not url:
            return
        if not ok:
            url = url.rstrip("/") + "/fail"
        requests.post(
            url,
            data=message.encode("utf-8")[:PING_BODY_LIMIT],
            timeout=10,
        )
    except Exception:
        logger.exception("Healthchecks ping failed (ok=%s)", ok)
