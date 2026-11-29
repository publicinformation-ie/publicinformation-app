#!/usr/bin/env python
"""Local SMTP sink for the mail-safe mobile audit. Dev-only.

Listens on 127.0.0.1 (default port 2525, matching scripts/mobile-audit-env.sh),
accepts every command, logs each one to stdout and never relays anything.

Point the FOI mail backend at it to watch the outbound sandbox gate work: a
dropped recipient shows up as a connection with no ``MAIL FROM`` / ``RCPT TO``
(just ``QUIT``), while the server log reads ``Dropped outbound mail to ...``.

Usage:
    python scripts/smtp-sink.py [--port 2525] [--idle-timeout 1800]
"""

import argparse
import socket
import sys


def serve(port, idle_timeout):
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(5)
    sock.settimeout(idle_timeout)
    print(f"smtp-sink listening on 127.0.0.1:{port}", flush=True)
    while True:
        try:
            conn, _ = sock.accept()
        except socket.timeout:
            print("smtp-sink idle timeout, exiting", flush=True)
            return
        with conn:
            handle(conn)


def handle(conn):
    conn.sendall(b"220 smtp-sink\r\n")
    in_data = False
    for raw in conn.makefile("rb"):
        line = raw.decode(errors="replace").rstrip("\r\n")
        if in_data:
            if line == ".":
                in_data = False
                conn.sendall(b"250 ok (discarded)\r\n")
            continue
        print("CMD", line, flush=True)
        cmd = line.split(" ", 1)[0].upper()
        if cmd in ("EHLO", "HELO"):
            conn.sendall(b"250 smtp-sink\r\n")
        elif cmd == "DATA":
            in_data = True
            conn.sendall(b"354 go ahead\r\n")
        elif cmd == "QUIT":
            conn.sendall(b"221 bye\r\n")
            return
        else:
            conn.sendall(b"250 ok\r\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=2525)
    parser.add_argument("--idle-timeout", type=float, default=1800)
    args = parser.parse_args()
    try:
        serve(args.port, args.idle_timeout)
    except KeyboardInterrupt:
        sys.exit(0)
