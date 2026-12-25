import json
from contextlib import contextmanager
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import override_settings

import pytest

from froide import settings as froide_settings
from froide.foirequest.models import FoiRequest
from froide.foirequest.tests.factories import FoiRequestFactory

from ..client import IngestGatewayClient, SearchGatewayIngestError
from ..documents import document_id
from ..sync import SyncError, sync_requests
from ..tasks import sync_search_gateway

ingest_configured = override_settings(
    SEARCH_GATEWAY_URL="http://gateway.test",
    SEARCH_GATEWAY_INGEST_KEY="ingest-secret",
)


class FakeSyncClient:
    def __init__(self):
        self.started = 0
        self.aborted = 0
        self.upserts = []
        self.commits = 0
        self.deletes = []
        self.statuses = []
        self.status_errors = []
        self.start_error = None
        self.commit_error = None
        self.upsert_error = None

    def start_rebuild(self):
        self.started += 1
        if self.start_error:
            raise self.start_error
        return {"session_started": "now"}

    def upsert(self, documents, target="live"):
        self.upserts.append((list(documents), target))
        if self.upsert_error:
            raise self.upsert_error
        return {"accepted": len(documents), "truncated": 0, "errors": []}

    def commit_rebuild(self):
        self.commits += 1
        if self.commit_error:
            raise self.commit_error
        return {"state": "committing"}

    def abort_rebuild(self):
        self.aborted += 1

    def rebuild_status(self):
        if self.status_errors:
            raise self.status_errors.pop(0)
        return self.statuses.pop(0)

    def delete(self, doc_id):
        self.deletes.append(doc_id)


def no_sleep(seconds):
    pass


@pytest.mark.django_db
def test_sync_success_sends_batches_and_commits():
    req1 = FoiRequestFactory(title="First")
    req2 = FoiRequestFactory(title="Second")
    client = FakeSyncClient()
    client.statuses = [
        {"state": "committing"},
        {"state": "none", "last": {"outcome": "committed", "documents": 2}},
    ]

    result = sync_requests(
        client=client,
        sleep=no_sleep,
        clock=lambda: 0.0,
        poll_interval=0,
        poll_timeout=100,
    )

    assert result == {"outcome": "committed", "documents": 2}
    assert client.started == 1
    assert client.aborted == 0
    assert client.commits == 1
    assert len(client.upserts) == 1
    documents, target = client.upserts[0]
    assert target == "next"
    assert {d["id"] for d in documents} == {
        document_id(req1.pk),
        document_id(req2.pk),
    }


@pytest.mark.django_db
def test_sync_splits_batches(monkeypatch):
    for _ in range(3):
        FoiRequestFactory()
    monkeypatch.setattr("froide.search_gateway.sync.BATCH_SIZE", 2)
    client = FakeSyncClient()
    client.statuses = [{"state": "none", "last": {"outcome": "committed"}}]

    sync_requests(client=client, sleep=no_sleep, clock=lambda: 0.0)

    assert [len(docs) for docs, _ in client.upserts] == [2, 1]
    assert all(target == "next" for _, target in client.upserts)


@pytest.mark.django_db
def test_sync_aborts_on_rejected_record():
    FoiRequestFactory()
    client = FakeSyncClient()
    client.upsert_error = SearchGatewayIngestError(
        "rejected", errors=[{"id": "app-requests:1", "error": "bad"}]
    )

    with pytest.raises(SearchGatewayIngestError):
        sync_requests(client=client, sleep=no_sleep, clock=lambda: 0.0)

    assert client.aborted == 1
    assert client.commits == 0


@pytest.mark.django_db
def test_sync_does_not_abort_on_409_start():
    FoiRequestFactory()
    client = FakeSyncClient()
    client.start_error = SearchGatewayIngestError(
        "conflict", status_code=409, detail="a rebuild session is already open"
    )

    with pytest.raises(SyncError):
        sync_requests(client=client, sleep=no_sleep, clock=lambda: 0.0)

    assert client.started == 1
    assert client.aborted == 0
    assert client.upserts == []


@pytest.mark.django_db
def test_sync_commit_409_already_running_polls_for_success():
    FoiRequestFactory()
    client = FakeSyncClient()
    client.commit_error = SearchGatewayIngestError(
        "conflict", status_code=409, detail="a commit is already running"
    )
    client.statuses = [
        {"state": "none", "last": {"outcome": "committed", "documents": 1}}
    ]

    result = sync_requests(
        client=client, sleep=no_sleep, clock=lambda: 0.0, poll_timeout=100
    )

    assert result["outcome"] == "committed"
    assert client.aborted == 0


@pytest.mark.django_db
def test_sync_failed_commit_raises_without_abort():
    FoiRequestFactory()
    client = FakeSyncClient()
    client.statuses = [
        {"state": "none", "last": {"outcome": "failed", "error": "engine"}}
    ]

    with pytest.raises(SyncError):
        sync_requests(
            client=client, sleep=no_sleep, clock=lambda: 0.0, poll_timeout=100
        )

    assert client.aborted == 0


