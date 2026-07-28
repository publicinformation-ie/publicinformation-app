from django import template

from froide.foirequest.models.message import MessageKind
from froide.seeding.labels import OFF_PLATFORM_KIND_LABEL

register = template.Library()


@register.filter
def message_kind_label(message):
    """The kind label, with MessageKind.IMPORT overridden for this fork."""
    if message.kind == MessageKind.IMPORT:
        return OFF_PLATFORM_KIND_LABEL
    return message.get_kind_display()


@register.filter
def is_off_platform(foirequest):
    """True when every message on the request was imported, not exchanged here."""
    messages = foirequest.messages
    if not messages:
        return False
    return all(m.kind == MessageKind.IMPORT for m in messages)
