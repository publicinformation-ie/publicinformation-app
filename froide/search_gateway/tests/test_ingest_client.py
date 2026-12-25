import pytest

from ..client import IngestGatewayClient, SearchGatewayIngestError

URL = "http://gateway.test"
KEY = "ingest-secret-key"


class FakeResponse:
    def __init__(self, payload=None, status_code=200):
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

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_client(responses):
    session = FakeSession(responses)
    client = IngestGatewayClient(base_url=URL, ingest_key=KEY, session=session)
    return client, session


def test_upsert_posts_documents_to_live_or_next():
    client, session = make_client(
        [
            FakeResponse({"accepted": 1, "truncated": 0, "errors": []}),
            FakeResponse({"accepted": 1, "truncated": 0, "errors": []}),
        ]
    )

    client.upsert([{"id": "app-requests:1"}], target="live")
    client.upsert([{"id": "app-requests:1"}], target="next")

    first = session.calls[0]
    assert first["method"] == "POST"
    assert first["url"] == URL + "/v1/scopes/app-requests/documents"
    assert first["params"] == {"target": "live"}
    assert first["json"] == [{"id": "app-requests:1"}]
    assert first["headers"] == {"Authorization": "Bearer " + KEY}
    assert session.calls[1]["params"] == {"target": "next"}


def test_upsert_raises_on_rejected_document():
    client, _ = make_client(
        [
            FakeResponse(
                {
                    "accepted": 0,
                    "errors": [{"id": "1", "error": "bad url"}],
                }
            )
        ]
    )

    with pytest.raises(SearchGatewayIngestError) as exc_info:
        client.upsert([{"id": "1"}])

    assert exc_info.value.errors


def test_delete_quotes_document_id():
    client, session = make_client([FakeResponse(status_code=204)])

    client.delete("app-requests:12")

    call = session.calls[0]
    assert call["method"] == "DELETE"
    assert call["url"].endswith("/documents/app-requests%3A12")


def test_http_error_keeps_status_and_detail():
    client, _ = make_client(
        [FakeResponse({"detail": "a rebuild session is already open"}, 409)]
    )

    with pytest.raises(SearchGatewayIngestError) as exc_info:
        client.start_rebuild()

    exc = exc_info.value
    assert exc.status_code == 409
    assert exc.detail == "a rebuild session is already open"


def test_rebuild_endpoints():
    client, session = make_client(
        [
            FakeResponse({"session_started": "now"}),
            FakeResponse({"state": "committing"}, status_code=202),
            FakeResponse(status_code=204),
            FakeResponse(
                {
                    "state": "none",
                    "last": {"outcome": "committed", "documents": 2},
                }
            ),
        ]
    )

    assert client.start_rebuild() == {"session_started": "now"}
    assert client.commit_rebuild() == {"state": "committing"}
    client.abort_rebuild()
    status = client.rebuild_status()
    assert status["last"]["outcome"] == "committed"

    urls = [(c["method"], c["url"]) for c in session.calls]
    assert urls == [
        ("POST", URL + "/v1/scopes/app-requests/rebuild/start"),
        ("POST", URL + "/v1/scopes/app-requests/rebuild/commit"),
        ("POST", URL + "/v1/scopes/app-requests/rebuild/abort"),
        ("GET", URL + "/v1/scopes/app-requests/rebuild"),
    ]


def test_ingest_client_requires_settings():
    with pytest.raises(SearchGatewayIngestError):
        IngestGatewayClient(base_url="", ingest_key="")
