"""Turn gateway highlight fragments into HTML that is safe to display."""

from django.utils.html import escape
from django.utils.safestring import mark_safe


def sanitize_highlight(text):
    """Escape everything in a gateway highlight except the ``<em>`` tags.

    The gateway returns record text with matches wrapped in ``<em>...</em>``
    and explicitly does not escape the rest.
    """
    if not text:
        return ""
    escaped = escape(text)
    escaped = escaped.replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")
    # Only the gateway's match tags were unescaped; everything else is escaped.
    return mark_safe(escaped)  # noqa: S308
