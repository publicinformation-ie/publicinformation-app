from django.conf import settings


class CSPReportOnlyMiddleware:
    """Set Content-Security-Policy-Report-Only from settings.CSP_REPORT_ONLY.

    Django 5.2 has no CSP support; remove this when upgrading to Django 6's
    native CSP. Never sets an enforcing Content-Security-Policy header.
    """

    header = "Content-Security-Policy-Report-Only"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        policy = getattr(settings, "CSP_REPORT_ONLY", "")
        if policy and self.header not in response:
            response[self.header] = policy
        return response
