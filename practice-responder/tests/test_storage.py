import pytest
from practice_responder import storage


@pytest.fixture
def conn(tmp_path):
    connection = storage.connect(str(tmp_path / "test.sqlite3"))
    yield connection
    connection.close()


def _enqueue(conn, message_id="mid-1", send_after=100.0):
    return storage.enqueue_decision(
        conn,
        message_id=message_id,
        reply_to="abc@in.publicinformation.ie",
        subject="Re: Records about the fictional canal",
        send_after=send_after,
    )


def test_enqueue_returns_true_for_a_new_message(conn):
    assert _enqueue(conn) is True
    assert storage.pending_count(conn) == 1


def test_replayed_webhook_is_deduplicated(conn):
    assert _enqueue(conn, message_id="mid-1") is True
    assert _enqueue(conn, message_id="mid-1") is False
    assert storage.pending_count(conn) == 1


def test_different_messages_both_enqueue(conn):
    _enqueue(conn, message_id="mid-1")
    _enqueue(conn, message_id="mid-2")
    assert storage.pending_count(conn) == 2


def test_due_rows_excludes_rows_before_send_after(conn):
    _enqueue(conn, send_after=100.0)
    assert storage.due_rows(conn, now=99.9) == []


def test_due_rows_includes_a_row_exactly_at_send_after(conn):
    _enqueue(conn, send_after=100.0)
    rows = storage.due_rows(conn, now=100.0)
    assert len(rows) == 1
    assert rows[0].reply_to == "abc@in.publicinformation.ie"


def test_due_rows_includes_a_row_after_send_after(conn):
    _enqueue(conn, send_after=100.0)
    assert len(storage.due_rows(conn, now=1000.0)) == 1


def test_a_sent_row_is_no_longer_due(conn):
    _enqueue(conn, send_after=100.0)
    row = storage.due_rows(conn, now=200.0)[0]
    storage.mark_sent(conn, row.id, now=200.0)
    assert storage.due_rows(conn, now=300.0) == []
    assert storage.pending_count(conn) == 0


def test_a_failed_row_is_retained_with_its_error(conn):
    # Failures must be inspectable, never silently deleted - a vanished
    # row is exactly the invisible failure mode this design guards against.
    _enqueue(conn, send_after=100.0)
    row = storage.due_rows(conn, now=200.0)[0]
    storage.mark_failed(conn, row.id, error="SMTP 550 rejected", now=200.0)

    stored = conn.execute(
        "SELECT status, last_error FROM queued_reply WHERE id = ?", (row.id,)
    ).fetchone()
    assert stored["status"] == "failed"
    assert "550" in stored["last_error"]


def test_overdue_count_respects_the_grace_period(conn):
    _enqueue(conn, send_after=100.0)
    assert storage.overdue_count(conn, now=500.0, grace_seconds=600) == 0
    assert storage.overdue_count(conn, now=800.0, grace_seconds=600) == 1


def test_send_ceiling_accounting_windows_on_an_hour(conn):
    # Measure the 3601s expiry gap from the *last* recorded send, not the
    # loop's base timestamp - otherwise the last record (2s younger than
    # the base) would still be only 3599s old, i.e. still inside the
    # window, making this assertion wrong regardless of implementation.
    last = 1000.0
    for i in range(3):
        last = 1000.0 + i
        storage.record_send(conn, now=last)
    assert storage.sends_in_last_hour(conn, now=1010.0) == 3
    assert storage.sends_in_last_hour(conn, now=last + 3601) == 0


def test_connect_is_idempotent_on_an_existing_database(tmp_path):
    path = str(tmp_path / "reopen.sqlite3")
    first = storage.connect(path)
    storage.enqueue_decision(
        first,
        message_id="mid-1",
        reply_to="abc@in.publicinformation.ie",
        subject="s",
        send_after=1.0,
    )
    first.close()

    second = storage.connect(path)
    assert storage.pending_count(second) == 1
    second.close()
