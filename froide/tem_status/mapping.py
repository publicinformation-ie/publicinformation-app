from dataclasses import dataclass, field
from typing import List, Optional

from froide.foirequest.models import DeliveryStatus

Delivery = DeliveryStatus.Delivery

HARD_BOUNCE_FLAGS = frozenset({"hard_bounce", "mailbox_not_found", "mailbox_full"})
SOFT_BOUNCE_FLAGS = frozenset({"soft_bounce", "greylisted"})


@dataclass(frozen=True)
class ProviderOutcome:
    status: Optional[str]
    report_bounce: bool = False
    log: List[str] = field(default_factory=list)


def _flags(email) -> set:
    return {str(flag).lower() for flag in (email.get("flags") or [])}


def _last_try_codes(email) -> set:
    codes = set()
    for attempt in email.get("last_tries") or []:
        try:
            codes.add(int(attempt.get("code")))
        except (TypeError, ValueError):
            continue
    return codes


def build_log(email) -> List[str]:
    """Build delivery-log lines from provider diagnostics only.

    Never include message bodies or credentials; ``last_tries[].message`` is
    recipient-server SMTP text, the same kind of data the old Postfix log had.
    """
    lines = []
    for attempt in email.get("last_tries") or []:
        code = attempt.get("code")
        message = attempt.get("message") or ""
        lines.append("TEM attempt code=%s: %s\n" % (code, message))
    flags = sorted(_flags(email))
    if flags:
        lines.append("TEM flags: %s\n" % ", ".join(flags))
    status = email.get("status") or ""
    details = email.get("status_details") or ""
    if status:
        lines.append("TEM status: %s (%s)\n" % (status, details))
    return lines


def map_email(email) -> ProviderOutcome:
    """Map a TEM ``Email`` row to a ``DeliveryStatus`` outcome.

    A ``status`` of ``None`` means "leave the message pending". ``sent`` only
    counts as delivered when a recipient server returned ``250``; ``failed``
    only counts as a bounce when a hard-bounce flag is present.
    """
    status = str(email.get("status") or "").lower()
    flags = _flags(email)
    log = build_log(email)

    if status in ("new", "sending"):
        if flags & SOFT_BOUNCE_FLAGS:
            return ProviderOutcome(Delivery.STATUS_DEFERRED, False, log)
        return ProviderOutcome(None, False, log)

    if status == "sent":
        if 250 in _last_try_codes(email):
            return ProviderOutcome(Delivery.STATUS_SENT, False, log)
        return ProviderOutcome(None, False, log)

    if status == "failed":
        if flags & HARD_BOUNCE_FLAGS:
            return ProviderOutcome(Delivery.STATUS_BOUNCED, True, log)
        return ProviderOutcome(Delivery.STATUS_FAILED, False, log)

    if status == "canceled":
        return ProviderOutcome(Delivery.STATUS_FAILED, False, log)

    return ProviderOutcome(None, False, log)
