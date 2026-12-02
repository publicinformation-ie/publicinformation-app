from unittest import mock

from django.core.mail import EmailMessage
from django.test import TestCase, override_settings

from froide.foirequest.smtp import EmailBackend, parse_queue_id

QUEUE_ID = "9a6ae492-1111-4222-8333-444455556666"


class FakeSMTP:
    def __init__(self, response):
        self.response = response
        self.data_calls = 0

    def data(self, message):
        self.data_calls += 1
        return self.response

    def sendmail(self, from_email, recipients, message, rcpt_options=None):
        self.data(message)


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


class QueueIdParsingTest(TestCase):
    def test_parses_tem_queue_id(self):
        response = ("250 2.0.0 OK: queued as %s" % QUEUE_ID).encode()
        self.assertEqual(parse_queue_id(response), QUEUE_ID)

    def test_parses_bytes_and_strings(self):
        self.assertEqual(
            parse_queue_id("250 2.0.0 OK: queued as %s" % QUEUE_ID), QUEUE_ID
        )

    def test_ignores_non_tem_response(self):
        self.assertIsNone(parse_queue_id("250 2.0.0 Ok: accepted"))
        self.assertIsNone(parse_queue_id("250 2.0.0 Ok: queued as not-a-uuid"))

    def test_ignores_empty_and_multiline_response(self):
        self.assertIsNone(parse_queue_id(None))
        self.assertIsNone(parse_queue_id(""))
        self.assertIsNone(parse_queue_id("queued as %s\nsecond line" % QUEUE_ID))


class EmailBackendDataCaptureTest(TestCase):
    @override_settings(
        FOI_REAL_BODY_SENDING_ENABLED=True,
        FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=[],
    )
    def test_records_final_data_response(self):
        backend = EmailBackend(fail_silently=True)
        backend.connection = FakeSMTP(
            (250, b"2.0.0 OK: queued as " + QUEUE_ID.encode())
        )

        result = backend._send(make_message(["body@example.org"]))

        self.assertTrue(result)
        self.assertEqual(
            backend.last_data_response,
            (250, b"2.0.0 OK: queued as " + QUEUE_ID.encode()),
        )

    @override_settings(
        FOI_REAL_BODY_SENDING_ENABLED=False,
        FOI_SANDBOX_ALLOWED_RECIPIENT_DOMAINS=["gingertechie.com"],
    )
    def test_sandbox_filter_records_no_response(self):
        backend = make_backend()

        result = backend._send(make_message(["realbody@example.ie"]))

        self.assertTrue(result)
        self.assertIsNone(backend.last_data_response)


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
