import mimetypes
import os

from django.core.files import File
from django.db import transaction

from froide.foirequest.models import FoiAttachment, FoiMessage, FoiRequest
from froide.foirequest.models.message import MessageKind
from froide.foirequest.models.request import Status
from froide.foirequest.services import generate_unique_secret_address
from froide.helper.db_utils import save_obj_with_slug

from .manifest import Manifest, parse_dt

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
        with transaction.atomic():
            _update_request(existing, data)
        return existing, False

    with transaction.atomic():
        foirequest = _create_request(
            data, user, public_body, request_date, response_date, manifest.reference
        )
        _create_outgoing_message(foirequest, user, public_body, data, request_date)
        response_message = _create_response_message(
            foirequest, public_body, data, response_date
        )
        for path in manifest.attachment_paths:
            _attach_file(response_message, path)
    return foirequest, True


def _update_request(foirequest: FoiRequest, data: dict) -> None:
    foirequest.title = data["title"]
    foirequest.description = data["request_text"]
    foirequest.description_redacted = data["request_text"]
    foirequest.public = data.get("public", True)
    foirequest.visibility = 2 if data.get("public", True) else 1
    foirequest.resolution = data["resolution"]
    foirequest.costs = data.get("costs", 0.0)
    foirequest.save(update_fields=[*UPDATABLE_FIELDS, "visibility"])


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


def _create_outgoing_message(foirequest, user, pb, data, request_date):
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
        plaintext=data["request_text"],
        plaintext_redacted=data["request_text"],
        status="",
    )


def _create_response_message(foirequest, pb, data, response_date):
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
        plaintext=data["response_text"],
        plaintext_redacted=data["response_text"],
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
