from django.core import mail
from django.test import TestCase

from froide.foirequest.foi_mail import send_foi_mail
from froide.settings import Base, Production


class FoiEmailBackendSettingTest(TestCase):
    def test_base_and_production_pin_sandbox_gated_backend(self):
        expected = "froide.foirequest.smtp.EmailBackend"
        self.assertEqual(Base.FOI_EMAIL_BACKEND, expected)
        self.assertEqual(Production.FOI_EMAIL_BACKEND, expected)

    def test_send_foi_mail_lands_in_outbox_under_test(self):
        send_foi_mail(
            "Subject",
            "Body",
            "requester@publicinformation.ie",
            ["body@example.org"],
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["body@example.org"])
