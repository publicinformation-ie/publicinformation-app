"""
Behaviour with FROIDE_SEARCH_ENABLED=False (production runs without
Elasticsearch). None of these tests need Elasticsearch to be running.
"""

import json
import logging
from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

import pytest
from django_elasticsearch_dsl import Document
from django_elasticsearch_dsl.signals import RealTimeSignalProcessor
from elasticsearch_dsl.connections import connections

from froide import settings as froide_settings
from froide.accesstoken.models import AccessToken
from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import FoiRequestFactory
from froide.practice.predicates import PRACTICE_MARKER_KEY
from froide.publicbody.factories import PublicBodyFactory

search_disabled = override_settings(FROIDE_SEARCH_ENABLED=False)

NOTICE = "Search is unavailable"


@pytest.fixture
def es_query():
    """Records any attempt to query Elasticsearch."""
    with mock.patch(
        "django_elasticsearch_dsl.search.Search.execute",
        side_effect=ConnectionError("no Elasticsearch"),
    ) as execute:
        yield execute


def test_production_config_turns_search_off():
    production = froide_settings.Production
    assert production.FROIDE_SEARCH_ENABLED is False
    assert production.ELASTICSEARCH_DSL_AUTOSYNC is False
    assert production.ELASTICSEARCH_DSL_SIGNAL_PROCESSOR == (
        "django_elasticsearch_dsl.signals.BaseSignalProcessor"
    )


def test_search_stays_on_outside_production():
    def is_on(config):
        value = config.FROIDE_SEARCH_ENABLED
        return value.default if hasattr(value, "default") else value

    assert is_on(froide_settings.Base) is True
    assert is_on(froide_settings.Dev) is True
    assert is_on(froide_settings.Test) is True


@pytest.mark.django_db
@search_disabled
def test_my_requests_lists_own_requests_from_database(client, es_query):
    user = UserFactory()
    older = FoiRequestFactory(
        user=user, title="Older own request", created_at=timezone.now() - timedelta(9)
    )
    newer = FoiRequestFactory(
        user=user, title="Newer own request", created_at=timezone.now() - timedelta(1)
    )
    FoiRequestFactory(user=UserFactory(), title="Somebody elses request")
    client.force_login(user)

    response = client.get(reverse("account-requests"))

    assert response.status_code == 200
    assert list(response.context["object_list"]) == [newer, older]
    assert response.context["page_obj"].paginator.count == 2
    content = response.content.decode()
    assert "Older own request" in content
    assert "Newer own request" in content
    assert "Somebody elses request" not in content
    assert NOTICE in content
    es_query.assert_not_called()


@pytest.mark.django_db
@search_disabled
def test_my_requests_is_paginated(client, es_query):
    user = UserFactory()
    for i in range(21):
        FoiRequestFactory(user=user, created_at=timezone.now() - timedelta(i))
    client.force_login(user)

    first = client.get(reverse("account-requests"))
    second = client.get(reverse("account-requests") + "?page=2")

    assert len(first.context["object_list"]) == 20
    assert len(second.context["object_list"]) == 1
    assert "?page=2" in first.content.decode()


@pytest.mark.django_db
@search_disabled
def test_public_body_search_api_answers_from_database(client, es_query):
    body = PublicBodyFactory(name="Department of Finance")
    PublicBodyFactory(name="Cork City Council")
    PublicBodyFactory(name="Unconfirmed Finance Body", confirmed=False)
    PublicBodyFactory(
        name="Practice Finance Body", extra_data={PRACTICE_MARKER_KEY: True}
    )

    # The search index query includes the same bodies: confirmed, minus
    # practice bodies.
    response = client.get(reverse("api:publicbody-search") + "?q=financ&language=en")

    assert response.status_code == 200
    data = response.json()
    # The keys read by the picker (store/index.js setSearchResults, pagination)
    assert set(data) == {"meta", "objects", "facets"}
    assert set(data["facets"]["fields"]) == {
        "jurisdiction",
        "classification",
        "categories",
        "regions",
    }
    assert data["facets"]["fields"]["jurisdiction"] == [[body.jurisdiction_id, 1]]
    assert data["meta"]["total_count"] == 1
    assert data["meta"]["next"] is None
    assert data["meta"]["previous"] is None
    assert [o["id"] for o in data["objects"]] == [body.id]
    result = data["objects"][0]
    assert result["name"] == "Department of Finance"
    assert result["jurisdiction"]["name"] == body.jurisdiction.name
    assert result["classification"]["name"] == body.classification.name
    assert result["categories"] == []
    assert "laws" in result
    es_query.assert_not_called()


