import base64
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from froide.practice.predicates import is_practice_body

from .alerts import notify_maintainer, ping_healthchecks
from .models import BreakerState, HeldMessage, SendEvent

logger = logging.getLogger(__name__)


def _count_since(since) -> int:
    return SendEvent.objects.filter(created__gte=since).count()


def encode_attachments(attachments) -> list:
    return [
        [name, base64.b64encode(data).decode("ascii"), mimetype]
        for name, data, mimetype in (attachments or [])
    ]


def decode_attachments(raw) -> list:
    return [(n, base64.b64decode(d), m) for n, d, m in (raw or [])]


def _hold(message, attachments):
    HeldMessage.objects.update_or_create(
        message=message,
        defaults={"attachments_json": encode_attachments(attachments)},
    )


def should_hold(message, attachments) -> bool:
    """True (and message persisted as held) if it must not be sent now.

    Fail-closed: any error in counting latches the breaker and holds.
    """
    request = message.request
    if is_practice_body(getattr(request, "public_body", None)):
        return False

    alert = None
    try:
        with transaction.atomic():
            state = BreakerState.get(for_update=True)
            if not state.tripped:
                now = timezone.now()
                hourly = _count_since(now - timedelta(hours=1))
                daily = _count_since(now - timedelta(hours=24))
                if hourly >= settings.OUTBOUND_BREAKER_HOURLY_LIMIT:
                    reason = "hourly limit %s reached" % (
                        settings.OUTBOUND_BREAKER_HOURLY_LIMIT
                    )
                elif daily >= settings.OUTBOUND_BREAKER_DAILY_LIMIT:
                    reason = "daily limit %s reached" % (
                        settings.OUTBOUND_BREAKER_DAILY_LIMIT
                    )
                else:
                    SendEvent.objects.create(created=now)
                    return False
                state.trip(reason)
                alert = reason
            _hold(message, attachments)
    except Exception as exc:
        logger.exception("Outbound breaker check failed; latching")
        _latch_after_failure(message, attachments)
        alert = "counter failure: %r" % (exc,)
        reason = "counter failure"
        _notify(reason, alert)
        return True
    if alert:
        _notify(alert, alert)
    return True


def _latch_after_failure(message, attachments):
    try:
        with transaction.atomic():
            BreakerState.get(for_update=True).trip("counter failure")
            _hold(message, attachments)
    except Exception:
        logger.exception("Could not persist breaker latch; holding in-process")


def _notify(reason, detail):
    try:
        _send_alert(reason, detail)
    except Exception:
        logger.exception("Breaker alert raised; message stays held")


def top_senders(limit=5):
    rows = (
        HeldMessage.objects.values("message__sender_user__id")
        .annotate(n=Count("id"))
        .order_by("-n", "message__sender_user__id")[:limit]
    )
    return [(r["message__sender_user__id"], r["n"]) for r in rows]


def _send_alert(reason, detail):
    # Best-effort stats: the alert must go out even if counting is what broke.
    try:
        now = timezone.now()
        hourly = _count_since(now - timedelta(hours=1))
        daily = _count_since(now - timedelta(hours=24))
    except Exception:
        hourly = daily = "unavailable"
    try:
        held = HeldMessage.objects.count()
        senders = (
            "\n".join("  user id %s: %s held" % (uid, n) for uid, n in top_senders())
            or "  (none)"
        )
    except Exception:
        held = "unavailable"
        senders = "  (unavailable)"
    ping_healthchecks(False, "Breaker TRIPPED: %s (held %s)" % (reason, held))
    notify_maintainer(
        "[publicinformation] Outbound FOI mail breaker TRIPPED",
        "Outbound FOI mail is held.\n\n"
        "Limit tripped: %s\n"
        "Detail: %s\n"
        "Sends in last hour: %s (limit %s)\n"
        "Sends in last 24h: %s (limit %s)\n"
        "Messages held: %s\n\n"
        "Top senders by held count:\n%s\n\n"
        "Use the Release or Discard actions in Django admin "
        "(Outbound breaker > outbound circuit breaker)."
        % (
            reason,
            detail,
            hourly,
            settings.OUTBOUND_BREAKER_HOURLY_LIMIT,
            daily,
            settings.OUTBOUND_BREAKER_DAILY_LIMIT,
            held,
            senders,
        ),
    )
