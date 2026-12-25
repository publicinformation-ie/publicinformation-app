from django.urls import reverse

import pytest

from froide.account.factories import UserFactory
from froide.foirequest.tests.factories import FoiRequestFactory
from froide.publicbody.models import PublicBody


@pytest.fixture
def tagged_request(db):
    foirequest = FoiRequestFactory()
    foirequest.tags.add("housing")
    foirequest.tags.add_internal("$needs-check")
    return foirequest


def get_tags(client, query):
    url = reverse("api:request-tags-autocomplete")
    return [t["value"] for t in client.get(url, {"q": query}).json()["objects"]]


def get_request_count(client, tag):
    response = client.get(reverse("api:request-list"), {"tags": tag})
    return response.json()["meta"]["total_count"]


def test_internal_tags_are_not_public(client, tagged_request):
    for user in (None, UserFactory(), tagged_request.user):
        if user is not None:
            client.force_login(user)
        assert get_tags(client, "$") == []
        assert get_request_count(client, "$needs-check") == 0
        assert get_tags(client, "hous") == ["housing"]
        assert get_request_count(client, "housing") == 1


def test_staff_can_use_internal_tags(client, tagged_request):
    client.force_login(UserFactory(is_staff=True))

    assert get_tags(client, "$") == ["$needs-check"]
    assert get_request_count(client, "$needs-check") == 1


def test_request_api_lists_only_public_tags(client, tagged_request):
    response = client.get(
        reverse("api:request-detail", kwargs={"pk": tagged_request.pk})
    )

    assert response.json()["tags"] == ["housing"]


@pytest.mark.django_db
def test_new_request_cannot_set_internal_tags(client, world):
    user = UserFactory()
    client.force_login(user)

    response = client.post(
        reverse("foirequest-make_request"),
        {
            "subject": "Request with tags",
            "body": "Please send me the records.",
            "public": "True",
            "publicbody": PublicBody.objects.first().pk,
            "tags": "roads, $needs-check",
        },
    )

    assert response.status_code == 302
    foirequest = user.foirequest_set.get()
    assert [t.name for t in foirequest.tags.all()] == ["roads"]
    assert foirequest.tags.all_internal() == []
