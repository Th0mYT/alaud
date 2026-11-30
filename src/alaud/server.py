"""Local HTTP server: `POST /v1/speak` with a bearer token, on a loopback address only.

Body: `{"text": "...", "source": "..."}`; `source` (optional) is a free label of who sends the
text, e.g. a project name. The server knows nothing about Claude Code: clients (the hooks)
send the text to speak.
Request bodies are never logged nor written to disk.
"""

from __future__ import annotations

import hmac
import json
import logging
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SPEAK_PATH = "/v1/speak"
MAX_BODY_BYTES = 64 * 1024
BEARER = "Bearer "
EXPECTED_BODY = 'expected JSON {"text": "...", "source": "..."}'

log = logging.getLogger(__name__)


def create_server(
    host: str, port: int, token: str, speak: Callable[[str, str], None]
) -> ThreadingHTTPServer:
    """Bind the server (port 0 = any free port: read it from `server.server_address`)."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path != SPEAK_PATH:
                self._reply(HTTPStatus.NOT_FOUND, "unknown path")
                return
            given = self.headers.get("Authorization", "")
            if not hmac.compare_digest(given.encode(), f"{BEARER}{token}".encode()):
                self._reply(HTTPStatus.UNAUTHORIZED, "invalid token")
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._reply(HTTPStatus.LENGTH_REQUIRED, "missing Content-Length")
                return
            if not 0 < length <= MAX_BODY_BYTES:
                self._reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "body empty or too large")
                return
            try:
                body = json.loads(self.rfile.read(length))
                text, source = body["text"], body.get("source", "")
            except (ValueError, KeyError, TypeError, AttributeError):
                text = source = None
            if not isinstance(text, str) or not text.strip() or not isinstance(source, str):
                self._reply(HTTPStatus.BAD_REQUEST, EXPECTED_BODY)
                return
            speak(text, source)
            self._reply(HTTPStatus.ACCEPTED, "speaking")

        def do_GET(self) -> None:
            self._reply(HTTPStatus.METHOD_NOT_ALLOWED, "use POST")

        def _reply(self, status: HTTPStatus, message: str) -> None:
            body = json.dumps({"status": message}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            log.debug("%s %s", self.address_string(), format % args)

    return ThreadingHTTPServer((host, port), Handler)
