import pytest

from froide.foirequest.models import FoiRequest
from froide.practice.constants import PRACTICE_BODY_SLUG
from froide.practice.predicates import (
    exclude_practice_bodies,
    exclude_practice_requests,
    get_practice_body,
    is_practice_body,
)
from froide.publicbody.models import Jurisdiction, PublicBody


@pytest.fixture
def jurisdiction(db):
    return Jurisdiction.objects.create(name="Ireland", slug="ireland")


@pytest.fixture
def practice_body(db, jurisdiction):
    return PublicBody.objects.create(
        name="Practice Authority",
        slug=PRACTICE_BODY_SLUG,
        email="practice@publicinformation.ie",
        confirmed=True,
        jurisdiction=jurisdiction,
        extra_data={"is_practice": True},
        site_id=1,
    )


@pytest.fixture
def real_body(db, jurisdiction):
    return PublicBody.objects.create(
        name="Department of Real Things",
        slug="department-of-real-things",
        email="foi@example.invalid",
        confirmed=True,
        jurisdiction=jurisdiction,
        site_id=1,
    )


def test_is_practice_body_true_for_marked_body(practice_body):
    assert is_practice_body(practice_body) is True


def test_is_practice_body_false_for_unmarked_body(real_body):
    assert is_practice_body(real_body) is False


def test_is_practice_body_false_when_marker_is_false(real_body):
    real_body.extra_data = {"is_practice": False}
    assert is_practice_body(real_body) is False


def test_exclude_practice_bodies_drops_only_the_practice_body(practice_body, real_body):
    result = exclude_practice_bodies(PublicBody.objects.all())
    slugs = set(result.values_list("slug", flat=True))
    assert practice_body.slug not in slugs
    assert real_body.slug in slugs


def test_get_practice_body_returns_the_seeded_body(practice_body):
    assert get_practice_body() == practice_body


def test_get_practice_body_returns_none_when_unseeded(db):
    assert get_practice_body() is None


def test_exclude_practice_requests_drops_requests_to_the_practice_body(
    practice_body, real_body, django_user_model
):
    user = django_user_model.objects.create_user(
        username="learner", email="learner@example.invalid", password="x"
    )
    FoiRequest.objects.create(
        title="Practice one",
        slug="practice-one",
        user=user,
        public_body=practice_body,
        public=False,
        site_id=1,
        secret_address="practice-one-secret",
    )
    FoiRequest.objects.create(
        title="Real one",
        slug="real-one",
        user=user,
        public_body=real_body,
        public=True,
        site_id=1,
        secret_address="real-one-secret",
    )
    titles = set(
        exclude_practice_requests(FoiRequest.objects.all()).values_list(
            "title", flat=True
        )
    )
    assert titles == {"Real one"}
