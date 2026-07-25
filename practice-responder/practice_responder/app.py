"""Wiring: HTTP handler, ticker thread, health endpoint.

Everything with a decision in it lives in guard/storage/compose. This
module only sequences them.
"""

import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import storage
from .compose import build_acknowledgement, build_decision
from .config import load_config
from .guard import is_allowed_reply_target, token_matches
from .mailer import send as smtp_send
from .payload import is_verification, parse_inbound

logger = logging.getLogger("practice_responder")

OVERDUE_GRACE_SECONDS = 600


def handle_inbound(body, *, token, conn, config, mailer, now):
    """Returns (http_status, json_body). Never raises for expected input."""
    if not token_matches(config.webhook_token, token):
        logger.warning("rejected inbound: invalid token")
        return 401, {"status": "unauthorized"}

    if is_verification(body):
        # Mirrors the Django adapter's handshake: emailconnect's free tier
        # cannot confirm the response, so the token is also logged for a
        # human to paste into the dashboard.
        verification_token = (body or {}).get("verification_token")
        logger.warning("verification_token=%r", verification_token)
        return 200, {"verification_token": verification_token}

    mail = parse_inbound(body)
    if mail is None:
        return 200, {"status": "ignored"}

    if mail.recipient != config.practice_address.lower():
        logger.warning("rejected inbound: recipient %r", mail.recipient)
        return 403, {"status": "forbidden"}

    if not is_allowed_reply_target(mail.sender, config.reply_domain):
        # THE guard. Everything upstream of here is authentication; this is
        # what stops a leaked token from becoming backscatter aimed at a
        # third party.
        logger.warning("rejected inbound: sender %r not a reply target", mail.sender)
        return 403, {"status": "forbidden"}

    if storage.sends_in_last_hour(conn, now=now) >= config.hourly_send_limit:
        logger.error("hourly send ceiling reached, dropping inbound")
        return 429, {"status": "rate_limited"}

    # Dedupe BEFORE sending. A retried webhook must produce neither a
    # second acknowledgement nor a second decision, and inserting first
    # makes this one INSERT the single gate for both stages.
    fresh = storage.enqueue_decision(
        conn,
        message_id=mail.message_id,
        reply_to=mail.sender,
        subject=mail.subject,
        send_after=now + config.decision_delay_seconds,
    )
    if not fresh:
        logger.info("duplicate webhook for %r, no reply sent", mail.message_id)
        return 200, {"status": "duplicate"}

    message = build_acknowledgement(
        mail,
        from_address=config.from_address,
        decision_delay_seconds=config.decision_delay_seconds,
    )
    try:
        mailer(message, config=config)
    except Exception as exc:  # noqa: BLE001 - any failure must be recorded
        logger.exception("acknowledgement send failed")
        return 502, {"status": "send_failed", "error": str(exc)}

    storage.record_send(conn, now=now)
    return 200, {"status": "ok"}


def run_ticker_once(*, conn, config, mailer, now) -> int:
    """Send every decision whose send_after has passed. Returns the count."""
    sent = 0
    for row in storage.due_rows(conn, now=now):
        if storage.sends_in_last_hour(conn, now=now) >= config.hourly_send_limit:
            logger.error("hourly send ceiling reached, leaving rows pending")
            break
        try:
            message = build_decision(
                reply_to=row.reply_to,
                subject=row.subject,
                from_address=config.from_address,
                documents_dir=config.documents_dir,
            )
            mailer(message, config=config)
        except Exception as exc:  # noqa: BLE001
            # Retained, not deleted: a vanished row is the invisible
            # failure this design exists to prevent.
            logger.exception("decision send failed for row %s", row.id)
            storage.mark_failed(conn, row.id, error=str(exc), now=now)
            continue
        storage.mark_sent(conn, row.id, now=now)
        storage.record_send(conn, now=now)
        sent += 1
    return sent


def make_handler(conn, config, mailer):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            logger.info("%s - %s", self.address_string(), fmt % args)

        def _respond(self, status, payload_obj):
            body = json.dumps(payload_obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path != "/healthz":
                self._respond(404, {"status": "not_found"})
                return
            now = time.time()
            self._respond(
                200,
                {
                    "status": "ok",
                    "pending": storage.pending_count(conn),
                    "overdue": storage.overdue_count(
                        conn, now=now, grace_seconds=OVERDUE_GRACE_SECONDS
                    ),
                },
            )

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path != "/inbound":
                self._respond(404, {"status": "not_found"})
                return

            try:
                length = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                self._respond(400, {"status": "bad_request"})
                return
            if length > 25 * 1024 * 1024:
                self._respond(413, {"status": "too_large"})
                return

            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self._respond(400, {"status": "bad_json"})
                return

            # Token in the query string, not a header: emailconnect's free
            # tier cannot attach custom headers to webhook deliveries.
            token = (parse_qs(parsed.query).get("token") or [None])[0]
            status, payload_obj = handle_inbound(
                body,
                token=token,
                conn=conn,
                config=config,
                mailer=mailer,
                now=time.time(),
            )
            self._respond(status, payload_obj)

    return Handler


def _ticker_loop(conn, config, mailer, stop_event):
    while not stop_event.wait(config.tick_seconds):
        try:
            run_ticker_once(conn=conn, config=config, mailer=mailer, now=time.time())
        except Exception:  # noqa: BLE001 - the thread must never die
            logger.exception("ticker iteration failed")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = load_config(os.environ)
    if not config.webhook_token:
        logger.error("WEBHOOK_TOKEN is unset; every request will be rejected")

    conn = storage.connect(config.db_path)
    stop_event = threading.Event()
    ticker = threading.Thread(
        target=_ticker_loop,
        args=(conn, config, smtp_send, stop_event),
        daemon=True,
    )
    ticker.start()

    server = ThreadingHTTPServer(
        (config.listen_host, config.listen_port),
        make_handler(conn, config, smtp_send),
    )
    logger.info("listening on %s:%s", config.listen_host, config.listen_port)
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        server.server_close()
        conn.close()
