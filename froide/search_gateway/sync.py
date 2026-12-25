"""Full replacement of the app-requests scope with the current listable set."""

import logging
import time

from froide.foirequest.models import FoiRequest
from froide.foirequest.querysets import listable_requests

from .client import (
    IngestGatewayClient,
    SearchGatewayError,
    SearchGatewayIngestError,
)
from .documents import build_document, document_id

logger = logging.getLogger(__name__)

BATCH_SIZE = 1000
POLL_INTERVAL = 5
POLL_TIMEOUT = 25 * 60


class SyncError(Exception):
    """A full replacement did not complete successfully."""


def _abort(client):
    try:
        client.abort_rebuild()
    except SearchGatewayError:
        logger.warning("search gateway rebuild abort failed")


def _wait_for_commit(client, sleep, clock, poll_interval, poll_timeout):
    deadline = clock() + poll_timeout
    while True:
        try:
            status = client.rebuild_status()
        except SearchGatewayIngestError as exc:
            logger.warning(
                "search gateway rebuild poll failed: %s",
                exc.__class__.__name__,
            )
            if clock() >= deadline:
                raise SyncError("timed out waiting for rebuild commit") from exc
            sleep(poll_interval)
            continue

        if status.get("state") != "committing":
            last = status.get("last") or {}
            outcome = last.get("outcome")
            if outcome == "committed":
                return last
            logger.error("search gateway rebuild commit did not succeed: %s", outcome)
            raise SyncError("rebuild commit failed: %s" % outcome)

        if clock() >= deadline:
            logger.error("search gateway rebuild commit timed out")
            raise SyncError("rebuild commit timed out")
        sleep(poll_interval)


def collect_documents():
    """Return the documents a full replacement sends.

    None means there are no listable requests at all, which a sync handles
    differently from an ordinary replacement.
    """
    requests_list = list(listable_requests().select_related("public_body", "user"))
    if not requests_list:
        return None
    documents = []
    for request in requests_list:
        document = build_document(request)
        if document is not None:
            documents.append(document)
    return documents


def sync_requests(
    client=None,
    sleep=time.sleep,
    clock=time.monotonic,
    poll_interval=POLL_INTERVAL,
    poll_timeout=POLL_TIMEOUT,
):
    """Replace the scope with every listable request.

    With no listable requests the gateway refuses an empty replacement, so
    delete the record of every request still in the database one by one.
    """
    client = client or IngestGatewayClient()
    documents = collect_documents()
    if documents is None:
        deleted = 0
        for pk in FoiRequest.objects.values_list("pk", flat=True).iterator():
            client.delete(document_id(pk))
            deleted += 1
        logger.info(
            "search gateway sync: no listable requests; removed %d records",
            deleted,
        )
        return {"outcome": "empty", "documents": 0, "deleted": deleted}

    if not documents:
        # Defensive: should match the listable set, but never send an empty
        # rebuild to the gateway.
        raise SyncError("no documents to send")

    try:
        client.start_rebuild()
    except SearchGatewayIngestError as exc:
        if exc.status_code == 409:
            logger.error(
                "search gateway rebuild not started: a session is already open"
            )
            raise SyncError("a rebuild session is already open") from exc
        raise

    commit_started = False
    try:
        for start in range(0, len(documents), BATCH_SIZE):
            client.upsert(documents[start : start + BATCH_SIZE], target="next")
        try:
            client.commit_rebuild()
            commit_started = True
        except SearchGatewayIngestError as exc:
            if exc.status_code == 409 and "already running" in (exc.detail or ""):
                commit_started = True
            else:
                raise
    except Exception:
        if not commit_started:
            _abort(client)
        raise

    last = _wait_for_commit(client, sleep, clock, poll_interval, poll_timeout)
    logger.info(
        "search gateway sync: committed %s documents",
        last.get("documents", len(documents)),
    )
    return {
        "outcome": "committed",
        "documents": last.get("documents", len(documents)),
    }