@pytest.mark.django_db
def test_sync_keeps_polling_after_503():
    FoiRequestFactory()
    client = FakeSyncClient()
    client.status_errors = [SearchGatewayIngestError("down", status_code=503)]
    client.statuses = [
        {"state": "none", "last": {"outcome": "committed", "documents": 1}}
    ]

    result = sync_requests(
        client=client, sleep=no_sleep, clock=lambda: 0.0, poll_timeout=100
    )

    assert result["outcome"] == "committed"
    assert client.aborted == 0


@pytest.mark.django_db
def test_sync_no_listable_requests_deletes_existing_records():
    private = FoiRequestFactory(visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER)
    client = FakeSyncClient()

    result = sync_requests(client=client, sleep=no_sleep, clock=lambda: 0.0)

    assert result == {"outcome": "empty", "documents": 0, "deleted": 1}
    assert client.deletes == [document_id(private.pk)]
    assert client.started == 0


@pytest.mark.django_db
@ingest_configured
def test_management_command_runs_sync(monkeypatch):
    @contextmanager
    def unlocked():
        yield True

    monkeypatch.setattr(
        "froide.search_gateway.management.commands.sync_search_gateway.search_gateway_lock",
        unlocked,
    )
    monkeypatch.setattr(
        "froide.search_gateway.management.commands.sync_search_gateway.sync_requests",
        lambda: {"outcome": "committed", "documents": 3},
    )
    out = StringIO()

    call_command("sync_search_gateway", stdout=out)

    assert "Committed 3 documents." in out.getvalue()


@pytest.mark.django_db
@override_settings(SEARCH_GATEWAY_URL="", SEARCH_GATEWAY_INGEST_KEY="")
def test_management_command_refuses_without_settings():
    with pytest.raises(CommandError):
        call_command("sync_search_gateway")


@pytest.mark.django_db
@ingest_configured
def test_sync_task_retries_when_lock_is_held(monkeypatch):
    @contextmanager
    def locked():
        yield False

    monkeypatch.setattr("froide.search_gateway.tasks.search_gateway_lock", locked)
    with mock.patch.object(
        sync_search_gateway, "retry", side_effect=RuntimeError("retry")
    ) as retry:
        with pytest.raises(RuntimeError):
            sync_search_gateway.apply()
    assert retry.called


def forbid(*args, **kwargs):
    raise AssertionError("a dry run must not do this")


def run_dry_run(monkeypatch):
    """Run the command with the gateway and the lock made unusable."""
    monkeypatch.setattr(IngestGatewayClient, "__init__", forbid)
    monkeypatch.setattr("requests.request", forbid)
    monkeypatch.setattr(
        "froide.search_gateway.management.commands.sync_search_gateway.search_gateway_lock",
        forbid,
    )
    out, err = StringIO(), StringIO()
    call_command("sync_search_gateway", "--dry-run", stdout=out, stderr=err)
    return json.loads(out.getvalue()), out.getvalue(), err.getvalue()


unconfigured = override_settings(
    SEARCH_GATEWAY_URL="",
    SEARCH_GATEWAY_READ_KEY="",
    SEARCH_GATEWAY_INGEST_KEY="",
)


@pytest.mark.django_db
@unconfigured
def test_dry_run_prints_the_records_a_sync_sends(monkeypatch):
    FoiRequestFactory(title="Uisce Éireann")
    FoiRequestFactory(title="Second")
    FoiRequestFactory(visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER)
    client = FakeSyncClient()
    client.statuses = [{"state": "none", "last": {"outcome": "committed"}}]
    sync_requests(client=client, sleep=no_sleep, clock=lambda: 0.0)

    printed, raw, err = run_dry_run(monkeypatch)

    assert printed == client.upserts[0][0]
    assert len(printed) == 2
    assert "Uisce Éireann" in raw
    assert raw.startswith("[\n  {\n")
    assert "2 records" in err


@pytest.mark.django_db
@unconfigured
def test_dry_run_with_nothing_listable_prints_empty_array(monkeypatch):
    FoiRequestFactory(visibility=FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER)

    printed, _, err = run_dry_run(monkeypatch)

    assert printed == []
    assert "0 records" in err


@pytest.mark.django_db
@ingest_configured
def test_dry_run_writes_nothing(monkeypatch, django_capture_on_commit_callbacks):
    req = FoiRequestFactory(description="Plain description")
    FoiRequest.objects.filter(pk=req.pk).update(description_redacted="")

    with django_capture_on_commit_callbacks() as callbacks:
        printed, _, _ = run_dry_run(monkeypatch)

    assert "Plain description" in printed[0]["text"]
    assert FoiRequest.objects.get(pk=req.pk).description_redacted == ""
    assert callbacks == []


def test_production_schedules_nightly_sync_away_from_website_rebuild():
    schedule = froide_settings.Production.CELERY_BEAT_SCHEDULE
    entry = schedule["sync-search-gateway"]
    assert entry["task"] == "froide.search_gateway.tasks.sync_search_gateway"
    assert entry["schedule"].hour == {1}
    assert entry["schedule"].minute == {30}
    assert 3 not in entry["schedule"].hour
