import logging
import re
import smtplib

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as DjangoEmailBackend
from django.core.mail.message import sanitize_address

from froide.bounce.utils import handle_smtp_error

FIX_RE = re.compile(r'^([^"].*) <(.*)>$')

logger = logging.getLogger(__name__)


def fix_address(a):
    return FIX_RE.sub('"\\1" <\\2>', a)


class EmailBackend(DjangoEmailBackend):
    def __init__(self, **kwargs):
        self.rcpt_options = kwargs.pop("rcpt_options", [])
        self.return_path = kwargs.pop("return_path", None)
        super().__init__(**kwargs)

    def _filter_recipients(self, recipients):
        if settings.FOI_REAL_BODY_SENDING_ENABLED:
            return recipients
        allowed_domains = {
            d.lower() for d in settings.FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS
        }
        filtered = []
        for addr in recipients:
            domain = addr.rsplit("@", 1)[-1].lower()
            if domain in allowed_domains:
                filtered.append(addr)
            else:
                logger.warning(
                    "Dropped outbound mail to %s: FOI_REAL_BODY_SENDING_ENABLED is "
                    "False and %s is not in FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS",
                    addr,
                    domain,
                )
        return filtered

    def _send(self, email_message):
        """A helper method that does the actual sending."""
        if not email_message.recipients():
            return False
        allowed_recipients = self._filter_recipients(email_message.recipients())
        if not allowed_recipients:
            return True
        encoding = email_message.encoding or settings.DEFAULT_CHARSET
        email_message.from_email = fix_address(email_message.from_email)
        if self.return_path:
            from_email = sanitize_address(self.return_path, encoding)
        else:
            from_email = sanitize_address(email_message.from_email, encoding)
        recipients = [sanitize_address(addr, encoding) for addr in allowed_recipients]
        try:
            message = email_message.message()
            self.connection.sendmail(
                from_email,
                recipients,
                message.as_bytes(linesep="\r\n"),
                rcpt_options=self.rcpt_options,
            )
        except smtplib.SMTPRecipientsRefused as e:
            handle_smtp_error(e)
            logger.warn("SMTPRecipientsRefused: %s", e)
            return False
        except smtplib.SMTPException as e:
            logger.exception(e)
            return False
        except Exception as e:
            logger.exception(e)
            return False
        return True
