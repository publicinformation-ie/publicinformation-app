from django.core.management import call_command
from django.urls import reverse

import pytest

from froide.foirequest.models import FoiRequest
from froide.practice.cap import practice_cap_reached, practice_requests_used
from froide.practice.constants import PRACTICE_REQUEST_LIMIT
from froide.practice.predicates import get_practice_body
from froide.publicbody.models import Jurisdiction


@pytest.fixture
def seeded(db):
    # seed_ireland_law (not a bare Jurisdiction.objects.create) so a FoiLaw
    # exists for the jurisdiction - CreateRequestService needs
    # publicbody.default_law to resolve to something, or request creation
    # raises AttributeError on foilaw.jurisdiction.
    call_command("seed_ireland_law")
    call_command("seed_practice_body")
    return get_practice_body()


@pytest.fixture
def real_body(seeded):
    from froide.publicbody.models import PublicBody

    return PublicBody.objects.create(
        name="Department of Real Things",
        slug="department-of-real-things",
        email="foi@example.invalid",
        confirmed=True,
        jurisdiction=Jurisdiction.objects.get(slug="ireland"),
        site_id=1,
    )


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(
        username="learner",
        email="learner@example.invalid",
        password="secret123",
    )


def _make_practice_requests(user, body, count, prefix="practice"):
    for i in range(count):
        FoiRequest.objects.create(
            title=f"Practice {prefix} {i}",
            slug=f"{prefix}-{i}",
            user=user,
            public_body=body,
            public=False,
            site_id=1,
            secret_address=f"{prefix}-{i}@example.invalid",
        )


def test_anonymous_get_is_redirected_to_login(seeded, client):
    response = client.get(reverse("practice-make_request"))
    assert response.status_code == 302
    assert reverse("account-login") in response["Location"]


def test_logged_in_get_renders_the_request_form(seeded, client, user):
    client.force_login(user)
    response = client.get(reverse("practice-make_request"))
    assert response.status_code == 200
    assert response.context["publicbodies"][0] == seeded


def test_get_is_blocked_once_the_cap_is_reached(seeded, client, user):
    _make_practice_requests(user, seeded, PRACTICE_REQUEST_LIMIT)
    client.force_login(user)
    response = client.get(reverse("practice-make_request"))
    assert response.status_code == 200
    assert "practice/cap_reached.html" in [t.name for t in response.templates]


def test_post_is_blocked_once_the_cap_is_reached(seeded, client, user):
    _make_practice_requests(user, seeded, PRACTICE_REQUEST_LIMIT)
    client.force_login(user)
    response = client.post(
        reverse("practice-make_request"),
        {"subject": "Bypass attempt", "body": "Please send me records."},
    )
    assert response.status_code == 200
    assert "practice/cap_reached.html" in [t.name for t in response.templates]
    assert FoiRequest.objects.filter(title="Bypass attempt").count() == 0


def test_cap_helpers_count_only_practice_requests(seeded, real_body, user):
    _make_practice_requests(user, seeded, 2)
    FoiRequest.objects.create(
        title="A real request",
        slug="a-real-request",
        user=user,
        public_body=real_body,
        public=True,
        site_id=1,
    )
    assert practice_requests_used(user) == 2
    assert practice_cap_reached(user) is False


def test_cap_reached_is_true_at_the_limit(seeded, user):
    _make_practice_requests(user, seeded, PRACTICE_REQUEST_LIMIT)
    assert practice_cap_reached(user) is True


def test_created_request_is_private_and_addressed_to_the_practice_body(
    seeded, client, user
):
    client.force_login(user)
    client.post(
        reverse("practice-make_request"),
        {
            "subject": "Records about the fictional canal",
            "body": "Please send me all records about the fictional canal.",
            "public": "True",  # a direct POST trying to make it public
            "address": "1 Test Street, Dublin",
            "terms": "on",
        },
    )
    foirequest = FoiRequest.objects.get(title="Records about the fictional canal")
    assert foirequest.public is False
    assert foirequest.visibility == FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER
    assert foirequest.public_body == seeded
