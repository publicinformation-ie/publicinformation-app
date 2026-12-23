from django.test import override_settings
from django.urls import reverse

import pytest

from ..factories import JurisdictionFactory, PublicBodyFactory
from ..models import Category, Classification

search_disabled = override_settings(FROIDE_SEARCH_ENABLED=False)


def make_data():
    berlin = JurisdictionFactory(name="Berlin")
    hamburg = JurisdictionFactory(name="Hamburg")
    environment = Category.add_root(
        name="Environment", slug="environment", is_topic=True
    )
    ministry = Classification.add_root(name="Ministry", slug="ministry")

    matches = PublicBodyFactory(
        name="Umweltministerium Berlin",
        jurisdiction=berlin,
        classification=ministry,
    )
    matches.categories.add(environment)
    hamburg_body = PublicBodyFactory(
        name="Umweltbehörde Hamburg",
        jurisdiction=hamburg,
        classification=ministry,
    )
    hamburg_body.categories.add(environment)
    return {
        "berlin": berlin,
        "hamburg": hamburg,
        "environment": environment,
        "matches": matches,
        "hamburg_body": hamburg_body,
    }


@pytest.mark.django_db
@search_disabled
def test_directory_lists_confirmed_bodies_by_name(client):
    PublicBodyFactory(name="Zebra Body")
    PublicBodyFactory(name="Alpha Body")
    PublicBodyFactory(name="Hidden Body", confirmed=False)

    response = client.get(reverse("publicbody-list"))

    assert response.status_code == 200
    assert [o.name for o in response.context["object_list"]] == [
        "Alpha Body",
        "Zebra Body",
    ]
    content = response.content.decode()
    assert "Search is unavailable" not in content
    assert "Alpha Body" in content
    assert "Hidden Body" not in content


@pytest.mark.django_db
@search_disabled
def test_directory_filters_and_facets(client):
    data = make_data()
    response = client.get(
        reverse("publicbody-list"),
        {"jurisdiction": data["berlin"].slug, "q": "umwelt"},
    )

    assert response.status_code == 200
    names = {obj.name for obj in response.context["object_list"]}
    assert names == {"Umweltministerium Berlin"}
    facets = response.context["facets"]

    jurisdiction_counts = {
        b["object"].pk: b["doc_count"] for b in facets["jurisdiction"]["buckets"]
    }
    assert jurisdiction_counts == {
        data["berlin"].pk: 1,
        data["hamburg"].pk: 1,
    }
    category_counts = {
        b["object"].pk: b["doc_count"] for b in facets["categories"]["buckets"]
    }
    assert category_counts == {data["environment"].pk: 1}


@pytest.mark.django_db
@search_disabled
def test_directory_pagination(client):
    for i in range(30):
        PublicBodyFactory(name="Body %02d" % i)

    response = client.get(reverse("publicbody-list"))
    second = client.get(reverse("publicbody-list") + "?page=2")

    assert len(response.context["object_list"]) == 25
    assert len(second.context["object_list"]) == 5


@pytest.mark.django_db
@search_disabled
def test_directory_query_matches_alternative_names_ignoring_accents(client):
    body = PublicBodyFactory(name="Dublin City Council", other_names="Áth Cliath")

    response = client.get(reverse("publicbody-list"), {"q": "ath"})

    assert list(response.context["object_list"]) == [body]


@pytest.mark.django_db
@search_disabled
def test_public_body_api_search_filters_and_facets(client):
    data = make_data()
    url = reverse("api:publicbody-search")

    response = client.get(
        url,
        {
            "q": "umwelt",
            "jurisdiction": data["berlin"].pk,
            "categories": data["environment"].pk,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert [o["name"] for o in body["objects"]] == ["Umweltministerium Berlin"]
    facets = body["facets"]["fields"]
    assert set(facets) == {"jurisdiction", "classification", "categories", "regions"}
    # Jurisdiction counts ignore the jurisdiction filter but keep the query
    # and the category filter; both bodies match the query.
    assert facets["jurisdiction"] == [
        [data["berlin"].pk, 1],
        [data["hamburg"].pk, 1],
    ]
    assert facets["categories"] == [[data["environment"].pk, 1]]


@pytest.mark.django_db
@search_disabled
def test_public_body_api_search_invalid_filter_is_400(client):
    response = client.get(reverse("api:publicbody-search"), {"jurisdiction": "invalid"})

    assert response.status_code == 400
