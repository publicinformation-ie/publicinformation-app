import pytest
from practice_responder import storage
from practice_responder.app import handle_inbound, run_ticker_once
from practice_responder.config import load_config


@pytest.fixture
def documents_dir(tmp_path):
    directory = tmp_path / "documents"
    directory.mkdir()
    for name in (
        "decision-letter.pdf",
        "schedule-of-records.pdf",
        "redacted-record.pdf",
    ):
        (directory / name).write_bytes(b"%PDF-1.4 fake")
    return str(directory)


@pytest.fixture
def config(tmp_path, documents_dir):
    return load_config(
        {
            "WEBHOOK_TOKEN": "s3cret",
            "PRACTICE_ADDRESS": "practice@publicinformation.ie",
            "REPLY_DOMAIN": "in.publicinformation.ie",
            "DECISION_DELAY_SECONDS": "180",
            "HOURLY_SEND_LIMIT": "5",
            "DB_PATH": str(tmp_path / "queue.sqlite3"),
            "DOCUMENTS_DIR": documents_dir,
        }
    )


@pytest.fixture
def conn(config):
    connection = storage.connect(config.db_path)
    yield connection
    connection.close()


class FakeMailer:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def __call__(self, message, *, config):
        if self.fail:
            raise RuntimeError("SMTP 550 rejected")
        self.sent.append(message)


def payload(sender="abc123@in.publicinformation.ie", message_id="<m-1@x>"):
    return {
        "message": {
            "subject": "Records about the fictional canal",
            "sender": {"email": sender},
            "recipient": {"email": "practice@publicinformation.ie"},
            "content": {"text": "Please send me all records."},
        },
        "envelope": {"messageId": message_id},
    }


def test_bad_token_is_rejected_and_sends_nothing(conn, config):
    mailer = FakeMailer()
    status, _body = handle_inbound(
        payload(),
        token="wrong",
        conn=conn,
        config=config,
        mailer=mailer,
        now=1000.0,
    )
    assert status == 401
    assert mailer.sent == []
    assert storage.pending_count(conn) == 0


def test_verification_handshake_is_echoed_without_sending(conn, config):
    mailer = FakeMailer()
    status, body = handle_inbound(
        {"type": "webhook_verification", "verification_token": "vt-1"},
        token="s3cret",
        conn=conn,
        config=config,
        mailer=mailer,
        now=1000.0,
    )
    assert status == 200
    assert body["verification_token"] == "vt-1"
    assert mailer.sent == []


def test_sender_outside_the_reply_domain_is_rejected(conn, config):
    # The load-bearing guard, exercised end to end.
    mailer = FakeMailer()
    status, _body = handle_inbound(
        payload(sender="victim@gmail.com"),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=mailer,
        now=1000.0,
    )
    assert status == 403
    assert mailer.sent == []
    assert storage.pending_count(conn) == 0


def test_wrong_recipient_is_rejected(conn, config):
    mailer = FakeMailer()
    body = payload()
    body["message"]["recipient"]["email"] = "foi@in.publicinformation.ie"
    status, _body = handle_inbound(
        body,
        token="s3cret",
        conn=conn,
        config=config,
        mailer=mailer,
        now=1000.0,
    )
    assert status == 403
    assert mailer.sent == []


def test_valid_payload_sends_the_acknowledgement_and_queues_the_decision(conn, config):
    mailer = FakeMailer()
    status, _body = handle_inbound(
        payload(),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=mailer,
        now=1000.0,
    )
    assert status == 200
    assert len(mailer.sent) == 1
    assert mailer.sent[0]["To"] == "abc123@in.publicinformation.ie"
    assert storage.pending_count(conn) == 1


def test_replayed_webhook_sends_no_second_acknowledgement(conn, config):
    mailer = FakeMailer()
    for _ in range(2):
        handle_inbound(
            payload(),
            token="s3cret",
            conn=conn,
            config=config,
            mailer=mailer,
            now=1000.0,
        )
    assert len(mailer.sent) == 1
    assert storage.pending_count(conn) == 1


def test_hourly_ceiling_stops_sending(conn, config):
    mailer = FakeMailer()
    for i in range(7):
        handle_inbound(
            payload(message_id=f"<m-{i}@x>"),
            token="s3cret",
            conn=conn,
            config=config,
            mailer=mailer,
            now=1000.0,
        )
    # HOURLY_SEND_LIMIT is 5 in this config.
    assert len(mailer.sent) == 5


def test_ticker_sends_nothing_before_send_after(conn, config):
    handle_inbound(
        payload(),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=FakeMailer(),
        now=1000.0,
    )
    mailer = FakeMailer()
    assert run_ticker_once(conn=conn, config=config, mailer=mailer, now=1100.0) == 0
    assert mailer.sent == []


def test_ticker_sends_the_decision_once_due(conn, config):
    handle_inbound(
        payload(),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=FakeMailer(),
        now=1000.0,
    )
    mailer = FakeMailer()
    assert run_ticker_once(conn=conn, config=config, mailer=mailer, now=1181.0) == 1
    assert len(mailer.sent) == 1
    assert len(list(mailer.sent[0].iter_attachments())) == 3
    assert storage.pending_count(conn) == 0


def test_ticker_does_not_resend_a_sent_decision(conn, config):
    handle_inbound(
        payload(),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=FakeMailer(),
        now=1000.0,
    )
    mailer = FakeMailer()
    run_ticker_once(conn=conn, config=config, mailer=mailer, now=1181.0)
    run_ticker_once(conn=conn, config=config, mailer=mailer, now=1300.0)
    assert len(mailer.sent) == 1


def test_ticker_records_a_failure_without_losing_the_row(conn, config):
    handle_inbound(
        payload(),
        token="s3cret",
        conn=conn,
        config=config,
        mailer=FakeMailer(),
        now=1000.0,
    )
    run_ticker_once(conn=conn, config=config, mailer=FakeMailer(fail=True), now=1181.0)
    row = conn.execute("SELECT status, last_error FROM queued_reply").fetchone()
    assert row["status"] == "failed"
    assert "550" in row["last_error"]
