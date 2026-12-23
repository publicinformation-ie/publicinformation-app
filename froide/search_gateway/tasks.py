import logging
from contextlib import contextmanager

from django.db import connection, transaction

from celery import shared_task

from froide.foirequest.models import FoiRequest

from .client import (
    IngestGatewayClient,
    SearchGatewayIngestError,
    is_ingest_configured,
)
from .documents import build_document, document_id
from .sync import SyncError, sync_requests

logger = logging.getLogger(__name__)

# One shared producer lock for updates and full rebuilds in this scope.
SEARCH_GATEWAY_LOCK_KEY = 2026122201

# Retry limits for single-request updates. Each cause has its own counter, so
# waiting for a rebuild does not use up the retries for a gateway outage.
LOCK_WAIT_COUNTDOWN = 30
MAX_LOCK_WAITS = 720  # 6 hours
MAX_FAILURE_COUNTDOWN = 600  # updates resume soon after the gateway recovers
MAX_FAILURES = 45  # more than 6 hours in total


@contextmanager
def search_gateway_lock():
    """Try the cross-process advisory lock; yield whether it was acquired."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [SEARCH_GATEWAY_LOCK_KEY])
        acquired = bool(cursor.fetchone()[0])
    if not acquired:
        yield False
        return
    try:
        yield True
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [SEARCH_GATEWAY_LOCK_KEY])


def sync_request_to_index(request_id, client=None):
    """Make the gateway's record for one request match the current database."""
    client = client or IngestGatewayClient()
    request = FoiRequest.objects.filter(pk=request_id).first()
    document = build_document(request) if request is not None else None
    if document is None:
        client.delete(document_id(request_id))
    else:
        client.upsert([document])


def queue_request_index_update(request_id):
    if request_id is None or not is_ingest_configured():
        return

    def enqueue():
        update_request_index.delay(request_id)

    transaction.on_commit(enqueue, robust=True)


@shared_task(
    bind=True,
    max_retries=None,
    name="froide.search_gateway.tasks.update_request_index",
)
def update_request_index(self, request_id, lock_waits=0, failures=0):
    if not is_ingest_configured():
        return
    error = None
    with search_gateway_lock() as acquired:
        if acquired:
            try:
                sync_request_to_index(request_id)
                return
            except SearchGatewayIngestError as exc:
                logger.warning(
                    "search gateway update failed: %s", exc.__class__.__name__
                )
                error = exc

    # Retry outside the lock: eager mode runs the retry immediately.
    if error is None:
        if lock_waits >= MAX_LOCK_WAITS:
            logger.error(
                "search gateway update abandoned for request %s: lock still held",
                request_id,
            )
            return
        countdown = LOCK_WAIT_COUNTDOWN
        lock_waits += 1
    else:
        if failures >= MAX_FAILURES:
            logger.error(
                "search gateway update abandoned for request %s: %s",
                request_id,
                error.__class__.__name__,
            )
            raise error
        countdown = min(30 * (2**failures), MAX_FAILURE_COUNTDOWN)
        failures += 1
    # args and kwargs are both given so that request_id is passed exactly once.
    raise self.retry(
        args=[request_id],
        kwargs={"lock_waits": lock_waits, "failures": failures},
        exc=error,
        countdown=countdown,
    ) from error


@shared_task(
    bind=True,
    max_retries=5,
    name="froide.search_gateway.tasks.sync_search_gateway",
)
def sync_search_gateway(self):
    if not is_ingest_configured():
        return {"outcome": "not configured"}
    with search_gateway_lock() as acquired:
        if not acquired:
            raise self.retry(countdown=60)
        try:
            return sync_requests()
        except SearchGatewayIngestError as exc:
            logger.warning("search gateway sync failed: %s", exc.__class__.__name__)
            raise self.retry(
                exc=exc, countdown=min(60 * (2**self.request.retries), 3600)
            ) from exc
        except SyncError:
            logger.error("search gateway sync failed")
            raise
