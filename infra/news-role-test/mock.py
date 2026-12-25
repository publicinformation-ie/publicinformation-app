"""On the test machine: the two ping checks and a storage zone."""

import http.server
from pathlib import Path

ROOT = Path("/srv/mock")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"] or 0))
        with open(ROOT / "pings", "a") as log:
            log.write(self.path + "\n")
        self.answer(200, b"OK")

    def do_GET(self):
        path = ROOT / "storage" / self.path.lstrip("/")
        if self.headers["AccessKey"] != "test-state-key":
            return self.answer(401, b"")
        if not path.is_file():
            return self.answer(404, b"")
        self.answer(200, path.read_bytes())

    def answer(self, status, body):
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
