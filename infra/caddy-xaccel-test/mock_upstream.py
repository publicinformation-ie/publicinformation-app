#!/usr/bin/env python3
"""Mock Froide/Django upstream for the Caddy X-Accel-Redirect harness (F1).

Reproduces exactly the response contract Froide's protected-download view uses
(crossdomainmedia: empty body + X-Accel-Redirect header after the permission
check passes):

  GET /download-attachment?authorized=1  -> 200, empty body,
        header "X-Accel-Redirect: /protected/foi/secret.pdf"   (permission granted)
  GET /download-attachment               -> 403                (permission denied)
  anything else                          -> 200 "APP-HOME"     (ordinary app page)

The upstream deliberately never serves file bytes itself; in production Django
hands the byte-serving to the reverse proxy via the X-Accel-Redirect header.
"""

import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/download-attachment":
            authorized = parse_qs(parsed.query).get("authorized") == ["1"]
            if authorized:
                # Django's real behaviour: permission check passed -> empty
                # response whose X-Accel-Redirect header names the internal path.
                self.send_response(200)
                self.send_header("X-Accel-Redirect", "/protected/foi/secret.pdf")
                self.send_header("Content-Type", "")
                self.end_headers()
                return
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b"denied")
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"APP-HOME")

    def log_message(self, *args):
        pass  # keep harness output clean


if __name__ == "__main__":
    port = int(sys.argv[1])
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
