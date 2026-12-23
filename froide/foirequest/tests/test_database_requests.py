import time
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

from django.test import override_settings
from django.urls import reverse

import pytest
from bs4 import BeautifulSoup
from taggit.models import Tag

from froide.account.factories import UserFactory
from froide.foirequest.filters import get_jurisdictions_by_rank
from froide.foirequest.models import FoiRequest
from froide.practice.predicates import PRACTICE_MARKER_KEY
from froide.publicbody.factories import (
    CategoryFactory,
    PublicBodyFactory,
)

from .factories import FoiRequestFactory

search_disabled = override_settings(FROIDE_SEARCH_ENABLED=False)


@pytest.mark.django_db
@search_disabled
def test_request_list_from_database(client, request_data):
    FoiRequestFactory(
        title="Private request",
        visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER,
    )
    response = client.get(reverse("foirequest-list"))

    assert response.status_code == 200
    assert [o.pk for o in response.context["object_list"]] == [
        request_data["req_hamburg"].pk,
        request_data["req_berlin"].pk,
    ]
    content = response.content.decode()
    assert "Search is unavailable" not in content
    assert request_data["req_berlin"].title in content
    assert "Private request" not in content


@pytest.mark.django_db
@search_disabled
def test_request_list_excludes_non_listable_requests(client):
    practice = PublicBodyFactory(extra_data={PRACTICE_MARKER_KEY: True})
    PublicBodyFactory(name="Other body")
    included = FoiRequestFactory(title="Included")
    FoiRequestFactory(title="Not FOI", is_foi=False)
    FoiRequestFactory(title="Duplicate", same_as=included)
    FoiRequestFactory(title="Practice request", public_body=practice)

    response = client.get(reverse("foirequest-list"))

    assert [o.pk for o in response.context["object_list"]] == [included.pk]


@pytest.mark.django_db
@search_disabled
def test_request_list_path_filters(client, request_data):
    by_jurisdiction = client.get(
        reverse("foirequest-list", kwargs={"jurisdiction": "berlin"})
    )
    assert [o.pk for o in by_jurisdiction.context["object_list"]] == [
        request_data["req_berlin"].pk
    ]

    by_status = client.get(
        reverse(
            "foirequest-list",
            kwargs={"jurisdiction": "berlin", "status": "successful"},
        )
    )
    assert [o.pk for o in by_status.context["object_list"]] == [
        request_data["req_berlin"].pk
    ]

    category = CategoryFactory(name="Empty topic", slug="empty-topic", is_topic=True)
    by_category = client.get(
        reverse("foirequest-list", kwargs={"category": category.slug})
    )
    assert list(by_category.context["object_list"]) == []

    bad = client.get(
        reverse("foirequest-list", kwargs={"status": "successful"}).replace(
            "successful", "bad-status"
        )
    )
    assert bad.status_code == 404


@pytest.mark.django_db
@search_disabled
def test_request_list_sorting(client, request_data):
    response = client.get(reverse("foirequest-list") + "?sort=last")
    assert [o.pk for o in response.context["object_list"]] == [
        request_data["req_berlin"].pk,
        request_data["req_hamburg"].pk,
    ]


@pytest.mark.django_db
@search_disabled
def test_request_list_number_redirect(client, request_data):
    req = request_data["req_berlin"]
    response = client.get(reverse("foirequest-list"), {"q": str(req.pk)})
    assert response.status_code == 302
    assert response["Location"].endswith(req.get_absolute_short_url())


@pytest.mark.django_db
@search_disabled
def test_request_list_pagination(client, request_data):
    user = UserFactory()
    for i in range(30):
        FoiRequestFactory(
            user=user,
            title="Paged %02d" % i,
            public_body=request_data["pb_berlin"],
            jurisdiction=request_data["berlin"],
            last_message=datetime(2025, 1, 1, tzinfo=dt_timezone.utc)
            + timedelta(minutes=i),
        )

    first = client.get(reverse("foirequest-list"))
    second = client.get(reverse("foirequest-list") + "?page=2")

    assert first.context["page_obj"].paginator.count == 32
    assert len(first.context["object_list"]) == 25
    assert len(second.context["object_list"]) == 7


@pytest.mark.django_db
@search_disabled
def test_jurisdiction_feed_matches_list_page(client, request_data):
    list_response = client.get(
        reverse("foirequest-list", kwargs={"jurisdiction": "berlin"})
    )
    list_titles = {o.title for o in list_response.context["object_list"]}
    assert list_titles == {request_data["req_berlin"].title}

    rss = client.get(reverse("foirequest-list_feed", kwargs={"jurisdiction": "berlin"}))
    assert rss.status_code == 200
    rss_soup = BeautifulSoup(rss.content, "xml")
    rss_titles = [item.title.get_text() for item in rss_soup.find_all("item")]
    assert len(rss_titles) == len(list_titles)
    assert all(title in rss_titles[0] for title in list_titles)
    assert request_data["req_hamburg"].title not in rss.content.decode()

    atom = client.get(
        reverse("foirequest-list_feed_atom", kwargs={"jurisdiction": "berlin"})
    )
    assert atom.status_code == 200
    atom_soup = BeautifulSoup(atom.content, "xml")
    atom_entries = atom_soup.find_all("entry")
    assert len(atom_entries) == len(list_titles)
    assert request_data["req_berlin"].title in atom.content.decode()


