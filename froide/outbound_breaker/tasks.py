import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from celery import shared_task

from .alerts import notify_maintainer, ping_healthchecks
from .guard import decode_attachments
from .models import BreakerState, HeldMessage

logger = logging.getLogger(__name__)


def _report_closed(how):
    try:
        ping_healthchecks(True, "Breaker closed (%s)" % how)
        notify_maintainer(
            "[publicinformation] Outbound FOI mail breaker closed",
            "The outbound breaker is closed again (%s). Sending has resumed." % how,
        )
    except Exception:
        logger.exception("Breaker close report failed")


@shared_task(name="froide.outbound_breaker.report_state")
def report_state():
    # Do not use BreakerState.get(): it would create the singleton row.
    state = BreakerState.objects.filter(pk=1).first()
    if state is not None and state.tripped:
        held = HeldMessage.objects.count()
        ping_healthchecks(False, "Breaker TRIPPED: %s (held %s)" % (state.reason, held))
        return "tripped"
    ping_healthchecks(True, "Breaker closed")
    return "ok"


def _send_held(held):
    from froide.foirequest.message_handlers import EmailMessageHandler

    message = held.message
    request = message.request
    first = request.foimessage_set.order_by("timestamp", "id").first()
    attachments = decode_attachments(held.attachments_json)
    # run_send recomputes message.timestamp to the real send time
    EmailMessageHandler(message).run_send(attachments=attachments, breaker_release=True)
    if first is not None and first.pk == message.pk and request.law:
        request.due_date = request.law.calculate_due_date(date=timezone.now())
        request.save(update_fields=["due_date"])
    held.delete()


@shared_task(name="froide.outbound_breaker.release_held_messages")
def release_held_messages(batch=None):
    batch = batch or settings.OUTBOUND_BREAKER_RELEASE_PER_MINUTE
    ids = list(
        HeldMessage.objects.order_by("held_at", "id").values_list("pk", flat=True)[
            :batch
        ]
    )
    for pk in ids:
        held = (
            HeldMessage.objects.select_related("message__request").filter(pk=pk).first()
        )
        if held is None:
            continue
        try:
            _send_held(held)
        except Exception:
            logger.exception("Releasing held message %s failed; will retry", pk)
    if HeldMessage.objects.exists():
        release_held_messages.apply_async(args=[batch], countdown=60)
    else:
        state = BreakerState.get()
        state.tripped = False
        state.reason = ""
        state.save()
        _report_closed("released")


@shared_task(name="froide.outbound_breaker.discard_and_ban")
def discard_and_ban():
    from froide.foirequest.utils import depublish_requests

    with transaction.atomic():
        helds = list(HeldMessage.objects.select_related("message__sender_user"))
        users = {
            h.message.sender_user for h in helds if h.message.sender_user is not None
        }
        for h in helds:
            msg = h.message
            h.delete()
            msg.delete()
        for user in users:
            if user.is_staff or user.is_superuser:
                continue
            user.deactivate_and_block()
            depublish_requests(user)
        state = BreakerState.get()
        state.tripped = False
        state.reason = ""
        state.save()
    _report_closed("discarded")
