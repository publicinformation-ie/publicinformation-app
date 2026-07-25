"""The only module that opens a socket."""

import smtplib


def send(message, *, config) -> None:
    """Send via Scaleway TEM. Raises on any failure - the caller records it."""
    with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        if config.smtp_user:
            smtp.login(config.smtp_user, config.smtp_password)
        smtp.send_message(message)
