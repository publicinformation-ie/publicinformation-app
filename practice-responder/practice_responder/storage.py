"""SQLite-backed reply queue.

The queue exists for exactly one reason: stage 2 (the decision letter) is
sent minutes after stage 1 (the acknowledgement), and the container must
survive a restart in that gap. A row is the durable record of "we owe this
requester a decision letter".
"""

import sqlite3
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS queued_reply (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    -- UNIQUE is the deduplication mechanism: emailconnect retries webhook
    -- deliveries, and a retry must never produce a second reply.
    message_id  TEXT    NOT NULL UNIQUE,
    reply_to    TEXT    NOT NULL,
    subject     TEXT    NOT NULL,
    send_after  REAL    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'pending',
    attempts    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT,
    created_at  REAL,
    updated_at  REAL
);
CREATE INDEX IF NOT EXISTS queued_reply_due
    ON queued_reply (status, send_after);

CREATE TABLE IF NOT EXISTS send_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    sent_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS send_log_sent_at ON send_log (sent_at);
"""


@dataclass(frozen=True)
class QueuedReply:
    id: int
    message_id: str
    reply_to: str
    subject: str
    send_after: float


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # The HTTP handler and the ticker thread both write; WAL keeps a
    # reader from blocking the writer and vice versa.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def enqueue_decision(
    conn, *, message_id: str, reply_to: str, subject: str, send_after: float
) -> bool:
    """Insert a pending decision row. False means "already seen this one"."""
    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO queued_reply
            (message_id, reply_to, subject, send_after, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (message_id, reply_to, subject, send_after, send_after, send_after),
    )
    conn.commit()
    return cursor.rowcount == 1


def due_rows(conn, *, now: float) -> list[QueuedReply]:
    """Pending rows whose send_after has arrived (inclusive)."""
    rows = conn.execute(
        """
        SELECT id, message_id, reply_to, subject, send_after
        FROM queued_reply
        WHERE status = 'pending' AND send_after <= ?
        ORDER BY send_after
        """,
        (now,),
    ).fetchall()
    return [
        QueuedReply(
            id=row["id"],
            message_id=row["message_id"],
            reply_to=row["reply_to"],
            subject=row["subject"],
            send_after=row["send_after"],
        )
        for row in rows
    ]


def mark_sent(conn, row_id: int, *, now: float) -> None:
    conn.execute(
        """
        UPDATE queued_reply
        SET status = 'sent', attempts = attempts + 1, updated_at = ?
        WHERE id = ?
        """,
        (now, row_id),
    )
    conn.commit()


def mark_failed(conn, row_id: int, *, error: str, now: float) -> None:
    """Retain the row and the error.

    Never DELETE here. A vanished row is an invisible failure, and the
    invisible failure - acknowledgement lands, decision never does - is
    the specific thing this whole design is built to make loud.
    """
    conn.execute(
        """
        UPDATE queued_reply
        SET status = 'failed', attempts = attempts + 1,
            last_error = ?, updated_at = ?
        WHERE id = ?
        """,
        (error, now, row_id),
    )
    conn.commit()


def record_send(conn, *, now: float) -> None:
    conn.execute("INSERT INTO send_log (sent_at) VALUES (?)", (now,))
    conn.commit()


def sends_in_last_hour(conn, *, now: float) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM send_log WHERE sent_at > ?", (now - 3600,)
    ).fetchone()
    return row["n"]


def pending_count(conn) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM queued_reply WHERE status = 'pending'"
    ).fetchone()
    return row["n"]


def overdue_count(conn, *, now: float, grace_seconds: int) -> int:
    """Pending rows whose send_after passed more than grace_seconds ago."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS n FROM queued_reply
        WHERE status = 'pending' AND send_after < ?
        """,
        (now - grace_seconds,),
    ).fetchone()
    return row["n"]
