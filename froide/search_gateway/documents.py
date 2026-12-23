"""Build the gateway documents for public FOI requests.

Only content an anonymous visitor can read on the request page is included.
The Elasticsearch text template is not reused because it includes attachment
names without checking approval.
"""

from froide.foirequest.models import FoiMessage, FoiRequest
from froide.foirequest.querysets import listable_requests

from .client import SCOPE


def document_id(request_id):
    return f"{SCOPE}:{request_id}"


def _approved_attachment_names(message):
    names = []
    for attachment in message.foiattachment_set.all():
        if attachment.approved and not attachment.is_irrelevant:
            names.append(attachment.name)
    return names


def _message_text(message):
    parts = []
    if message.subject_redacted:
        parts.append(message.subject_redacted)
    if message.plaintext_redacted:
        parts.append(message.plaintext_redacted)
    parts.extend(_approved_attachment_names(message))
    return "\n".join(parts)


def build_document(foirequest):
    """Return the gateway document for a listable request, or None."""
    if foirequest.pk is None:
        return None
    if not listable_requests().filter(pk=foirequest.pk).exists():
        return None

    parts = []
    description = foirequest.get_description()
    if description:
        parts.append(description)
    # .all() on this manager leaves out internal ("$") moderation tags;
    # values_list() would not.
    parts.extend(tag.name for tag in foirequest.tags.all())

    messages = (
        FoiMessage.objects.filter(request=foirequest)
        .exclude(content_hidden=True)
        .order_by("timestamp")
        .prefetch_related("foiattachment_set")
    )
    for message in messages:
        message_text = _message_text(message)
        if message_text:
            parts.append(message_text)

    first = foirequest.first_message or foirequest.created_at
    if foirequest.status == FoiRequest.STATUS.RESOLVED and foirequest.resolution:
        status = foirequest.get_resolution_display()
    else:
        status = foirequest.get_status_display()

    return {
        "id": document_id(foirequest.pk),
        "title": foirequest.title,
        "text": "\n".join(str(part) for part in parts if part),
        "url": foirequest.get_absolute_domain_url(),
        "date": first.date().isoformat() if first else None,
        "year": first.year if first else None,
        "body": foirequest.public_body.name if foirequest.public_body else "",
        "status": str(status),
    }
