import logging
import re
import smtplib
import uuid

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as DjangoEmailBackend
from django.core.mail.message import sanitize_address

from froide.bounce.utils import handle_smtp_error

FIX_RE = re.compile(r'^([^"].*) <(.*)>$')
QUEUE_ID_RE = re.compile(
    r"queued as ([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)

logger = logging.getLogger(__name__)


def fix_address(a):
    return FIX_RE.sub('"\\1" <\\2>', a)


def parse_queue_id(response):
    """Return the provider queue id from a final SMTP ``DATA`` response.

    Only a single-line response containing ``queued as <uuid>`` is accepted.
    Anything else returns ``None`` so the caller keeps the existing behaviour.
    """
    if response is None:
        return None
    if isinstance(response, bytes):
        response = response.decode("utf-8", "replace")
    if "\n" in response:
        return None
    match = QUEUE_ID_RE.search(response)
    if match is None:
        return None
    try:
        return str(uuid.UUID(match.group(1)))
    except ValueError:
        return None


class EmailBackend(DjangoEmailBackend):
    def __init__(self, **kwargs):
        self.rcpt_options = kwargs.pop("rcpt_options", [])
        self.return_path = kwargs.pop("return_path", None)
        self.last_data_response = None
        super().__init__(**kwargs)

    def _install_data_capture(self):
        """Record the final SMTP ``DATA`` response without changing errors."""
        connection = self.connection
        if connection is None:
            return
        if getattr(connection, "_froide_data_capture", None) is self:
            return
        original_data = connection.data

        def data(message):
            code, response = original_data(message)
            self.last_data_response = (code, response)
            return code, response

        connection.data = data
        connection._froide_data_capture = self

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
        self.last_data_response = None
        self._install_data_capture()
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
