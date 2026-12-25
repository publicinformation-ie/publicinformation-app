"""Predicates for keeping the practice public body out of public surfaces.

Imported by three upstream Froide modules (``publicbody/documents.py``,
``publicbody/views.py``, ``publicbody/api_views.py``) and by
``foirequest/models/request.py``. Model imports are therefore deliberately
lazy - a module-level ``from froide.publicbody.models import PublicBody``
here would run during app loading in those importers and risk an
AppRegistryNotReady error.
"""

from django.urls import reverse
from django.utils.translation import gettext as _

from .constants import PRACTICE_BODY_SLUG, PRACTICE_MARKER_KEY


def is_practice_body(publicbody) -> bool:
    """True if this PublicBody is the practice/simulation authority."""
    if publicbody is None:
        return False
    return bool((publicbody.extra_data or {}).get(PRACTICE_MARKER_KEY))


def practice_body_error(publicbodies):
    """Error message if an ordinary request includes the practice body."""
    if not any(is_practice_body(publicbody) for publicbody in publicbodies):
        return None
    return _(
        "The practice authority can only be used for practice requests. "
        "Please use the practice page at {url} instead."
    ).format(url=reverse("practice-make_request"))


def practice_publish_error():
    """Why a practice request is not published."""
    return _("A practice request can't be made public.")


def practice_replace_error():
    """Why the practice body is not replaced, or used as a replacement."""
    return _("The practice authority can't replace or be replaced by another.")


def practice_delete_errors(publicbodies):
    """Why the practice body is not deleted."""
    return [
        _("{name} cannot be deleted.").format(name=publicbody.name)
        for publicbody in publicbodies
        if is_practice_body(publicbody)
    ]


def exclude_practice_bodies(queryset):
    """Drop practice bodies from a PublicBody queryset."""
    return queryset.exclude(extra_data__contains={PRACTICE_MARKER_KEY: True})


def exclude_practice_requests(queryset):
    """Drop requests addressed to a practice body from a FoiRequest queryset."""
    return queryset.exclude(
        public_body__extra_data__contains={PRACTICE_MARKER_KEY: True}
    )


def get_practice_body():
    """The seeded practice body, or None if seed_practice_body has not run.

    Uses the base manager rather than PublicBody.objects so that a future
    manager-level exclusion cannot make the practice body unreachable to
    the code that legitimately needs it.
    """
    from froide.publicbody.models import PublicBody

    return PublicBody._base_manager.filter(slug=PRACTICE_BODY_SLUG).first()
