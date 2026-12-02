import logging

from django.conf import settings

import requests

logger = logging.getLogger(__name__)

API_BASE = "https://api.scaleway.com/transactional-email/v1alpha1"
PAGE_SIZE = 100
MAX_PAGES = 50


class TemApiError(Exception):
    """A TEM Emails API failure that is safe to log (never carries secrets)."""


class TemClient:
    def __init__(
        self,
        region=None,
        token=None,
        project_id=None,
        timeout=10,
        session=None,
    ):
        self.region = region or settings.TEM_DELIVERY_API_REGION
        self.token = token if token is not None else settings.FOI_EMAIL_HOST_PASSWORD
        self.project_id = (
            project_id if project_id is not None else settings.FOI_EMAIL_HOST_USER
        )
        self.timeout = timeout
        self.session = session or requests
        if not self.token or not self.project_id:
            raise TemApiError("TEM API credentials are not configured")

    @property
    def emails_url(self):
        return "%s/regions/%s/emails" % (API_BASE, self.region)

    def _get(self, params):
        query = {"project_id": self.project_id, **params}
        headers = {"X-Auth-Token": self.token}
        try:
            response = self.session.get(
                self.emails_url,
                params=query,
                headers=headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            # Only the exception type, never the request URL/headers.
            raise TemApiError(
                "TEM API request failed: %s" % exc.__class__.__name__
            ) from exc
        if response.status_code != 200:
            raise TemApiError("TEM API returned HTTP %s" % response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise TemApiError("TEM API returned invalid JSON") from exc

    def list_emails(self, since=None):
        """Yield recent TEM emails, paginated, oldest or newest first as returned."""
        params = {"page_size": PAGE_SIZE}
        if since is not None:
            params["since"] = since.isoformat().replace("+00:00", "Z")
        for page in range(1, MAX_PAGES + 1):
            params["page"] = page
            payload = self._get(params)
            emails = payload.get("emails") or []
            yield from emails
            if len(emails) < PAGE_SIZE:
                break

    def get_email(self, message_id):
        payload = self._get({"message_id": message_id, "page_size": 1})
        emails = payload.get("emails") or []
        return emails[0] if emails else None