@pytest.mark.django_db
@search_disabled
def test_request_search_api_without_query_lists_from_database(client, request_data):
    FoiRequestFactory(
        title="Private API request",
        visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER,
    )
    url = reverse("api:request-search")

    response = client.get(url)

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"meta", "objects"}
    assert set(data["meta"]) == {"limit", "next", "offset", "previous", "total_count"}
    assert data["meta"]["total_count"] == 2
    assert {o["title"] for o in data["objects"]} == {
        request_data["req_berlin"].title,
        request_data["req_hamburg"].title,
    }
    assert "Private API request" not in response.content.decode()


@pytest.mark.django_db
@search_disabled
def test_request_search_api_without_query_filters_and_pages(client, request_data):
    url = reverse("api:request-search")

    filtered = client.get(url, {"jurisdiction": "berlin"})
    assert filtered.status_code == 200
    assert filtered.json()["meta"]["total_count"] == 1
    assert filtered.json()["objects"][0]["title"] == request_data["req_berlin"].title

    limited = client.get(url, {"limit": 1})
    assert limited.status_code == 200
    body = limited.json()
    assert len(body["objects"]) == 1
    assert body["meta"]["total_count"] == 2
    assert body["meta"]["next"] is not None


@pytest.mark.django_db
@search_disabled
def test_request_search_api_query_is_unavailable_without_gateway(client, request_data):
    response = client.get(reverse("api:request-search"), {"q": "something"})

    assert response.status_code == 503
    assert "Retry-After" in response


@pytest.mark.django_db
@search_disabled
@pytest.mark.parametrize(
    "value", ["-1e1000000", "1e1000000", "NaN", "Infinity", "-1", "32768"]
)
@pytest.mark.parametrize(
    "url_name,status", [("foirequest-list", 404), ("api:request-search", 400)]
)
def test_out_of_range_jurisdiction_rank_is_rejected_quickly(
    client, request_data, url_name, status, value
):
    started = time.monotonic()
    response = client.get(reverse(url_name), {"jurisdiction_rank": value})

    assert response.status_code == status
    assert time.monotonic() - started < 2


@pytest.mark.django_db
@search_disabled
def test_valid_jurisdiction_rank_still_filters(client, request_data):
    # The lookup is cached per process, across test databases.
    get_jurisdictions_by_rank.cache_clear()
    response = client.get(reverse("api:request-search"), {"jurisdiction_rank": "2"})

    assert [o["title"] for o in response.json()["objects"]] == [
        request_data["req_hamburg"].title
    ]


@pytest.fixture
def internal_tag(request_data):
    request_data["req_berlin"].tags.add_internal("$secretnote")
    return Tag.objects.get(name="$secretnote")


@pytest.mark.django_db
@search_disabled
@pytest.mark.parametrize(
    "url_name",
    ["foirequest-list", "foirequest-list_feed", "foirequest-list_feed_atom"],
)
def test_internal_tag_page_and_feed_behave_like_unknown_tag(
    client, internal_tag, url_name
):
    internal = client.get(reverse(url_name, kwargs={"tag": internal_tag.slug}))
    unknown = client.get(reverse(url_name, kwargs={"tag": "no-such-tag"}))

    assert internal.status_code == unknown.status_code == 404
    assert "$secretnote" not in internal.content.decode()


@pytest.mark.django_db
@search_disabled
def test_internal_tag_search_api_behaves_like_unknown_tag(client, internal_tag):
    url = reverse("api:request-search")

    internal = client.get(url, {"tag": internal_tag.slug})
    unknown = client.get(url, {"tag": "no-such-tag"})

    assert internal.status_code == unknown.status_code == 400
    assert internal.json() == unknown.json()
    assert "$secretnote" not in internal.content.decode()


@pytest.mark.django_db
@search_disabled
def test_public_tag_page_still_works(client, request_data):
    response = client.get(reverse("foirequest-list", kwargs={"tag": "alpha"}))

    assert [o.pk for o in response.context["object_list"]] == [
        request_data["req_berlin"].pk
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "%23"])
@override_settings(FROIDE_SEARCH_ENABLED=False)
def test_very_long_number_query_does_not_crash(client, prefix):
    response = client.get("/requests/?q=" + prefix + "9" * 5000)

    assert response.status_code == 200
