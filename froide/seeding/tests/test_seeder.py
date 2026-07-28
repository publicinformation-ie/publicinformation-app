from unittest import mock

import pytest

from froide.foirequest.models import FoiRequest
from froide.foirequest.models.message import MessageKind
from froide.foirequest.tests.factories import (
    FoiMessageFactory,
    FoiRequestFactory,
    UserFactory,
)
from froide.seeding.manifest import ManifestError, load_manifests
from froide.seeding.seeder import seed_request
from froide.seeding.tests.pdfs import PDF_WITH_TEXT


def test_seed_request_creates_a_resolved_public_request(seed_world, manifest_dir):
    manifest = load_manifests(manifest_dir())[0]

    foirequest, created = seed_request(manifest, seed_world["user"], seed_world["body"])

    assert created is True
    assert foirequest.reference == "own-2026-001"
    assert foirequest.status == "resolved"
    assert foirequest.resolution == "successful"
    assert foirequest.public is True
    assert foirequest.visibility == 2
    assert foirequest.law == seed_world["law"]
    assert len(foirequest.messages) == 2


def test_seeding_twice_updates_rather_than_duplicating(seed_world, manifest_dir):
    directory = manifest_dir()
    manifest = load_manifests(directory)[0]
    seed_request(manifest, seed_world["user"], seed_world["body"])

    directory = manifest_dir(title="Corrected title")
    manifest = load_manifests(directory)[0]
    foirequest, created = seed_request(manifest, seed_world["user"], seed_world["body"])

    assert created is False
    assert FoiRequest.objects.filter(reference="own-2026-001").count() == 1
    assert foirequest.title == "Corrected title"
    # Messages are not rebuilt on update: their attachments may already have
    # published Document pages whose URLs must not change.
    assert len(foirequest.messages) == 2


def test_pdf_attachments_become_filingcabinet_documents(
    seed_world, manifest_dir, django_capture_on_commit_callbacks
):
    directory = manifest_dir(attachments=["good.pdf"])
    (directory / "good.pdf").write_bytes(PDF_WITH_TEXT)
    manifest = load_manifests(directory)[0]

    with mock.patch("filingcabinet.tasks.process_document_task.delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            foirequest, _created = seed_request(
                manifest, seed_world["user"], seed_world["body"]
            )

    attachment = foirequest.messages[1].foiattachment_set.get()
    assert attachment.approved is True
    assert attachment.document is not None
    assert attachment.document.public is True
    assert attachment.document.pending is True
    assert attachment.document.publicbody == seed_world["body"]
    delay.assert_called_once_with(attachment.document.pk)


def test_reseeding_refuses_to_overwrite_an_unrelated_requests_reference(
    seed_world, manifest_dir
):
    """reference is a plain, non-unique CharField also used elsewhere in
    upstream Froide. A manifest reference colliding with a real, unrelated
    request must not silently overwrite it."""
    other_user = UserFactory.create(username="stranger", email="stranger@example.com")
    stranger_request = FoiRequestFactory.create(
        user=other_user, reference="own-2026-001"
    )
    FoiMessageFactory.create(request=stranger_request, kind=MessageKind.EMAIL)

    directory = manifest_dir()
    manifest = load_manifests(directory)[0]

    with pytest.raises(ManifestError, match="own-2026-001"):
        seed_request(manifest, seed_world["user"], seed_world["body"])

    stranger_request.refresh_from_db()
    assert stranger_request.user_id == other_user.pk
    # No duplicate was created either -- the seeder aborts loudly instead.
    assert FoiRequest.objects.filter(reference="own-2026-001").count() == 1


def test_reseeding_refuses_when_reference_matches_a_request_owned_by_a_different_user(
    seed_world, manifest_dir
):
    """Even a fully-imported request must belong to the resolved user."""
    other_user = UserFactory.create(username="other", email="other@example.com")
    other_request = FoiRequestFactory.create(user=other_user, reference="own-2026-001")
    FoiMessageFactory.create(request=other_request, kind=MessageKind.IMPORT)

    directory = manifest_dir()
    manifest = load_manifests(directory)[0]

    with pytest.raises(ManifestError, match="own-2026-001"):
        seed_request(manifest, seed_world["user"], seed_world["body"])


def test_reseeding_with_public_false_unpublishes_attached_documents(
    seed_world, manifest_dir, django_capture_on_commit_callbacks
):
    directory = manifest_dir(attachments=["good.pdf"])
    (directory / "good.pdf").write_bytes(PDF_WITH_TEXT)
    manifest = load_manifests(directory)[0]

    with mock.patch("filingcabinet.tasks.process_document_task.delay"):
        with django_capture_on_commit_callbacks(execute=True):
            foirequest, _created = seed_request(
                manifest, seed_world["user"], seed_world["body"]
            )
    attachment = foirequest.messages[1].foiattachment_set.get()
    assert attachment.document.public is True

    directory = manifest_dir(attachments=["good.pdf"], public=False)
    manifest = load_manifests(directory)[0]
    with mock.patch("filingcabinet.tasks.process_document_task.delay"):
        with django_capture_on_commit_callbacks(execute=True):
            foirequest, created = seed_request(
                manifest, seed_world["user"], seed_world["body"]
            )

    assert created is False
    assert foirequest.public is False
    attachment.document.refresh_from_db()
    assert attachment.document.public is False


def test_non_pdf_attachments_do_not_get_documents(seed_world, manifest_dir):
    directory = manifest_dir(attachments=["notes.txt"])
    (directory / "notes.txt").write_bytes(b"a plain text note")
    manifest = load_manifests(directory)[0]

    foirequest, _created = seed_request(
        manifest, seed_world["user"], seed_world["body"]
    )

    attachment = foirequest.messages[1].foiattachment_set.get()
    assert attachment.document is None
