import pytest

from froide.foirequest.filters import FoiRequestDatabaseFilterSet
from froide.foirequest.models import FoiRequest
from froide.foirequest.querysets import listable_requests

from .factories import FoiProjectFactory, FoiRequestFactory


def run_filter(data, base=None):
    if base is None:
        base = listable_requests()
    fs = FoiRequestDatabaseFilterSet(data, queryset=base)
    assert fs.is_valid(), fs.errors
    return list(fs.qs)


@pytest.mark.django_db
def test_status_resolution_overdue_and_fee_filters(request_data):
    assert run_filter({"status": "successful"}) == [request_data["req_berlin"]]
    assert run_filter({"status": "awaiting-response"}) == [request_data["req_hamburg"]]
    assert run_filter({"status": "overdue"}) == [request_data["req_hamburg"]]
    assert run_filter({"status": "has-fee"}) == [request_data["req_berlin"]]


@pytest.mark.django_db
def test_jurisdiction_and_rank_filters(request_data):
    assert run_filter({"jurisdiction": "berlin"}) == [request_data["req_berlin"]]
    assert run_filter({"jurisdiction_rank": 2}) == [request_data["req_hamburg"]]


@pytest.mark.django_db
def test_category_and_classification_include_descendants(request_data):
    assert run_filter({"category": "environment"}) == [request_data["req_berlin"]]
    assert set(run_filter({"classification": "ministry"})) == {
        request_data["req_berlin"],
        request_data["req_hamburg"],
    }


@pytest.mark.django_db
def test_tag_publicbody_user_and_organization_filters(request_data):
    assert run_filter({"tag": "alpha"}) == [request_data["req_berlin"]]
    assert run_filter({"publicbody": "berlin-body"}) == [request_data["req_berlin"]]
    assert run_filter({"user": "user1"}) == [request_data["req_berlin"]]
    assert run_filter({"organization": "org"}) == [request_data["req_berlin"]]


@pytest.mark.django_db
def test_campaign_and_no_campaign_filters(request_data):
    assert run_filter({"campaign": "campaign"}) == [request_data["req_berlin"]]
    assert run_filter({"campaign": "-"}) == [request_data["req_hamburg"]]


@pytest.mark.django_db
def test_first_and_last_date_range_filters(request_data):
    assert run_filter({"first_after": "2024-03-01"}) == [request_data["req_hamburg"]]
    assert run_filter({"first_before": "2024-02-01"}) == [request_data["req_berlin"]]
    assert run_filter({"last_after": "2024-06-01"}) == [request_data["req_hamburg"]]
    assert run_filter({"last_before": "2024-03-01"}) == [request_data["req_berlin"]]


@pytest.mark.django_db
def test_sort_filter(request_data):
    ascending = run_filter({"sort": "last"})
    descending = run_filter({"sort": "-last"})
    assert ascending == [request_data["req_berlin"], request_data["req_hamburg"]]
    assert descending == [request_data["req_hamburg"], request_data["req_berlin"]]


@pytest.mark.django_db
def test_hide_project_duplicates_filter(request_data):
    project = FoiProjectFactory()
    first = FoiRequestFactory(
        title="Project first", public_body=request_data["pb_berlin"]
    )
    second = FoiRequestFactory(
        title="Project second", public_body=request_data["pb_berlin"]
    )
    project.add_requests(FoiRequest.objects.filter(pk__in=[first.pk, second.pk]))
    first.refresh_from_db()
    second.refresh_from_db()

    visible = run_filter({"hide_project_duplicates": "on"})
    assert first in visible
    assert second not in visible
    assert request_data["req_berlin"] in visible
    assert request_data["req_hamburg"] in visible

    all_requests = run_filter({})
    assert second in all_requests


@pytest.mark.django_db
def test_combined_filters(request_data):
    results = run_filter(
        {
            "jurisdiction": "berlin",
            "category": "environment",
            "classification": "ministry",
            "status": "successful",
            "campaign": "campaign",
            "q": "anything",
        }
    )
    assert results == [request_data["req_berlin"]]
