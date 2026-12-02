import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from celery import shared_task

from froide.foirequest.models import DeliveryStatus, FoiMessage
from froide.foirequest.signals import record_delivery_status

from .client import TemApiError, TemClient
from .mapping import map_email
from .models import TemDeliveryStatus

logger = logging.getLogger(__name__)

PENDING_STATUSES = (
    DeliveryStatus.Delivery.STATUS_SENDING,
    DeliveryStatus.Delivery.STATUS_DEFERRED,
)


def get_client():
    return TemClient()


def _tracked_queryset():
    return TemDeliveryStatus.objects.filter(
        message__deliverystatus__status__in=PENDING_STATUSES
    ).select_related("message")


def _apply_email(tracking, email):
    """Persist one provider row and record its status when it changed.

    Runs under a row lock on the message so overlapping beat runs cannot both
    create a bounce report.
    """
    outcome = map_email(email)
    now = timezone.now()
    with transaction.atomic():
        message = FoiMessage.objects.select_for_update().get(pk=tracking.message_id)
        delivery_status = DeliveryStatus.objects.filter(message=message).first()
        tracking = TemDeliveryStatus.objects.select_for_update().get(pk=tracking.pk)

        tracking.provider_status = str(email.get("status") or "")[:32]
        tracking.provider_flags = email.get("flags") or []
        tracking.last_checked_at = now
        tracking.save(
            update_fields=[
                "provider_status",
                "provider_flags",
                "last_checked_at",
            ]
        )

        if delivery_status is not None and delivery_status.is_log_status_final():
            return False

        if outcome.status is None:
            return False

        current = delivery_status.status if delivery_status is not None else None
        if outcome.status == current:
            return False

        record_delivery_status(
            message,
            outcome.status,
            outcome.log,
            report_bounce=outcome.report_bounce,
        )
    return True


@shared_task(name="froide.tem_status.tasks.poll_delivery_status")
def poll_delivery_status():
    summary = {"tracked": 0, "updated": 0}

    if not settings.TEM_DELIVERY_TRACKING_ENABLED:
        return summary

    tracked = list(_tracked_queryset())
    summary["tracked"] = len(tracked)
    if not tracked:
        return summary

    try:
        client = get_client()
    except TemApiError:
        logger.exception("TEM delivery poll: client unavailable")
        return summary

    now = timezone.now()
    since = now - timedelta(hours=settings.TEM_DELIVERY_LOOKBACK_HOURS)
    recent = {}
    try:
        for email in client.list_emails(since=since):
            message_id = email.get("message_id")
            if message_id:
                recent[message_id] = email
    except TemApiError:
        logger.exception("TEM delivery poll: recent listing failed")
        return summary

    older = [
        tracking
        for tracking in tracked
        if tracking.provider_message_id not in recent and tracking.created < since
    ]
    older.sort(key=lambda tracking: tracking.last_checked_at or tracking.created)
    for tracking in older[: settings.TEM_DELIVERY_MAX_OLDER_LOOKUPS]:
        try:
            email = client.get_email(tracking.provider_message_id)
        except TemApiError:
            logger.exception("TEM delivery poll: per-id lookup failed")
            continue
        if email is not None:
            recent[tracking.provider_message_id] = email

    for tracking in tracked:
        email = recent.get(tracking.provider_message_id)
        if email is None:
            continue
        try:
            if _apply_email(tracking, email):
                summary["updated"] += 1
        except Exception:
            logger.exception(
                "TEM delivery poll: updating message %s failed",
                tracking.message_id,
            )

    return summary
