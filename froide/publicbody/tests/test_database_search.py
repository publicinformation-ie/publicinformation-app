from django.urls import reverse

import pytest

from froide.practice.predicates import exclude_practice_bodies
from froide.publicbody.models import PublicBody
from froide.publicbody.querysets import (
    MAX_NAME_QUERY_LENGTH,
    filter_public_bodies_by_name,
)

from ..factories import PublicBodyFactory


def search(query):
    qs = exclude_practice_bodies(PublicBody.objects.get_directory())
    return list(filter_public_bodies_by_name(qs, query))


@pytest.mark.django_db
def test_name_search_words_in_any_order():
    cork_city = PublicBodyFactory(name="Cork City Council")
    cork_county = PublicBodyFactory(name="Cork County Council")
    PublicBodyFactory(name="Kerry County Council")

    results = search("council cork")

    assert set(results) == {cork_city, cork_county}


@pytest.mark.django_db
def test_name_search_ignores_accents_in_other_names():
    body = PublicBodyFactory(name="Dublin City Council", other_names="Áth Cliath")

    assert search("ath") == [body]


@pytest.mark.django_db
def test_name_search_matches_partial_words():
    body = PublicBodyFactory(name="Department of Finance")
    PublicBodyFactory(name="Department of Agriculture")

    assert search("financ") == [body]


@pytest.mark.django_db
def test_name_search_puts_names_starting_with_query_first():
    later = PublicBodyFactory(name="Department of Finance")
    first = PublicBodyFactory(name="Financing Authority")

    assert search("financ") == [first, later]


@pytest.mark.django_db
def test_name_search_with_no_words_returns_everything():
    body = PublicBodyFactory(name="Cork City Council")

    assert search("   ") == [body]


@pytest.mark.django_db
def test_directory_filterset_filters_and_descendants():
    from ..factories import JurisdictionFactory
    from ..filters import PublicBodyDatabaseFilterSet
    from ..models import Category, Classification

    berlin = JurisdictionFactory(name="Berlin")
    hamburg = JurisdictionFactory(name="Hamburg")

    environment = Category.add_root(
        name="Environment", slug="environment", is_topic=True
    )
    water = environment.add_child(name="Water", slug="water", is_topic=True)
    traffic = Category.add_root(name="Traffic", slug="traffic", is_topic=True)

    ministry = Classification.add_root(name="Ministry", slug="ministry")
    agency = ministry.add_child(name="Agency", slug="agency")

    matches = PublicBodyFactory(
        name="Umweltministerium Berlin",
        jurisdiction=berlin,
        classification=agency,
    )
    matches.categories.add(water)
    other = PublicBodyFactory(
        name="Verkehrsministerium Berlin",
        jurisdiction=berlin,
        classification=ministry,
    )
    other.categories.add(traffic)
    hamburg_body = PublicBodyFactory(
        name="Umweltbehörde Hamburg",
        jurisdiction=hamburg,
        classification=agency,
    )
    hamburg_body.categories.add(environment)

    base = exclude_practice_bodies(PublicBody.objects.get_directory())

    def run(data):
        fs = PublicBodyDatabaseFilterSet(data, queryset=base)
        assert fs.is_valid(), fs.errors
        return list(fs.qs)

    assert set(run({"q": "umwelt"})) == {matches, hamburg_body}
    assert set(run({"jurisdiction": berlin.slug})) == {matches, other}
    # Parent category includes bodies tagged with a child category.
    assert set(run({"category": environment.slug})) == {matches, hamburg_body}
    # Parent classification includes bodies of a child classification.
    assert set(run({"classification": ministry.slug})) == {
        matches,
        other,
        hamburg_body,
    }
    assert run(
        {
            "q": "umwelt",
            "jurisdiction": berlin.slug,
            "category": environment.slug,
            "classification": ministry.slug,
        }
    ) == [matches]


