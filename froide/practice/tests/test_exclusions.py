from django.core.management import call_command

import pytest

from froide.practice.predicates import get_practice_body
from froide.publicbody.documents import PublicBodyDocument
from froide.publicbody.models import Jurisdiction, PublicBody


@pytest.fixture
def seeded(db):
    Jurisdiction.objects.create(name="Ireland", slug="ireland")
    call_command("seed_practice_body")
    return get_practice_body()


@pytest.fixture
def real_body(db):
    jurisdiction = Jurisdiction.objects.get(slug="ireland")
    return PublicBody.objects.create(
        name="Department of Real Things",
        slug="department-of-real-things",
        email="foi@example.invalid",
        confirmed=True,
        jurisdiction=jurisdiction,
        site_id=1,
    )


def test_practice_body_is_not_indexed(seeded):
    assert PublicBodyDocument().should_index_object(seeded) is False


def test_real_confirmed_body_is_still_indexed(seeded, real_body):
    assert PublicBodyDocument().should_index_object(real_body) is True


def test_unconfirmed_real_body_is_still_not_indexed(seeded, real_body):
    real_body.confirmed = False
    assert PublicBodyDocument().should_index_object(real_body) is False
