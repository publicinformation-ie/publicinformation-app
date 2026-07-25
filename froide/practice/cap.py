"""Per-user cap on practice requests.

Kept out of predicates.py deliberately: upstream Froide modules import
predicates at module scope, and this module imports FoiRequest.
"""

from .constants import PRACTICE_MARKER_KEY, PRACTICE_REQUEST_LIMIT


def practice_requests_used(user) -> int:
    """How many practice requests this user has already sent."""
    from froide.foirequest.models import FoiRequest

    if not user.is_authenticated:
        return 0
    return FoiRequest.objects.filter(
        user=user,
        **{f"public_body__extra_data__{PRACTICE_MARKER_KEY}": True},
    ).count()


def practice_cap_reached(user) -> bool:
    """True when the user has no practice requests left."""
    return practice_requests_used(user) >= PRACTICE_REQUEST_LIMIT
