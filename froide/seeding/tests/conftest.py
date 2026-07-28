import json

from django.contrib.sites.models import Site

import pytest

from froide.foirequest.tests.factories import (
    FoiLawFactory,
    JurisdictionFactory,
    PublicBodyFactory,
    UserFactory,
)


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


def manifest_payload(**overrides):
    """A valid manifest dict. Override individual keys per test."""
    payload = {
        "reference": "own-2026-001",
        "title": "Records relating to hospital waiting lists",
        "public_body": "Department of Health",
        "user_email": "seeder@example.com",
        "request_date": "2026-01-10T09:00:00+00:00",
        "request_text": "Under the Freedom of Information Act 2014, I request...",
        "response_date": "2026-02-04T14:30:00+00:00",
        "response_text": "Dear Requester, please find attached the records.",
        "resolution": "successful",
        "public": True,
        "attachments": [],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def manifest_dir(tmp_path):
    """Returns a writer: write(name, **overrides) -> Path to the directory."""
    directory = tmp_path / "seed-data"
    directory.mkdir()

    def write(name="request-001.json", **overrides):
        path = directory / name
        path.write_text(json.dumps(manifest_payload(**overrides)))
        return directory

    write.directory = directory
    return write
