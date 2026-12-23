from datetime import datetime
from datetime import timezone as dt_timezone

from django.test import override_settings

import pytest

from froide.foirequest.models import FoiRequest
from froide.foirequest.tests.factories import (
    FoiAttachmentFactory,
    FoiMessageFactory,
    FoiRequestFactory,
)
from froide.practice.predicates import PRACTICE_MARKER_KEY
from froide.publicbody.factories import PublicBodyFactory

from ..documents import build_document, document_id

https_site = override_settings(SITE_URL="https://foi.example")


@pytest.mark.django_db
def test_private_request_has_no_document():
    req = FoiRequestFactory(visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER)

    assert build_document(req) is None


@pytest.mark.django_db
def test_duplicate_and_practice_requests_have_no_document():
    public = FoiRequestFactory()
    duplicate = FoiRequestFactory(same_as=public)
    practice = PublicBodyFactory(extra_data={PRACTICE_MARKER_KEY: True})
    practice_req = FoiRequestFactory(public_body=practice)

    assert build_document(duplicate) is None
    assert build_document(practice_req) is None


@pytest.mark.django_db
@https_site
def test_document_only_contains_public_redacted_content():
    req = FoiRequestFactory(
        title="Housing list",
        description="UNREDACTED DESCRIPTION",
        description_redacted="REDACTED DESCRIPTION",
        created_at=datetime(2023, 8, 8, 12, 0, tzinfo=dt_timezone.utc),
    )
    req.tags.add("housing")
    message = FoiMessageFactory(
        request=req,
        is_response=False,
        content_hidden=False,
        subject="UNREDACTED SUBJECT",
        subject_redacted="REDACTED SUBJECT",
        plaintext="UNREDACTED BODY",
        plaintext_redacted="REDACTED BODY",
    )
    FoiAttachmentFactory(belongs_to=message, name="approved-name.pdf", approved=True)
    FoiAttachmentFactory(belongs_to=message, name="unapproved-name.pdf", approved=False)
    FoiMessageFactory(
        request=req,
        content_hidden=True,
        subject="HIDDEN SUBJECT",
        subject_redacted="HIDDEN SUBJECT",
        plaintext_redacted="HIDDEN BODY",
    )
    FoiMessageFactory(
        request=req,
        is_draft=True,
        subject="DRAFT SUBJECT",
        subject_redacted="DRAFT SUBJECT",
        plaintext_redacted="DRAFT BODY",
    )

    doc = build_document(req)

    assert doc is not None
    text = doc["text"]
    assert "REDACTED DESCRIPTION" in text
    assert "housing" in text
    assert "REDACTED SUBJECT" in text
    assert "REDACTED BODY" in text
    assert "approved-name.pdf" in text
    for forbidden in (
        "UNREDACTED DESCRIPTION",
        "UNREDACTED SUBJECT",
        "UNREDACTED BODY",
        "unapproved-name.pdf",
        "HIDDEN SUBJECT",
        "HIDDEN BODY",
        "DRAFT SUBJECT",
        "DRAFT BODY",
    ):
        assert forbidden not in text


@pytest.mark.django_db
@https_site
def test_document_satisfies_gateway_field_rules():
    req = FoiRequestFactory(
        title="Roads request",
        status=FoiRequest.STATUS.RESOLVED,
        resolution=FoiRequest.RESOLUTION.SUCCESSFUL,
        created_at=datetime(2023, 8, 8, 12, 0, tzinfo=dt_timezone.utc),
    )

    doc = build_document(req)

    assert doc["id"] == document_id(req.pk)
    assert doc["id"] == f"app-requests:{req.pk}"
    assert isinstance(doc["title"], str) and doc["title"]
    assert isinstance(doc["text"], str)
    doc["text"].encode("utf-8")
    assert doc["url"].startswith("https://")
    assert doc["url"].endswith(req.get_absolute_url())
    assert doc["date"] == "2023-08-08"
    assert doc["year"] == 2023
    assert doc["body"] == req.public_body.name
    assert doc["status"] == "Request Successful"
    # Valid UTF-8 throughout
    for key in ("id", "title", "text", "url", "date", "body", "status"):
        doc[key].encode("utf-8")


@pytest.mark.django_db
def test_document_excludes_internal_tags():
    req = FoiRequestFactory()
    req.tags.add("housing")
    req.tags.add_internal("$internal-note")

    doc = build_document(req)

    assert "housing" in doc["text"]
    assert "$internal-note" not in doc["text"]
