"""Shared querysets for the FOI request domain."""

from froide.practice.predicates import exclude_practice_requests


def listable_requests():
    """Requests that may appear on public lists, in feeds and in search.

    The single definition of "public request": public now, an FOI request, not
    a duplicate of another request, and not addressed to the practice body.
    """
    from .models import FoiRequest

    return exclude_practice_requests(FoiRequest.published.filter(same_as__isnull=True))
