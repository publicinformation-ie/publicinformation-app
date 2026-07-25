import http.client
import json
import threading
import time
from dataclasses import replace
from http.server import HTTPServer
from unittest import mock

import pytest
from practice_responder import storage
from practice_responder.app import (
    _ticker_loop,
    handle_inbound,
    make_handler,
    run_ticker_once,
)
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


@pytest.fixture
def running_server(conn, config):
    """A real HTTPServer bound to an ephemeral port, driving the actual
    do_GET/do_POST handler methods over a socket (not handle_inbound
    directly)."""
    mailer = FakeMailer()
    httpd = HTTPServer(("127.0.0.1", 0), make_handler(conn, config, mailer))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd, mailer
    finally:
        httpd.shutdown()
        thread.join(timeout=2)
        httpd.server_close()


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


# --- HTTP layer: exercised through the real do_GET/do_POST handler methods,
# not by calling handle_inbound()/run_ticker_once() directly.


def test_do_get_healthz_returns_pending_and_overdue_counts(running_server):
    httpd, _mailer = running_server
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/healthz")
        response = connection.getresponse()
        body = json.loads(response.read())
        assert response.status == 200
        assert body["status"] == "ok"
        assert "pending" in body
        assert "overdue" in body
    finally:
        connection.close()


def test_do_get_unknown_path_returns_404(running_server):
    httpd, _mailer = running_server
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/nope")
        response = connection.getresponse()
        response.read()
        assert response.status == 404
    finally:
        connection.close()


def test_do_post_inbound_round_trips_through_the_real_http_handler(running_server):
    httpd, mailer = running_server
    port = httpd.server_address[1]
    body = json.dumps(payload()).encode("utf-8")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(
            "POST",
            "/inbound?token=s3cret",
            body=body,
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        response_body = json.loads(response.read())
        assert response.status == 200
        assert response_body["status"] == "ok"
        assert len(mailer.sent) == 1
        assert mailer.sent[0]["To"] == "abc123@in.publicinformation.ie"
    finally:
        connection.close()


def test_do_post_oversized_payload_returns_413(running_server):
    httpd, mailer = running_server
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.putrequest("POST", "/inbound?token=s3cret")
        connection.putheader("Content-Length", str(26 * 1024 * 1024))
        connection.endheaders()
        response = connection.getresponse()
        response.read()
        assert response.status == 413
        assert mailer.sent == []
    finally:
        connection.close()


def test_do_post_invalid_json_returns_400(running_server):
    httpd, mailer = running_server
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("POST", "/inbound?token=s3cret", body=b"{not json")
        response = connection.getresponse()
        response.read()
        assert response.status == 400
        assert mailer.sent == []
    finally:
        connection.close()


def test_do_post_malformed_content_length_returns_400(running_server):
    httpd, mailer = running_server
    port = httpd.server_address[1]
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.putrequest("POST", "/inbound?token=s3cret")
        connection.putheader("Content-Length", "not-a-number")
        connection.endheaders()
        response = connection.getresponse()
        response.read()
        assert response.status == 400
        assert mailer.sent == []
    finally:
        connection.close()


def test_ticker_loop_survives_an_exception_and_keeps_running(conn, config):
    fast_config = replace(config, tick_seconds=0)
    calls = []

    def flaky_run_ticker_once(*, conn, config, mailer, now):
        calls.append(now)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return 0

    stop_event = threading.Event()
    with mock.patch(
        "practice_responder.app.run_ticker_once", side_effect=flaky_run_ticker_once
    ):
        thread = threading.Thread(
            target=_ticker_loop,
            args=(conn, fast_config, FakeMailer(), stop_event),
            daemon=True,
        )
        thread.start()
        deadline = time.monotonic() + 2
        while len(calls) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        stop_event.set()
        thread.join(timeout=2)

    assert not thread.is_alive()
    assert len(calls) >= 2
