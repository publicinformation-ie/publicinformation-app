import django_filters
import pytest

from froide.helper.search.database import (
    DatabaseFilterSetMixin,
    get_database_facets,
)
from froide.publicbody.factories import (
    CategoryFactory,
    JurisdictionFactory,
    PublicBodyFactory,
)
from froide.publicbody.models import PublicBody


class BodyFilter(DatabaseFilterSetMixin, django_filters.FilterSet):
    jurisdiction = django_filters.NumberFilter(field_name="jurisdiction_id")
    category = django_filters.NumberFilter(field_name="categories")

    class Meta:
        model = PublicBody
        fields = ["jurisdiction", "category"]


@pytest.mark.django_db
def test_database_facets_exclude_own_filter():
    berlin = JurisdictionFactory(name="Berlin")
    hamburg = JurisdictionFactory(name="Hamburg")
    environment = CategoryFactory(name="Environment", is_topic=True)
    traffic = CategoryFactory(name="Traffic", is_topic=True)

    body_a = PublicBodyFactory(jurisdiction=berlin)
    body_a.categories.add(environment)
    body_b = PublicBodyFactory(jurisdiction=berlin)
    body_b.categories.add(traffic)
    body_c = PublicBodyFactory(jurisdiction=hamburg)
    body_c.categories.add(environment)

    base = PublicBody.objects.get_directory()
    filterset = BodyFilter(
        {"jurisdiction": berlin.pk},
        queryset=base,
    )
    assert filterset.is_valid(), filterset.errors
    facets = get_database_facets(
        base,
        filterset,
        {
            "jurisdiction": {"label": "jurisdictions"},
            "categories": {"label": "topics", "query_param": "category"},
        },
        bucket_fields={"jurisdiction": "jurisdiction_id", "categories": "categories"},
    )

    jurisdiction_counts = {
        b["key"]: b["doc_count"] for b in facets["jurisdiction"]["buckets"]
    }
    assert jurisdiction_counts == {berlin.pk: 2, hamburg.pk: 1}

    category_counts = {
        b["key"]: b["doc_count"] for b in facets["categories"]["buckets"]
    }
    assert category_counts == {environment.pk: 1, traffic.pk: 1}
