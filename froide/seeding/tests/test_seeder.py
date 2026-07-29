from datetime import date
from unittest import mock

import pytest

from froide.foirequest.models import FoiRequest
from froide.foirequest.models.message import MessageKind
from froide.foirequest.models.request import Status
from froide.foirequest.tests.factories import (
    FoiMessageFactory,
    FoiRequestFactory,
    UserFactory,
)
from froide.seeding.manifest import ManifestError, load_manifests
from froide.seeding.seeder import (
    create_draft_request,
    is_seeded_draft,
    publish_response,
    seed_request,
)
from froide.seeding.tests.pdfs import PDF_WITH_TEXT
from froide.upload.models import Upload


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


def test_create_draft_request_makes_a_hidden_awaiting_request(seed_world):
    foirequest = create_draft_request(
        user=seed_world["user"],
        public_body=seed_world["body"],
        title="Records about hospital waiting lists",
        request_text="Under the Freedom of Information Act 2014, I request...",
        request_date=date(2026, 1, 10),
    )

    assert foirequest.public is False
    assert foirequest.visibility == 1
    assert foirequest.status == Status.AWAITING_RESPONSE
    assert foirequest.reference.startswith("web-")
    assert foirequest.law == seed_world["law"]
    assert len(foirequest.messages) == 1
    assert foirequest.messages[0].is_response is False


def test_a_fresh_draft_is_recognised_as_a_seeded_draft(seed_world):
    foirequest = create_draft_request(
        user=seed_world["user"],
        public_body=seed_world["body"],
        title="Title",
        request_text="Text",
        request_date=date(2026, 1, 10),
    )

    assert is_seeded_draft(foirequest, seed_world["user"]) is True


def test_a_draft_owned_by_someone_else_is_not_a_seeded_draft(seed_world):
    foirequest = create_draft_request(
        user=seed_world["user"],
        public_body=seed_world["body"],
        title="Title",
        request_text="Text",
        request_date=date(2026, 1, 10),
    )
    stranger = UserFactory.create(username="stranger2", email="stranger2@example.com")

    assert is_seeded_draft(foirequest, stranger) is False


def test_publish_response_attaches_files_and_publishes(
    seed_world, make_upload, django_capture_on_commit_callbacks
):
    foirequest = create_draft_request(
        user=seed_world["user"],
        public_body=seed_world["body"],
        title="Title",
        request_text="Text",
        request_date=date(2026, 1, 10),
    )
    upload = make_upload(seed_world["user"], "response.pdf", PDF_WITH_TEXT)

    with mock.patch("filingcabinet.tasks.process_document_task.delay"):
        with django_capture_on_commit_callbacks(execute=True):
            publish_response(
                foirequest=foirequest,
                response_text="Please find attached the records.",
                response_date=date(2026, 2, 4),
                resolution="successful",
                uploads=[upload],
            )

    foirequest.refresh_from_db()
    assert foirequest.public is True
    assert foirequest.visibility == 2
    assert foirequest.status == Status.RESOLVED
    assert foirequest.resolution == "successful"
    foirequest._messages = None
    assert len(foirequest.messages) == 2

    attachment = foirequest.messages[1].foiattachment_set.get()
    assert attachment.name == "response.pdf"
    assert attachment.approved is True
    # The document must be public: it is created while the request is being
    # published, and a stale `public=False` here would hide the PDF page.
    assert attachment.document.public is True
    # The Upload row is consumed, not left behind.
    assert Upload.objects.filter(pk=upload.pk).exists() is False
