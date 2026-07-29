import mimetypes
import os

from django.core.files import File
from django.db import transaction

from froide.foirequest.models import FoiAttachment, FoiMessage, FoiRequest
from froide.foirequest.models.message import MessageKind
from froide.foirequest.models.request import Status
from froide.foirequest.services import generate_unique_secret_address
from froide.helper.db_utils import save_obj_with_slug

from .manifest import Manifest, ManifestError, parse_dt

# Fields refreshed when a manifest is re-seeded. Messages and attachments are
# deliberately absent: once seeded they may have published Document pages, and
# rebuilding them would change public URLs.
UPDATABLE_FIELDS = (
    "title",
    "description",
    "description_redacted",
    "public",
    "resolution",
    "costs",
)


def seed_request(manifest: Manifest, user, public_body) -> tuple[FoiRequest, bool]:
    data = manifest.data
    request_date = parse_dt(data["request_date"])
    response_date = parse_dt(data["response_date"])

    existing = FoiRequest.objects.filter(reference=manifest.reference).first()
    if existing is not None:
        _check_seeded_ownership(existing, user, manifest.reference)
        with transaction.atomic():
            _update_request(existing, data)
        return existing, False

    with transaction.atomic():
        foirequest = _create_request(
            data, user, public_body, request_date, response_date, manifest.reference
        )
        _create_outgoing_message(
            foirequest, user, public_body, data["request_text"], request_date
        )
        response_message = _create_response_message(
            foirequest, public_body, data["response_text"], response_date
        )
        for path in manifest.attachment_paths:
            _attach_file(response_message, path)
    return foirequest, True


def _check_seeded_ownership(existing: FoiRequest, user, reference: str) -> None:
    """Guard against `reference` colliding with an unrelated request.

    FoiRequest.reference is a plain, non-unique CharField also used
    elsewhere in upstream Froide (campaign/external refs). A manifest
    reusing a reference that happens to match a real user's unrelated
    request must not silently overwrite it -- fail loudly instead so the
    operator picks a different reference.
    """
    matched_this_pipeline = (
        existing.user_id == user.pk
        and bool(existing.messages)
        and all(m.kind == MessageKind.IMPORT for m in existing.messages)
    )
    if not matched_this_pipeline:
        raise ManifestError(
            f"Reference {reference!r} matches FoiRequest #{existing.pk}, which "
            "was not created by this seeding pipeline for this user (owner "
            f"user_id={existing.user_id}, expected {user.pk}). Refusing to "
            "overwrite it -- pick a different reference."
        )


def _update_request(foirequest: FoiRequest, data: dict) -> None:
    foirequest.title = data["title"]
    foirequest.description = data["request_text"]
    foirequest.description_redacted = data["request_text"]
    foirequest.public = data.get("public", True)
    foirequest.visibility = 2 if data.get("public", True) else 1
    foirequest.resolution = data["resolution"]
    foirequest.costs = data.get("costs", 0.0)
    foirequest.save(update_fields=[*UPDATABLE_FIELDS, "visibility"])
    _sync_document_visibility(foirequest)


def _sync_document_visibility(foirequest: FoiRequest) -> None:
    """Propagate FoiRequest.public to attached filingcabinet Documents.

    Documents created via `create_document()` carry their own independent
    `public` flag, set once at creation time from the request's public-ness
    at that moment. Re-seeding with a changed "public" value must keep the
    document (and its indexed page text) in sync, or a re-seeded-private
    request can leave a previously-published PDF page reachable.
    """
    attachments = FoiAttachment.objects.filter(
        belongs_to__request=foirequest, document__isnull=False
    ).select_related("document")
    for attachment in attachments:
        document = attachment.document
        if document.public != foirequest.public:
            document.public = foirequest.public
            document.save()


def _create_request(data, user, pb, request_date, response_date, reference):
    law = pb.default_law
    foirequest = FoiRequest(
        title=data["title"],
        reference=reference,
        public_body=pb,
        user=user,
        description=data["request_text"],
        description_redacted=data["request_text"],
        public=data.get("public", True),
        status=Status.RESOLVED,
        resolution=data["resolution"],
        resolved_on=response_date,
        visibility=2 if data.get("public", True) else 1,
        checked=True,
        is_foi=True,
        costs=data.get("costs", 0.0),
        law=law,
        jurisdiction=law.jurisdiction if law else pb.jurisdiction,
        secret_address=generate_unique_secret_address(user),
        created_at=request_date,
        last_message=response_date,
        site_id=1,
    )
    save_obj_with_slug(foirequest)
    return foirequest


def _create_outgoing_message(foirequest, user, pb, request_text: str, request_date):
    subject = f"{foirequest.title} [#{foirequest.pk}]"
    return FoiMessage.objects.create(
        request=foirequest,
        kind=MessageKind.IMPORT,
        sent=True,
        is_response=False,
        sender_user=user,
        sender_email=foirequest.secret_address,
        sender_name=user.display_name(),
        recipient_public_body=pb,
        recipient=pb.name,
        recipient_email=pb.email,
        timestamp=request_date,
        subject=subject,
        subject_redacted=subject,
        plaintext=request_text,
        plaintext_redacted=request_text,
        status="",
    )


def _create_response_message(foirequest, pb, response_text: str, response_date):
    subject = f"Re: {foirequest.title} [#{foirequest.pk}]"
    return FoiMessage.objects.create(
        request=foirequest,
        kind=MessageKind.IMPORT,
        sent=True,
        is_response=True,
        sender_public_body=pb,
        sender_email=pb.email,
        sender_name=pb.name,
        recipient=foirequest.user.display_name(),
        recipient_email=foirequest.secret_address,
        timestamp=response_date,
        subject=subject,
        subject_redacted=subject,
        plaintext=response_text,
        plaintext_redacted=response_text,
        status="",
    )


def _attach_file(message, path):
    name = os.path.basename(path)
    filetype = mimetypes.guess_type(name)[0]
    with open(path, "rb") as fh:
        attachment = FoiAttachment.objects.create(
            belongs_to=message,
            name=name,
            file=File(fh, name=name),
            size=os.path.getsize(path),
            filetype=filetype or "application/octet-stream",
            format=os.path.splitext(name)[1].lstrip(".").lower(),
            can_approve=True,
            approved=True,
        )
    # Queues filingcabinet conversion so the PDF gets a paginated, text-indexed
    # public document page. No-ops for non-PDFs.
    attachment.create_document()
    return attachment
