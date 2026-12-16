"""Ways to reach a SimRover: an in-process transport for core.Rover (real time) and an HTTP server like the ESP32's /js."""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Optional

from .rover import SimRover


class SimTransport:
    """Same interface as core's SerialTransport/HttpTransport. `rover.down` raises like a dead link, `delay` adds latency."""

    def __init__(self, rover: SimRover, delay: float = 0.0):
        self.rover = rover
        self.delay = delay
        self.sent: list = []
        self._h: Optional[Callable[[dict], None]] = None
        self._lock = threading.Lock()

    def send(self, cmd) -> None:
        if self.rover.down:
            raise TimeoutError("timed out")
        if self.delay:
            time.sleep(self.delay)
        with self._lock:
            self.sent.append(cmd)
            reply = self.rover.handle(cmd)
        if reply and self._h:
            self._h(reply)

    def start_reader(self, handler) -> None:
        self._h = handler

    def close(self) -> None:
        pass


class SimHttpServer:
    """GET /js?json=<cmd> like the ESP32 (http_server.h): runs the command, replies with the feedback JSON or `null`."""

    def __init__(self, rover: SimRover, port: int = 0):
        lock = threading.Lock()

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                u = urllib.parse.urlparse(self.path)
                if u.path != "/js":
                    self.send_response(404)
                    self.end_headers()
                    return
                if rover.down:
                    time.sleep(2.0)          # no useful reply: the client times out
                    return
                q = urllib.parse.parse_qs(u.query)
                raw = (q.get("json") or [""])[0]
                try:
                    cmd = json.loads(raw)
                except ValueError:
                    cmd = None               # the real firmware ignores unparsable input
                with lock:
                    reply = rover.handle(cmd)
                body = json.dumps(reply if reply else None).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port = self.httpd.server_address[1]
        self._t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._t.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
