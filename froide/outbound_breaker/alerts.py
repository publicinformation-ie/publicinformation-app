import logging
import subprocess
from email.message import EmailMessage

from django.conf import settings

logger = logging.getLogger(__name__)


def notify_maintainer(subject: str, body: str) -> None:
    """Email the maintainer via the host msmtp relay (as Netdata does).

    Deliberately independent of send_foi_mail. Never raises.
    """
    try:
        to = settings.OUTBOUND_BREAKER_ALERT_EMAIL
        if not to:
            logger.error("Breaker alert (no recipient configured): %s", subject)
            return
        msg = EmailMessage()
        msg["To"] = to
        msg["From"] = settings.OUTBOUND_BREAKER_ALERT_FROM
        msg["Subject"] = subject
        msg.set_content(body)
        subprocess.run(
            [settings.OUTBOUND_BREAKER_MSMTP, "-t"],
            input=msg.as_bytes(),
            check=True,
            timeout=30,
            capture_output=True,
        )
    except Exception:
        logger.exception("Breaker alert failed: %s", subject)
