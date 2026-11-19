from django.test import TestCase


class SecurityMiddlewareTest(TestCase):
    def test_default_security_headers(self):
        response = self.client.get("/")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("Referrer-Policy", response)
        self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin")
