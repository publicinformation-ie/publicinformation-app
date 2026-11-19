"""Mock Bunny API. Records requests to /tmp/mock.log as JSON lines."""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

BLOCKED = []
ZONE = "6353547"


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _rec(self, body):
        with open("/tmp/mock.log", "a") as f:
            f.write(
                json.dumps(
                    {
                        "m": self.command,
                        "p": self.path,
                        "key": self.headers.get("AccessKey"),
                        "body": body,
                    }
                )
                + "\n"
            )

    def _send(self, code, data=None):
        self.send_response(code)
        if data is not None:
            b = json.dumps(data).encode()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        else:
            self.send_header("Content-Length", "0")
            self.end_headers()

    def do_GET(self):
        self._rec(None)
        if self.path == f"/pullzone/{ZONE}":
            self._send(200, {"Id": int(ZONE), "BlockedIps": list(BLOCKED)})
        else:
            self._send(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n).decode()
        self._rec(body)
        ip = json.loads(body).get("BlockedIp")
        if ip == "198.51.100.66":  # forced failure
            return self._send(400, {"Message": "nope"})
        if self.path == f"/pullzone/{ZONE}/addBlockedIp":
            BLOCKED.append(ip)
            self._send(204)
        elif self.path == f"/pullzone/{ZONE}/removeBlockedIp":
            if ip in BLOCKED:
                BLOCKED.remove(ip)
            self._send(204)
        else:
            self._send(404)


HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
