from contextlib import contextmanager
from unittest import mock

from django.test import override_settings

import pytest

from froide.foirequest.models import FoiMessage, FoiRequest
from froide.foirequest.tests.factories import (
    FoiAttachmentFactory,
    FoiMessageFactory,
    FoiRequestFactory,
)

from ..client import SearchGatewayIngestError
from ..documents import document_id
from ..signals import foiattachment_pre_save, foimessage_pre_save
from ..tasks import update_request_index

ingest_configured = override_settings(
    SEARCH_GATEWAY_URL="http://gateway.test",
    SEARCH_GATEWAY_INGEST_KEY="ingest-secret",
)


class FakeIngestClient:
    def __init__(self):
        self.upserts = []
        self.deletes = []
        self.fail = None

    def upsert(self, documents, target="live"):
        if self.fail:
            raise self.fail
        self.upserts.append((documents, target))
        return {"accepted": len(documents), "truncated": 0, "errors": []}

    def delete(self, doc_id):
        self.deletes.append(doc_id)


@pytest.mark.django_db
@ingest_configured
def test_signals_queue_request_message_and_attachment_updates(
    django_capture_on_commit_callbacks,
):
    with mock.patch.object(update_request_index, "delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            req = FoiRequestFactory()
        assert delay.call_args_list[-1] == mock.call(req.pk)
        delay.reset_mock()

        with django_capture_on_commit_callbacks(execute=True):
            message = FoiMessageFactory(request=req)
        assert delay.call_args_list[-1] == mock.call(req.pk)
        delay.reset_mock()

        attachment = FoiAttachmentFactory(belongs_to=message)
        with django_capture_on_commit_callbacks(execute=True):
            attachment.approved = False
            attachment.save()
        assert delay.call_args_list[-1] == mock.call(req.pk)
        delay.reset_mock()

        with django_capture_on_commit_callbacks(execute=True):
            req.title = "Changed"
            req.save()
        assert delay.call_args_list[-1] == mock.call(req.pk)


@pytest.mark.django_db
@override_settings(SEARCH_GATEWAY_URL="", SEARCH_GATEWAY_INGEST_KEY="")
def test_signals_do_nothing_without_ingest_settings(
    django_capture_on_commit_callbacks,
):
    with mock.patch.object(update_request_index, "delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            req = FoiRequestFactory()
        assert not delay.called
        assert req.pk


@pytest.mark.django_db
@ingest_configured
def test_task_upserts_created_request(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory(title="Indexed request")

    result = update_request_index.apply(args=[req.pk])

    assert result.successful()
    assert len(fake.upserts) == 1
    docs, target = fake.upserts[0]
    assert target == "live"
    assert docs[0]["id"] == document_id(req.pk)
    assert docs[0]["title"] == "Indexed request"


@pytest.mark.django_db
@ingest_configured
def test_task_updates_on_new_message(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory()

    FoiMessageFactory(
        request=req,
        plaintext_redacted="fresh reply wording",
        subject_redacted="fresh subject",
    )
    update_request_index.apply(args=[req.pk])

    assert "fresh reply wording" in fake.upserts[0][0][0]["text"]


@pytest.mark.django_db
@ingest_configured
def test_task_removes_request_made_private(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory()
    req.visibility = FoiRequest.VISIBILITY.VISIBLE_TO_REQUESTER
    req.save()

    update_request_index.apply(args=[req.pk])

    assert fake.upserts == []
    assert fake.deletes == [document_id(req.pk)]


@pytest.mark.django_db
@ingest_configured
def test_task_removes_deleted_request(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory()
    req_id = req.pk
    req.delete()

    update_request_index.apply(args=[req_id])

    assert fake.deletes == [document_id(req_id)]


@pytest.mark.django_db
@ingest_configured
def test_task_retries_when_lock_is_held(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory()

    @contextmanager
    def locked():
        yield False

    monkeypatch.setattr("froide.search_gateway.tasks.search_gateway_lock", locked)
    with mock.patch.object(
        update_request_index, "retry", side_effect=RuntimeError("retry")
    ) as retry:
        with pytest.raises(RuntimeError):
            update_request_index.apply(args=[req.pk])
    assert retry.called
    assert fake.upserts == []


@pytest.mark.django_db
@ingest_configured
def test_save_succeeds_when_gateway_is_down(
    monkeypatch, django_capture_on_commit_callbacks
):
    fake = FakeIngestClient()
    fake.fail = SearchGatewayIngestError("down", status_code=503)
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    # Avoid an eager retry loop; the retry call itself is not the subject.
    with mock.patch.object(
        update_request_index, "retry", side_effect=RuntimeError("retry")
    ):
        with django_capture_on_commit_callbacks(execute=True):
            req = FoiRequestFactory(title="Saved despite outage")

    assert req.pk is not None
    assert FoiRequest.objects.filter(pk=req.pk).exists()


@pytest.mark.django_db
@override_settings(SEARCH_GATEWAY_URL="", SEARCH_GATEWAY_INGEST_KEY="")
def test_task_makes_no_calls_when_not_configured(monkeypatch):
    monkeypatch.setattr(
        "froide.search_gateway.tasks.IngestGatewayClient",
        lambda: (_ for _ in ()).throw(AssertionError("should not be built")),
    )
    req = FoiRequestFactory()

    result = update_request_index.apply(args=[req.pk])

    assert result.successful()


class Retried(Exception):
    pass


@contextmanager
def held_lock():
    yield False


def run_until_retry(request_id, **counters):
    """Run the task once; return the arguments of its retry call, if any."""
    with mock.patch.object(update_request_index, "retry", side_effect=Retried) as retry:
        try:
            update_request_index.apply(args=[request_id], kwargs=counters, throw=True)
        except Retried:
            return retry.call_args.kwargs
    return None


@pytest.fixture
def failing_gateway(monkeypatch):
    fake = FakeIngestClient()
    fake.fail = SearchGatewayIngestError(
        "secret-response-detail", status_code=503, detail="secret-response-detail"
    )
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    return fake


@pytest.fixture
def lock_is_held(monkeypatch):
    monkeypatch.setattr("froide.search_gateway.tasks.search_gateway_lock", held_lock)


def test_update_task_has_no_shared_retry_limit():
    assert update_request_index.max_retries is None


@pytest.mark.django_db
@ingest_configured
def test_lock_wait_increments_only_lock_waits(lock_is_held):
    retry = run_until_retry(123, lock_waits=4, failures=7)

    assert retry["args"] == [123]
    assert retry["kwargs"] == {"lock_waits": 5, "failures": 7}
    assert retry["countdown"] == 30


@pytest.mark.django_db
@ingest_configured
def test_gateway_failure_increments_only_failures(failing_gateway):
    req = FoiRequestFactory()

    retry = run_until_retry(req.pk, lock_waits=4, failures=2)

    assert retry["args"] == [req.pk]
    assert retry["kwargs"] == {"lock_waits": 4, "failures": 3}
    assert retry["countdown"] == 120
    assert retry["exc"] is failing_gateway.fail


@pytest.mark.django_db
@ingest_configured
def test_gateway_failure_countdown_is_capped(failing_gateway):
    req = FoiRequestFactory()

    assert run_until_retry(req.pk, failures=4)["countdown"] == 480
    assert run_until_retry(req.pk, failures=5)["countdown"] == 600
    assert run_until_retry(req.pk, failures=44)["countdown"] == 600


@pytest.mark.django_db
@ingest_configured
def test_gateway_retries_span_at_least_six_hours(failing_gateway):
    req = FoiRequestFactory()
    countdowns = []
    failures = 0
    while failures < 100:
        try:
            retry = run_until_retry(req.pk, failures=failures)
        except SearchGatewayIngestError:
            break
        countdowns.append(retry["countdown"])
        failures = retry["kwargs"]["failures"]

    assert len(countdowns) == 45
    assert sum(countdowns) >= 6 * 60 * 60


@pytest.mark.django_db
@ingest_configured
def test_lock_waits_span_at_least_six_hours(lock_is_held):
    last = run_until_retry(123, lock_waits=719)

    assert last["kwargs"]["lock_waits"] == 720
    assert 720 * last["countdown"] >= 6 * 60 * 60


@pytest.mark.django_db
@ingest_configured
def test_task_gives_up_at_failure_limit(failing_gateway, caplog):
    req = FoiRequestFactory(title="secret-title")

    with pytest.raises(SearchGatewayIngestError):
        run_until_retry(req.pk, failures=45)

    ours = [r for r in caplog.records if r.name == "froide.search_gateway.tasks"]
    final = [r.getMessage() for r in ours if r.levelname == "ERROR"]
    assert len(final) == 1
    assert str(req.pk) in final[0]
    assert "SearchGatewayIngestError" in final[0]
    assert not any("secret" in r.getMessage() for r in ours)


@pytest.mark.django_db
@ingest_configured
def test_task_gives_up_at_lock_wait_limit(lock_is_held, caplog):
    assert run_until_retry(987, lock_waits=720) is None

    final = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert len(final) == 1
    assert "987" in final[0]


@pytest.mark.django_db
@ingest_configured
def test_real_eager_retry_passes_request_id_once(monkeypatch):
    fake = FakeIngestClient()
    monkeypatch.setattr("froide.search_gateway.tasks.IngestGatewayClient", lambda: fake)
    req = FoiRequestFactory()
    answers = [False, True]

    @contextmanager
    def busy_once():
        yield answers.pop(0)

    monkeypatch.setattr("froide.search_gateway.tasks.search_gateway_lock", busy_once)

    # Not propagating lets Celery run the real retry eagerly.
    update_request_index.apply(args=[req.pk], throw=False)

    assert answers == []
    assert len(fake.upserts) == 1


@pytest.mark.django_db
@ingest_configured
def test_retry_is_requested_after_lock_is_released(monkeypatch, failing_gateway):
    req = FoiRequestFactory()
    events = []

    @contextmanager
    def lock():
        yield True
        events.append("released")

    def retry(**kwargs):
        events.append("retry")
        return Retried()

    monkeypatch.setattr("froide.search_gateway.tasks.search_gateway_lock", lock)
    with mock.patch.object(update_request_index, "retry", side_effect=retry):
        with pytest.raises(Retried):
            update_request_index.apply(args=[req.pk], throw=True)

    assert events == ["released", "retry"]


def queued_ids(capture, instance, **save_kwargs):
    with mock.patch.object(update_request_index, "delay") as delay:
        with capture(execute=True):
            instance.save(**save_kwargs)
    return {c.args[0] for c in delay.call_args_list}


@pytest.mark.django_db
@ingest_configured
@pytest.mark.parametrize(
    "save_kwargs",
    [{}, {"update_fields": ["request"]}, {"update_fields": ["request_id"]}],
)
def test_moving_a_message_queues_both_requests(
    django_capture_on_commit_callbacks, save_kwargs
):
    old, new = FoiRequestFactory(), FoiRequestFactory()
    message = FoiMessageFactory(request=old)
    message.request = new

    ids = queued_ids(django_capture_on_commit_callbacks, message, **save_kwargs)

    assert ids == {old.pk, new.pk}


@pytest.mark.django_db
@ingest_configured
def test_moving_a_draft_message_queues_both_requests(
    django_capture_on_commit_callbacks,
):
    old, new = FoiRequestFactory(), FoiRequestFactory()
    message = FoiMessageFactory(request=old, is_draft=True)
    message.request = new

    ids = queued_ids(django_capture_on_commit_callbacks, message)

    assert ids == {old.pk, new.pk}


@pytest.mark.django_db
@ingest_configured
def test_ordinary_message_save_queues_only_its_request(
    django_capture_on_commit_callbacks,
):
    old, new = FoiRequestFactory(), FoiRequestFactory()
    message = FoiMessageFactory(request=old)

    assert queued_ids(django_capture_on_commit_callbacks, message) == {old.pk}

    # A change that update_fields does not write is not a move.
    message.request = new
    ids = queued_ids(
        django_capture_on_commit_callbacks, message, update_fields=["subject"]
    )
    assert ids == {new.pk}


@pytest.mark.django_db
@ingest_configured
@pytest.mark.parametrize("save_kwargs", [{}, {"update_fields": ["belongs_to"]}])
def test_moving_an_attachment_queues_both_requests(
    django_capture_on_commit_callbacks, save_kwargs
):
    old, new = FoiRequestFactory(), FoiRequestFactory()
    attachment = FoiAttachmentFactory(belongs_to=FoiMessageFactory(request=old))
    attachment.belongs_to = FoiMessageFactory(request=new)

    ids = queued_ids(django_capture_on_commit_callbacks, attachment, **save_kwargs)

    assert ids == {old.pk, new.pk}


@pytest.mark.django_db
@ingest_configured
def test_ordinary_attachment_save_queues_only_its_request(
    django_capture_on_commit_callbacks,
):
    req = FoiRequestFactory()
    attachment = FoiAttachmentFactory(belongs_to=FoiMessageFactory(request=req))

    assert queued_ids(django_capture_on_commit_callbacks, attachment) == {req.pk}


@pytest.mark.django_db(transaction=True)
@ingest_configured
def test_old_request_is_queued_after_the_move_without_a_transaction():
    with mock.patch.object(update_request_index, "delay"):
        old, new = FoiRequestFactory(), FoiRequestFactory()
        message = FoiMessageFactory(request=old)
    seen = []

    def delay(request_id):
        stored = FoiMessage.with_drafts.get(pk=message.pk).request_id
        seen.append((request_id, stored))

    message.request = new
    with mock.patch.object(update_request_index, "delay", side_effect=delay):
        message.save()

    assert (old.pk, new.pk) in seen
    assert all(stored == new.pk for _, stored in seen)


@pytest.mark.django_db
@override_settings(SEARCH_GATEWAY_URL="", SEARCH_GATEWAY_INGEST_KEY="")
def test_move_check_makes_no_query_without_ingest_settings(django_assert_num_queries):
    message = FoiMessageFactory()
    attachment = FoiAttachmentFactory(belongs_to=message)

    with django_assert_num_queries(0):
        foimessage_pre_save(message)
        foiattachment_pre_save(attachment)
