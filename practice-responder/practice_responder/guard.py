"""Security boundary. Pure functions, no I/O, no state.

Every rule here is a hard stop, not a heuristic. If you are tempted to add
a bypass flag for local development, add a fake mailer instead.
"""

import hmac
from email.utils import parseaddr


def normalise_address(value) -> str:
    """Bare, lowercased address from a possibly display-name-wrapped value."""
    if not value:
        return ""
    _name, address = parseaddr(value)
    return address.strip().lower()


def token_matches(expected: str, provided) -> bool:
    """Constant-time token comparison that fails closed on an unset token."""
    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)


def is_allowed_reply_target(address, reply_domain: str) -> bool:
    """True only for a real mailbox under the FOI inbound domain.

    THE load-bearing guard. The responder holds live TEM credentials and
    sends mail in response to an unauthenticated-by-default HTTP request;
    without this check a leaked webhook token turns it into a backscatter
    source aimed at arbitrary third parties. Exact-suffix matching on the
    domain part, so neither "notin.publicinformation.ie" nor
    "...publicinformation.ie.attacker.com" can slip through.
    """
    normalised = normalise_address(address)
    if normalised.count("@") != 1:
        return False
    local_part, _, domain = normalised.partition("@")
    if not local_part:
        return False
    return domain == reply_domain.strip().lower()
