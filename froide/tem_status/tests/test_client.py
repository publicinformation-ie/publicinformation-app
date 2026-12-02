from datetime import datetime, timezone
from unittest import mock

import pytest
import requests

from ..client import TemApiError, TemClient


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {"url": url, "params": params, "headers": headers, "timeout": timeout}
        )
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_client(responses):
    session = FakeSession(responses)
    client = TemClient(
        region="fr-par",
        token="api-secret",
        project_id="project-id",
        session=session,
    )
    return client, session


def test_request_uses_existing_smtp_credentials():
    client, session = make_client([FakeResponse({"emails": []})])

    list(client.list_emails())

    call = session.calls[0]
    assert call["url"] == (
        "https://api.scaleway.com/transactional-email/v1alpha1/regions/fr-par/emails"
    )
    assert call["headers"]["X-Auth-Token"] == "api-secret"
    assert call["params"]["project_id"] == "project-id"
    assert call["timeout"] == 10


def test_since_parameter_is_rfc3339():
    client, session = make_client([FakeResponse({"emails": []})])
    since = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)

    list(client.list_emails(since=since))

    assert session.calls[0]["params"]["since"] == "2026-12-02T09:30:00Z"


def test_pagination_walks_all_pages():
    with mock.patch("froide.tem_status.client.PAGE_SIZE", 2):
        client, session = make_client(
            [
                FakeResponse(
                    {"emails": [{"message_id": "one"}, {"message_id": "two"}]}
                ),
                FakeResponse({"emails": [{"message_id": "three"}]}),
            ]
        )

        emails = list(client.list_emails())

    assert [email["message_id"] for email in emails] == ["one", "two", "three"]
    assert [call["params"]["page"] for call in session.calls] == [1, 2]


def test_get_email_returns_first_match():
    client, _session = make_client(
        [FakeResponse({"emails": [{"message_id": "provider-id", "status": "sent"}]})]
    )

    assert client.get_email("provider-id")["status"] == "sent"


def test_get_email_returns_none_when_absent():
    client, _session = make_client([FakeResponse({"emails": []})])

    assert client.get_email("missing") is None


@pytest.mark.parametrize("status_code", [401, 403, 429, 500, 503])
def test_http_errors_raise_tem_api_error(status_code):
    client, _session = make_client([FakeResponse({}, status_code=status_code)])

    with pytest.raises(TemApiError):
        list(client.list_emails())


def test_connection_errors_raise_tem_api_error():
    client, _session = make_client([requests.ConnectionError("boom")])

    with pytest.raises(TemApiError):
        list(client.list_emails())


def test_invalid_json_raises_tem_api_error():
    client, _session = make_client([FakeResponse(ValueError("bad json"))])

    with pytest.raises(TemApiError):
        list(client.list_emails())


def test_missing_credentials_raise_tem_api_error(settings):
    settings.FOI_EMAIL_HOST_USER = ""
    settings.FOI_EMAIL_HOST_PASSWORD = ""

    with pytest.raises(TemApiError):
        TemClient()
