import logging

import pytest
import requests

from ..client import (
    MAX_MATCHES,
    SearchGatewayClient,
    SearchGatewayUnavailable,
)

URL = "http://gateway.test"
KEY = "read-secret-key"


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


def make_client(responses, clock=None, timeout=3.0):
    session = FakeSession(responses)
    kwargs = {
        "base_url": URL,
        "read_key": KEY,
        "session": session,
        "timeout": timeout,
    }
    if clock is not None:
        kwargs["clock"] = clock
    return SearchGatewayClient(**kwargs), session


def hit(pk, highlight="snippet"):
    return {"id": "app-requests:%s" % pk, "highlight": highlight}


def test_search_success_maps_ids_and_highlights():
    client, session = make_client(
        [FakeResponse({"total": 1, "results": [hit(12, "A <em>match</em>")]})]
    )

    result = client.search("match")

    assert result.ids == [12]
    assert result.highlights == {12: "A <em>match</em>"}
    assert result.capped is False
    call = session.calls[0]
    assert call["url"] == URL + "/v1/search"
    assert call["params"]["scope"] == "app-requests"
    assert call["params"]["q"] == "match"
    assert call["params"]["page"] == 1
    assert call["params"]["pageSize"] == 50
    assert call["headers"]["Authorization"] == "Bearer " + KEY


def test_search_pages_until_all_matches_read():
    page1 = {"total": 60, "results": [hit(i) for i in range(1, 51)]}
    page2 = {"total": 60, "results": [hit(i) for i in range(51, 61)]}
    client, session = make_client([FakeResponse(page1), FakeResponse(page2)])

    result = client.search("many")

    assert len(result.ids) == 60
    assert result.capped is False
    assert [c["params"]["page"] for c in session.calls] == [1, 2]


def test_search_caps_at_200_and_marks_capped():
    pages = [
        FakeResponse(
            {
                "total": 250,
                "results": [hit(i) for i in range(p * 50 + 1, (p + 1) * 50 + 1)],
            }
        )
        for p in range(4)
    ]
    client, session = make_client(pages)

    result = client.search("very broad")

    assert len(result.ids) == MAX_MATCHES
    assert result.ids[0] == 1
    assert result.ids[-1] == 200
    assert result.capped is True
    assert len(session.calls) == 4


def test_search_stops_on_empty_page():
    client, session = make_client([FakeResponse({"total": 0, "results": []})])

    result = client.search("nothing")

    assert result.ids == []
    assert result.capped is False
    assert len(session.calls) == 1


def test_search_treats_browse_mode_reply_as_no_matches():
    client, _ = make_client(
        [FakeResponse({"total": 84123, "results": [], "facets": {}})]
    )

    result = client.search("!")

    assert result.ids == []
    assert result.capped is False


def test_search_ignores_other_ids_and_duplicates():
    client, _ = make_client(
        [
            FakeResponse(
                {
                    "total": 3,
                    "results": [
                        hit(1),
                        {"id": "web-foi:99"},
                        hit(1),
                        {"id": "app-requests:bad"},
                        hit(2),
                    ],
                }
            )
        ]
    )

    result = client.search("x")

    assert result.ids == [1, 2]


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse({}, status_code=401),
        FakeResponse({}, status_code=429),
        FakeResponse({}, status_code=503),
        FakeResponse(ValueError("bad json")),
        FakeResponse({"unexpected": True}),
        requests.Timeout("slow"),
        requests.ConnectionError("down"),
    ],
)
def test_search_errors_are_unavailable(response):
    client, _ = make_client([response])

    with pytest.raises(SearchGatewayUnavailable):
        client.search("wording")


def test_search_truncates_query_to_200_characters():
    client, session = make_client([FakeResponse({"total": 0, "results": []})])

    client.search("a" * 300)

    assert len(session.calls[0]["params"]["q"]) == 200


def test_search_stops_when_total_timeout_is_used_up():
    now = [0.0]
    calls = []

    class Session:
        def get(self, url, params=None, headers=None, timeout=None):
            calls.append(params["page"])
            now[0] += 4.0
            return FakeResponse(
                {"total": 60, "results": [hit(i) for i in range(1, 51)]}
            )

    client = SearchGatewayClient(
        base_url=URL,
        read_key=KEY,
        session=Session(),
        clock=lambda: now[0],
    )

    with pytest.raises(SearchGatewayUnavailable):
        client.search("slow")
    assert calls == [1]


def test_search_passes_remaining_timeout():
    now = [0.0]

    class Session(FakeSession):
        def get(self, url, params=None, headers=None, timeout=None):
            now[0] += 1.0
            return super().get(url, params=params, headers=headers, timeout=timeout)

    session = Session(
        [
            FakeResponse({"total": 60, "results": [hit(i) for i in range(50)]}),
            FakeResponse({"total": 60, "results": [hit(i) for i in range(50, 60)]}),
        ]
    )
    client = SearchGatewayClient(
        base_url=URL, read_key=KEY, session=session, clock=lambda: now[0]
    )

    client.search("q")

    assert session.calls[0]["timeout"] == pytest.approx(3.0)
    assert session.calls[1]["timeout"] == pytest.approx(2.0)


def test_search_missing_settings_raises_unavailable_without_calling(monkeypatch):
    monkeypatch.setattr(
        "froide.search_gateway.client.settings",
        type(
            "S",
            (),
            {
                "SEARCH_GATEWAY_URL": "",
                "SEARCH_GATEWAY_READ_KEY": "key",
            },
        )(),
    )
    client = SearchGatewayClient(session=FakeSession([]))

    with pytest.raises(SearchGatewayUnavailable):
        client.search("q")


def test_no_key_or_query_text_is_logged(caplog):
    caplog.set_level(logging.WARNING)
    client, _ = make_client([FakeResponse({}, status_code=401)])

    with pytest.raises(SearchGatewayUnavailable):
        client.search("private query words")

    assert "private query words" not in caplog.text
    assert KEY not in caplog.text