@pytest.mark.django_db
@search_disabled
def test_public_body_search_api_orders_by_name_and_paginates(client, es_query):
    for name in ("Council C", "Council A", "Council B"):
        PublicBodyFactory(name=name)
    url = reverse("api:publicbody-search")

    first = client.get(url + "?q=council&limit=2").json()
    second = client.get(first["meta"]["next"]).json()

    assert [o["name"] for o in first["objects"]] == ["Council A", "Council B"]
    assert [o["name"] for o in second["objects"]] == ["Council C"]
    assert first["meta"]["limit"] == 2
    assert first["meta"]["total_count"] == 3
    assert second["meta"]["offset"] == 2
    assert second["meta"]["previous"] is not None


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["foirequest-list", "document-search"])
@search_disabled
def test_search_pages_show_unavailable_notice(client, es_query, url_name):
    response = client.get(reverse(url_name) + "?q=anything")

    assert response.status_code == 200
    content = response.content.decode()
    assert NOTICE in content
    assert "<h1" in content
    assert "No results" not in content
    assert "No requests" not in content
    es_query.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name",
    ["document-search_feed"],
)
@search_disabled
def test_search_feeds_are_empty(client, es_query, url_name):
    FoiRequestFactory()

    response = client.get(reverse(url_name))

    assert response.status_code == 200
    # No RSS <item> or Atom <entry> elements
    assert b"<item>" not in response.content
    assert b"<entry>" not in response.content
    es_query.assert_not_called()


@pytest.mark.django_db
@search_disabled
def test_document_search_api_is_empty_without_touching_elasticsearch(
    client, es_query, caplog
):
    FoiRequestFactory()

    response = client.get("/api/v1/page/?q=request")

    assert response.status_code == 200
    assert response.json()["objects"] == []
    assert response.json()["meta"]["total_count"] == 0
    es_query.assert_not_called()
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []


@pytest.mark.django_db
@search_disabled
def test_request_search_api_reports_unavailable_without_gateway(client, es_query):
    FoiRequestFactory()

    response = client.get("/api/v1/request/search/?q=request")

    assert response.status_code == 503
    assert response["Retry-After"]
    es_query.assert_not_called()


@pytest.mark.django_db
@search_disabled
def test_user_request_feed_still_lists_requests(client, es_query):
    foirequest = FoiRequestFactory(title="Feed request")
    token = AccessToken.objects.create_for_user(
        foirequest.user, purpose="user-request-feed"
    )

    response = client.get(
        reverse("foirequest-user_list_feed", kwargs={"token": token.hex})
    )

    assert response.status_code == 200
    assert "Feed request" in response.content.decode()


@pytest.mark.django_db
@search_disabled
def test_reconciliation_returns_empty_results(client, es_query):
    PublicBodyFactory(name="Department of Finance")

    response = client.post(
        reverse("api:publicbody-reconciliation"),
        {"queries": json.dumps({"q0": {"query": "Finance"}})},
    )

    assert response.status_code == 200
    assert response.json() == {"q0": {"result": []}}
    es_query.assert_not_called()


@pytest.mark.django_db
@override_settings(ELASTICSEARCH_DSL_AUTOSYNC=False)
def test_saving_with_autosync_off_does_not_index(django_capture_on_commit_callbacks):
    """Even with the realtime signal processor connected, nothing reaches ES."""
    processor = RealTimeSignalProcessor(connections)
    processor.setup()
    try:
        with mock.patch.object(Document, "update") as index_document:
            with django_capture_on_commit_callbacks(execute=True):
                foirequest = FoiRequestFactory()
                foirequest.title = "Changed"
                foirequest.save()
                foirequest.delete()
    finally:
        processor.teardown()

    index_document.assert_not_called()
