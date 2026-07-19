from unittest import mock

from django.core.mail import EmailMessage
from django.test import TestCase, override_settings

from froide.foirequest.smtp import EmailBackend


def make_backend():
    backend = EmailBackend(fail_silently=True)
    backend.connection = mock.Mock()
    return backend


def make_message(to):
    return EmailMessage(
        subject="Test",
        body="Body",
        from_email="requester@publicinformation.ie",
        to=to,
    )


class EmailBackendSandboxGateTest(TestCase):
    @override_settings(
        FOI_REAL_BODY_SENDING_ENABLED=False,
        FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=["gingertechie.com"],
    )
    def test_blocks_non_allowlisted_recipient_when_disabled(self):
        backend = make_backend()
        message = make_message(["realbody@example.ie"])

        result = backend._send(message)

        self.assertTrue(result)
        backend.connection.sendmail.assert_not_called()

    @override_settings(
        FOI_REAL_BODY_SENDING_ENABLED=False,
        FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=["gingertechie.com"],
    )
    def test_allows_allowlisted_recipient_when_disabled(self):
        backend = make_backend()
        message = make_message(["dave+testbody1@gingertechie.com"])

        result = backend._send(message)

        self.assertTrue(result)
        backend.connection.sendmail.assert_called_once()

    @override_settings(
        FOI_REAL_BODY_SENDING_ENABLED=True,
        FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=[],
    )
    def test_allows_any_recipient_when_enabled(self):
        backend = make_backend()
        message = make_message(["realbody@example.ie"])

        result = backend._send(message)

        self.assertTrue(result)
        backend.connection.sendmail.assert_called_once()
