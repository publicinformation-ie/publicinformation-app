from datetime import timedelta

from django.utils import timezone

import pytest

from froide.account.factories import UserFactory
from froide.foirequest.models import FoiRequest
from froide.foirequest.querysets import listable_requests
from froide.practice.predicates import PRACTICE_MARKER_KEY
from froide.publicbody.factories import PublicBodyFactory

from .factories import FoiRequestFactory


@pytest.mark.django_db
def test_listable_requests_only_public_non_foi_duplicates_and_practice():
    public = FoiRequestFactory(title="Public")
    FoiRequestFactory(
        title="Private", visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER
    )
    FoiRequestFactory(title="Not FOI", is_foi=False)
    FoiRequestFactory(title="Duplicate", same_as=public)
    practice_body = PublicBodyFactory(extra_data={PRACTICE_MARKER_KEY: True})
    FoiRequestFactory(title="Practice", public_body=practice_body)

    listable = list(listable_requests())

    assert [r.pk for r in listable] == [public.pk]


@pytest.mark.django_db
def test_listable_requests_is_ordered_by_last_message():
    user = UserFactory()
    older = FoiRequestFactory(
        user=user, last_message=timezone.now() - timedelta(days=2)
    )
    newer = FoiRequestFactory(user=user, last_message=timezone.now())

    assert list(listable_requests()) == [newer, older]
