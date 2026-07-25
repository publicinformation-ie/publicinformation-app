from django.core.management import call_command

import pytest

from froide.practice.constants import PRACTICE_BODY_EMAIL, PRACTICE_BODY_SLUG
from froide.practice.predicates import get_practice_body, is_practice_body
from froide.publicbody.models import Jurisdiction, PublicBody


@pytest.fixture
def ireland(db):
    return Jurisdiction.objects.create(name="Ireland", slug="ireland")


def test_seed_creates_the_practice_body(ireland):
    call_command("seed_practice_body")

    body = get_practice_body()
    assert body is not None
    assert body.slug == PRACTICE_BODY_SLUG
    assert body.email == PRACTICE_BODY_EMAIL
    assert body.jurisdiction == ireland
    assert is_practice_body(body) is True


def test_seeded_body_is_confirmed_so_it_stays_in_the_request_flow(ireland):
    call_command("seed_practice_body")

    # PublicBodyManager.get_queryset() filters confirmed=True and a
    # non-empty email; if either were missing the practice body would be
    # invisible to the request flow, not merely to the directory.
    assert PublicBody.objects.filter(slug=PRACTICE_BODY_SLUG).exists()


def test_seed_is_idempotent(ireland):
    call_command("seed_practice_body")
    call_command("seed_practice_body")

    assert PublicBody._base_manager.filter(slug=PRACTICE_BODY_SLUG).count() == 1


def test_seed_fails_loudly_without_the_ireland_jurisdiction(db):
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_practice_body")


def test_seed_request_note_says_it_is_a_simulation(ireland):
    call_command("seed_practice_body")

    note = get_practice_body().request_note.lower()
    assert "practice" in note
    assert "no real" in note
