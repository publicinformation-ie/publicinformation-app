import json
from pathlib import Path

from django.contrib.sites.models import Site

import pytest

from froide.foirequest.tests.factories import (
    FoiLawFactory,
    JurisdictionFactory,
    PublicBodyFactory,
    UserFactory,
)
from froide.upload.models import Upload, UploadState


@pytest.fixture
def seed_world(db):
    """A jurisdiction with a law, one public body, and a non-superuser."""
    site = Site.objects.get(id=1)
    jurisdiction = JurisdictionFactory.create(name="Ireland", slug="ireland")
    law = FoiLawFactory.create(
        site=site, jurisdiction=jurisdiction, name="Freedom of Information Act 2014"
    )
    body = PublicBodyFactory.create(
        site=site, jurisdiction=jurisdiction, name="Department of Health"
    )
    meath = PublicBodyFactory.create(
        site=site, jurisdiction=jurisdiction, name="Meath County Council"
    )
    westmeath = PublicBodyFactory.create(
        site=site, jurisdiction=jurisdiction, name="Westmeath County Council"
    )
    user = UserFactory.create(username="seeder", email="seeder@example.com")
    return {
        "jurisdiction": jurisdiction,
        "law": law,
        "body": body,
        "meath": meath,
        "westmeath": westmeath,
        "user": user,
    }


@pytest.fixture
def trusted_user(db):
    """The publishing account: trusted, not a superuser."""
    return UserFactory.create(
        username="publisher", email="publisher@example.com", is_trusted=True
    )


@pytest.fixture
def make_upload(db):
    """Build a finished-but-unmoved TUS Upload, as the browser would leave it.

    State is RECEIVING (not DONE): that is what PostalUploadForm's uploads
    look like at form-submit time, and it is when the bytes are still readable
    at `temporary_file_path`.
    """

    def _make(user, filename, content, content_type="application/pdf"):
        upload = Upload.objects.create(
            user=user,
            filename=filename,
            upload_length=len(content),
            upload_offset=len(content),
            upload_metadata=json.dumps(
                {"filename": filename, "filetype": content_type}
            ),
            state=UploadState.RECEIVING,
        )
        path = upload.get_or_create_temporary_file()
        Path(path).write_bytes(content)
        return upload

    return _make
