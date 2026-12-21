"""HTTP front of the service: `python -m app.main`, listening on $PORT (default 8080), keeping
state in $DATA_DIR (default /data)."""
from __future__ import annotations

import gc
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .core import Page, Raw, Service
from .store import Store

MAX_BODY = 64 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    service: Service = None  # set by `serve`

    def log_message(self, format, *args):  # pylint: disable=redefined-builtin
        return

    def _answer(self, status: int, payload) -> None:
        kind = "application/json"
        if payload is None:
            body = b""
        elif isinstance(payload, Page):
            body, kind = bytes(payload), "text/html; charset=utf-8"
        elif isinstance(payload, Raw):
            body = bytes(payload)
        else:
            body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _handle(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length < 0 or length > MAX_BODY:
            self._answer(422, {"error": {"code": "validation_failed",
                                         "message": "bad Content-Length"}})
            return
        raw = self.rfile.read(length) if length else b""
        headers = {name.lower(): value for name, value in self.headers.items()}
        try:
            status, payload = self.service.handle(self.command, self.path, headers, raw)
        except Exception as error:  # pylint: disable=broad-exception-caught
            print(f"internal error: {error!r}", file=sys.stderr, flush=True)
            status, payload = 500, {"error": {"code": "internal", "message": "internal error"}}
        self._answer(status, payload)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128


def quiet_collector() -> None:
    """Keep the cycle collector off the long-lived state: a full collection walks every
    object the service holds and, with a quarter's history, pauses for most of a request's
    second (spec §2). Young objects are still collected as usual."""
    gc.collect()
    gc.freeze()
    gc.set_threshold(700, 10, 1 << 30)


def serve() -> None:
    port = int(os.environ.get("PORT", "8080"))
    folder = os.environ.get("DATA_DIR", "/data")
    Handler.service = Service(Store(folder))
    quiet_collector()
    server = Server(("0.0.0.0", port), Handler)
    print(f"exposure listening on {port}, state in {folder}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    serve()
