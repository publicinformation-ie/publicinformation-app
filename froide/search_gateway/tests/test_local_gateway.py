import contextlib
import os
import time
import uuid

from django.test import override_settings

import pytest

from froide.foirequest.models import FoiRequest
from froide.foirequest.tests.factories import FoiMessageFactory, FoiRequestFactory

from ..client import IngestGatewayClient, SearchGatewayClient
from ..documents import document_id
from ..sync import sync_requests
from ..tasks import update_request_index

LOCAL_URL = os.environ.get("SEARCH_GATEWAY_LOCAL_URL")
LOCAL_READ_KEY = os.environ.get("SEARCH_GATEWAY_LOCAL_READ_KEY")
LOCAL_INGEST_KEY = os.environ.get("SEARCH_GATEWAY_LOCAL_INGEST_KEY")


def wait_until(predicate, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


@pytest.mark.skipif(
    not (LOCAL_URL and LOCAL_READ_KEY and LOCAL_INGEST_KEY),
    reason="set SEARCH_GATEWAY_LOCAL_URL/READ_KEY/INGEST_KEY to run",
)
@pytest.mark.django_db(transaction=True)
def test_local_gateway_update_and_replacement_round_trip():
    with override_settings(
        SITE_URL="https://foi.local",
        SEARCH_GATEWAY_URL=LOCAL_URL,
        SEARCH_GATEWAY_READ_KEY=LOCAL_READ_KEY,
        SEARCH_GATEWAY_INGEST_KEY=LOCAL_INGEST_KEY,
        CELERY_TASK_ALWAYS_EAGER=False,
    ):
        word = "firstword" + uuid.uuid4().hex[:12]
        reply_word = "replyword" + uuid.uuid4().hex[:12]
        req = FoiRequestFactory(title="Local gateway %s" % word)
        FoiMessageFactory(
            request=req,
            is_response=False,
            subject_redacted="Initial message",
            plaintext_redacted="Contains %s in the body" % word,
            content_hidden=False,
        )
        ingest = IngestGatewayClient()
        search = SearchGatewayClient()
        try:
            sync_requests(
                client=ingest,
                sleep=lambda seconds: time.sleep(0.05),
                poll_interval=0,
                poll_timeout=60,
            )
            assert wait_until(lambda: req.pk in search.search(word).ids)

            FoiMessageFactory(
                request=req,
                subject_redacted="A reply",
                plaintext_redacted="The reply mentions %s" % reply_word,
            )
            update_request_index.apply(args=[req.pk])
            assert wait_until(lambda: req.pk in search.search(reply_word).ids)

            req.visibility = FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER
            req.save()
            update_request_index.apply(args=[req.pk])
            assert wait_until(lambda: req.pk not in search.search(reply_word).ids)
            assert req.pk not in search.search(word).ids
        finally:
            with contextlib.suppress(Exception):
                ingest.delete(document_id(req.pk))
