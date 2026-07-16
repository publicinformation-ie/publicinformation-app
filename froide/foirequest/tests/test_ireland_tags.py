import pytest

from froide.foirequest.ireland_tags import (
    APPEALED_TO_OIC_TAG,
    INTERNAL_REVIEW_REQUESTED_TAG,
    apply_ireland_workflow_tag,
)
from froide.foirequest.models import FoiRequest


@pytest.mark.django_db
def test_apply_internal_review_tag(world):
    foirequest = FoiRequest.objects.all()[0]

    apply_ireland_workflow_tag(foirequest, INTERNAL_REVIEW_REQUESTED_TAG)

    foirequest.refresh_from_db()
    assert INTERNAL_REVIEW_REQUESTED_TAG in [t.name for t in foirequest.tags.all()]


@pytest.mark.django_db
def test_apply_oic_appeal_tag(world):
    foirequest = FoiRequest.objects.all()[0]

    apply_ireland_workflow_tag(foirequest, APPEALED_TO_OIC_TAG)

    foirequest.refresh_from_db()
    assert APPEALED_TO_OIC_TAG in [t.name for t in foirequest.tags.all()]
