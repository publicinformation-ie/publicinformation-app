from django.test import override_settings
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiRequest
from froide.search_gateway.client import (
    SearchGatewayUnavailable,
    SearchResult,
)

from .factories import FoiRequestFactory

search_disabled = override_settings(FROIDE_SEARCH_ENABLED=False)


def patch_search(monkeypatch, ids, highlights=None, capped=False):
    calls = []

    def fake(query):
        calls.append(query)
        return SearchResult(ids=list(ids), highlights=highlights or {}, capped=capped)

    monkeypatch.setattr(
        "froide.foirequest.views.list_requests.search_request_ids", fake
    )
    monkeypatch.setattr("froide.foirequest.api_views.request.search_request_ids", fake)
    return calls


@pytest.mark.django_db
@search_disabled
def test_list_text_search_uses_gateway_relevance_and_highlight(
    client, request_data, monkeypatch
):
    berlin = request_data["req_berlin"]
    hamburg = request_data["req_hamburg"]
    calls = patch_search(
        monkeypatch,
        [berlin.pk, hamburg.pk],
        highlights={
            berlin.pk: 'Found <script>alert("x")</script> <em>term</em>',
            hamburg.pk: "Only <em>term</em>",
        },
    )

    response = client.get(reverse("foirequest-list"), {"q": "term"})

    assert response.status_code == 200
    assert calls == ["term"]
    assert [o.pk for o in response.context["object_list"]] == [
        berlin.pk,
        hamburg.pk,
    ]
    content = response.content.decode()
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in content
    assert '<script>alert("x")</script>' not in content
    assert "<em>term</em>" in content


@pytest.mark.django_db
@search_disabled
def test_list_text_search_chosen_sort_overrides_relevance(
    client, request_data, monkeypatch
):
    berlin = request_data["req_berlin"]
    hamburg = request_data["req_hamburg"]
    patch_search(monkeypatch, [hamburg.pk, berlin.pk])

    response = client.get(reverse("foirequest-list"), {"q": "term", "sort": "last"})

    assert [o.pk for o in response.context["object_list"]] == [
        berlin.pk,
        hamburg.pk,
    ]


@pytest.mark.django_db
@search_disabled
def test_text_search_never_returns_request_now_private(
    client, request_data, monkeypatch
):
    private = FoiRequestFactory(
        title="Hidden now",
        public_body=request_data["pb_berlin"],
        jurisdiction=request_data["berlin"],
        visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER,
    )
    berlin = request_data["req_berlin"]
    patch_search(monkeypatch, [private.pk, berlin.pk])

    page = client.get(reverse("foirequest-list"), {"q": "term"})
    assert [o.pk for o in page.context["object_list"]] == [berlin.pk]
    assert private.title not in page.content.decode()
    assert page.context["count"] == 1

    api = client.get(reverse("api:request-search"), {"q": "term"})
    assert api.status_code == 200
    assert api.json()["meta"]["total_count"] == 1
    assert [o["id"] for o in api.json()["objects"]] == [berlin.pk]


@pytest.mark.django_db
@search_disabled
def test_text_search_capped_count_is_marked_incomplete(
    client, request_data, monkeypatch
):
    patch_search(monkeypatch, [request_data["req_berlin"].pk], capped=True)

    response = client.get(reverse("foirequest-list"), {"q": "term"})

    paginator = response.context["page_obj"].paginator
    assert paginator.has_more is True
    assert paginator.formatted_count.endswith("+")
    assert response.content.decode().count("1+") >= 1


@pytest.mark.django_db
@search_disabled
def test_text_search_facets_reflect_query(client, request_data, monkeypatch):
    berlin = request_data["req_berlin"]
    hamburg = request_data["req_hamburg"]
    patch_search(monkeypatch, [berlin.pk])

    response = client.get(reverse("foirequest-list"), {"q": "term"})

    facets = response.context["facets"]
    counts = {b["object"].pk: b["doc_count"] for b in facets["jurisdiction"]["buckets"]}
    assert counts == {request_data["berlin"].pk: 1}
    assert hamburg.pk not in []


@pytest.mark.django_db
@search_disabled
def test_request_feed_with_query_uses_gateway(client, request_data, monkeypatch):
    berlin = request_data["req_berlin"]
    patch_search(monkeypatch, [berlin.pk])

    response = client.get(reverse("foirequest-list_feed"), {"q": "term"})

    assert response.status_code == 200
    content = response.content.decode()
    assert berlin.title in content
    assert request_data["req_hamburg"].title not in content


@pytest.mark.django_db
@search_disabled
def test_api_search_with_query_uses_gateway_and_filters(
    client, request_data, monkeypatch
):
    berlin = request_data["req_berlin"]
    hamburg = request_data["req_hamburg"]
    patch_search(monkeypatch, [hamburg.pk, berlin.pk])

    response = client.get(reverse("api:request-search"), {"q": "term"})

    assert response.status_code == 200
    body = response.json()
    assert [o["id"] for o in body["objects"]] == [hamburg.pk, berlin.pk]
    assert body["meta"]["total_count"] == 2

    filtered = client.get(
        reverse("api:request-search"), {"q": "term", "jurisdiction": "berlin"}
    )
    assert [o["id"] for o in filtered.json()["objects"]] == [berlin.pk]


@pytest.mark.django_db
@search_disabled
def test_text_search_with_no_matches_says_no_results(client, request_data, monkeypatch):
    patch_search(monkeypatch, [])

    response = client.get(reverse("foirequest-list"), {"q": "term"})

    assert response.status_code == 200
    content = response.content.decode()
    assert "Search is unavailable" not in content
    assert "No requests with these filters." in content
    assert response.context["count"] == 0


@pytest.mark.django_db
@search_disabled
def test_page_shows_unavailable_notice_with_browse_link(
    client, request_data, monkeypatch
):
    def fail(query):
        raise SearchGatewayUnavailable("down")

    monkeypatch.setattr(
        "froide.foirequest.views.list_requests.search_request_ids", fail
    )
    response = client.get(reverse("foirequest-list"), {"q": "term"})

    assert response.status_code == 200
    content = response.content.decode()
    assert "Search is unavailable" in content
    assert reverse("foirequest-list") in content
    assert "No results" not in content


@pytest.mark.django_db
@search_disabled
def test_feed_and_api_report_503_with_retry_after(client, request_data, monkeypatch):
    def fail(query):
        raise SearchGatewayUnavailable("down")

    monkeypatch.setattr(
        "froide.foirequest.views.list_requests.search_request_ids", fail
    )
    monkeypatch.setattr("froide.foirequest.api_views.request.search_request_ids", fail)

    feed = client.get(reverse("foirequest-list_feed"), {"q": "term"})
    assert feed.status_code == 503
    assert "Retry-After" in feed

    api = client.get(reverse("api:request-search"), {"q": "term"})
    assert api.status_code == 503
    assert "Retry-After" in api
