from django.test import SimpleTestCase, TestCase, override_settings


class SecurityMiddlewareTest(TestCase):
    def test_default_security_headers(self):
        response = self.client.get("/")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("Referrer-Policy", response)
        self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin")


CSP = "default-src 'self'; object-src 'none'"
PROD_MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "froide.csp_report_only.CSPReportOnlyMiddleware",
]


@override_settings(
    MIDDLEWARE=PROD_MIDDLEWARE,
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    SECURE_HSTS_SECONDS=3600,
    SECURE_SSL_REDIRECT=False,
    CSP_REPORT_ONLY=CSP,
)
class ProductionHeadersTest(TestCase):
    def get(self):
        return self.client.get("/", HTTP_X_FORWARDED_PROTO="https")

    def test_hsts(self):
        self.assertEqual(self.get()["Strict-Transport-Security"], "max-age=3600")

    def test_csp_report_only_only(self):
        response = self.get()
        self.assertIn(
            "default-src 'self'", response["Content-Security-Policy-Report-Only"]
        )
        self.assertNotIn("Content-Security-Policy", response)

    @override_settings(CSP_REPORT_ONLY="")
    def test_noop_when_empty(self):
        self.assertNotIn("Content-Security-Policy-Report-Only", self.get())


class ProductionSettingsTest(SimpleTestCase):
    def test_production_class(self):
        from froide.settings import Production

        self.assertEqual(Production.SESSION_COOKIE_SAMESITE, "Lax")
        self.assertEqual(Production.CSRF_COOKIE_SAMESITE, "Lax")
        self.assertEqual(
            Production.MIDDLEWARE[0], "django.middleware.security.SecurityMiddleware"
        )
        self.assertIn(
            "froide.csp_report_only.CSPReportOnlyMiddleware", Production.MIDDLEWARE
        )
        self.assertEqual(Production.SECURE_CROSS_ORIGIN_OPENER_POLICY, "same-origin")
        self.assertEqual(
            Production.SECURE_REFERRER_POLICY, "strict-origin-when-cross-origin"
        )

    def test_csp_string(self):
        from froide.settings import Production

        csp = Production.CSP_REPORT_ONLY.fget(Production)
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertNotIn("report-uri", csp)
        Production.CSP_REPORT_URI = "https://r.example/x"
        try:
            self.assertTrue(
                Production.CSP_REPORT_ONLY.fget(Production).endswith(
                    "; report-uri https://r.example/x"
                )
            )
        finally:
            Production.CSP_REPORT_URI = ""