@pytest.mark.django_db
def test_api_filterset_filters_and_descendants():
    from django.contrib.gis.geos import MultiPolygon

    from froide.georegion.models import GeoRegion

    from ..factories import JurisdictionFactory
    from ..filters import PublicBodyAPIDatabaseFilterSet
    from ..models import Category, Classification

    berlin = JurisdictionFactory(name="Berlin")
    hamburg = JurisdictionFactory(name="Hamburg")

    environment = Category.add_root(
        name="Environment", slug="environment", is_topic=True
    )
    water = environment.add_child(name="Water", slug="water", is_topic=True)
    traffic = Category.add_root(name="Traffic", slug="traffic", is_topic=True)

    ministry = Classification.add_root(name="Ministry", slug="ministry")
    agency = ministry.add_child(name="Agency", slug="agency")

    region_root = GeoRegion.add_root(
        name="Root Region", slug="root-region", kind="state", geom=MultiPolygon()
    )
    district = region_root.add_child(
        name="District", slug="district", kind="district", geom=MultiPolygon()
    )

    matches = PublicBodyFactory(
        name="Umweltministerium Berlin",
        jurisdiction=berlin,
        classification=agency,
    )
    matches.categories.add(water)
    matches.regions.add(district)
    other = PublicBodyFactory(
        name="Verkehrsministerium Berlin",
        jurisdiction=berlin,
        classification=ministry,
    )
    other.categories.add(traffic)
    hamburg_body = PublicBodyFactory(
        name="Umweltbehörde Hamburg",
        jurisdiction=hamburg,
        classification=agency,
    )
    hamburg_body.categories.add(environment)

    base = exclude_practice_bodies(PublicBody.objects.get_directory())

    def run(data):
        fs = PublicBodyAPIDatabaseFilterSet(data, queryset=base)
        assert fs.is_valid(), fs.errors
        return list(fs.qs)

    assert set(run({"q": "umwelt"})) == {matches, hamburg_body}
    assert set(run({"jurisdiction": berlin.pk})) == {matches, other}
    assert set(run({"categories": environment.pk})) == {matches, hamburg_body}
    assert set(run({"classification": ministry.pk})) == {
        matches,
        other,
        hamburg_body,
    }
    assert run({"regions": [region_root.pk]}) == [matches]
    assert run({"regions_kind": "district"}) == [matches]
    assert run(
        {
            "q": "umwelt",
            "jurisdiction": berlin.pk,
            "categories": environment.pk,
            "classification": ministry.pk,
            "regions": [region_root.pk],
            "regions_kind": "district",
        }
    ) == [matches]


def like_count(query):
    qs = filter_public_bodies_by_name(PublicBody.objects.all(), query)
    return str(qs.query).count(" LIKE ")


@pytest.mark.django_db
def test_name_search_ignores_repeated_words():
    # Two conditions per distinct word, plus one for the prefix ordering.
    assert like_count("council Council COUNCIL cork cork") == 5


@pytest.mark.django_db
def test_name_search_cuts_long_queries():
    long_query = "a" * 200 + " dropped"

    qs = filter_public_bodies_by_name(PublicBody.objects.all(), long_query)

    assert "dropped" not in str(qs.query)
    assert like_count(long_query) == 3


@pytest.mark.django_db
def test_name_search_prefix_ordering_uses_the_whole_phrase():
    later = PublicBodyFactory(name="A Cork Trust")
    first = PublicBodyFactory(name="Cork Cork Trust")

    assert search("Cork Cork") == [first, later]


@pytest.mark.django_db
@pytest.mark.parametrize("url_name", ["publicbody-list", "publicbody-autocomplete"])
def test_api_name_filter_cuts_long_queries(client, url_name):
    PublicBodyFactory(name="Cork Trust")
    long_query = "Cork".ljust(MAX_NAME_QUERY_LENGTH) + "dropped"

    response = client.get(reverse("api:" + url_name), {"q": long_query})

    assert response.status_code == 200
    assert response.json()["meta"]["total_count"] == 1
