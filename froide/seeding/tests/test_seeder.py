from datetime import date
from unittest import mock

from froide.foirequest.models.request import Status
from froide.foirequest.tests.factories import UserFactory
from froide.seeding.seeder import (
    create_draft_request,
    is_seeded_draft,
    publish_response,
)
from froide.seeding.tests.pdfs import PDF_WITH_TEXT
from froide.upload.models import Upload


def test_a_non_pdf_attachment_gets_no_document(
    seed_world, make_upload, django_capture_on_commit_callbacks
):
    foirequest = create_draft_request(
        user=seed_world["user"],
        public_body=seed_world["body"],
        title="Title",
        request_text="Text",
        request_date=date(2026, 1, 10),
    )
    upload = make_upload(
        seed_world["user"], "notes.txt", b"a plain text note", content_type="text/plain"
    )

    with django_capture_on_commit_callbacks(execute=True):
        publish_response(
            foirequest=foirequest,
            response_text="See note.",
            response_date=date(2026, 2, 4),
            resolution="successful",
            uploads=[upload],
        )

    foirequest._messages = None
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
