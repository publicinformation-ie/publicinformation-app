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
    """True when the request's correspondence originated off-platform.

    Provenance is sticky: this keys on the *first* message only. Seeded
    requests get a real, live secret_address, so they can and do accrue
    genuine on-platform messages later (a reply, a follow-up) -- that must
    not make the off-platform disclosure disappear, since the page still
    mixes off-platform and on-platform correspondence at that point.
    """
    messages = foirequest.messages
    if not messages:
        return False
    return messages[0].kind == MessageKind.IMPORT
