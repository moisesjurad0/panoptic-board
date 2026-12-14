"""The local server: serves the page fresh on every request and takes the answers it sends into the tray.

It listens on 127.0.0.1 only, under a secret path segment kept in an owner-only file next to the board. It runs
nothing and approves nothing: its only write is a line in the tray; the board file is never touched. A request is
refused when its Host is not this loopback address, when a browser sends it from another origin, or when a post is
not JSON, because any web page open on this machine can reach a local port too. The secret path is the lock; the
Host and Origin checks are a second one.

  GET  /<secret>/           the page, rendered from the board file as it is right now
  GET  /<secret>/data       the same data as JSON: the page polls it and redraws in place, without a reload
  GET  /<secret>/sent       {msg_id: {row, text, state: queued|delivered, …}}
  POST /<secret>/answers    {"msg_id", "row", "text"}  ->  {"state": "queued", "new": true|false}
"""
from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import build, model, store, tray

PORT_RANGE = (20000, 60000)
MAX_BODY = 16 * 1024
MAX_DRAIN = 1024 * 1024          # a refused body is read and dropped up to here; beyond it the connection is closed
_LOCAL_ORIGIN = re.compile(r"^http://(?:127\.0\.0\.1|localhost)(?::\d+)?$")


@dataclass(frozen=True)
class Settings:
    port: int
    secret: str


def settings_path(board) -> Path:
    board = Path(board)
    return board.with_name(board.stem + ".server.json")


def _valid(raw) -> bool:
    return (isinstance(raw, dict) and isinstance(raw.get("port"), int) and not isinstance(raw["port"], bool)
            and PORT_RANGE[0] <= raw["port"] < PORT_RANGE[1] and isinstance(raw.get("secret"), str)
            and len(raw["secret"]) >= 32 and all(c.isalnum() or c in "-_" for c in raw["secret"]))


def load_or_create(path) -> Settings:
    """The port and the secret, made once and kept, so the address of the page stays the same between runs."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = None
    if _valid(raw):
        return Settings(raw["port"], raw["secret"])
    made = Settings(PORT_RANGE[0] + secrets.randbelow(PORT_RANGE[1] - PORT_RANGE[0]), secrets.token_urlsafe(32))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"port": made.port, "secret": made.secret}) + "\n")
    os.chmod(path, 0o600)
    return made


def origin_allowed(origin: str | None) -> bool:
    """No Origin (a plain navigation, curl, a hook) or a page served from this machine."""
    return origin is None or bool(_LOCAL_ORIGIN.match(origin))


def _now() -> str:
    return datetime.now().strftime(model.TIME)


def make_server(board, settings: Settings, now=_now) -> ThreadingHTTPServer:
    board = Path(board)
    answers = tray.path_for(board)
    prefix = f"/{settings.secret}/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):            # the secret is in the path: never log requests
            pass

        _unread = 0

        def _drain(self) -> None:
            """Read and drop the body that was not used: answering and closing over unread bytes resets the
            connection on Windows, and the client sees ConnectionAbortedError instead of the status."""
            left, self._unread = self._unread, 0
            if left > MAX_DRAIN:
                self.close_connection = True
                return
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)

        def _send(self, status: int, body=None, content_type: str = "application/json; charset=utf-8"):
            self._drain()
            data = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _refused(self) -> int | None:
            port = self.server.server_address[1]
            if (self.headers.get("Host") or "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return 403
            if not origin_allowed(self.headers.get("Origin")):
                return 403
            if not self.path.startswith(prefix):
                return 404
            return None

        def do_GET(self):
            bad = self._refused()
            if bad:
                return self._send(bad)
            route = self.path[len(prefix):].partition("?")[0]      # the query only tells the page which view to open
            if route == "sent":
                return self._send(200, tray.states(answers))
            if route not in ("", "data"):
                return self._send(404)
            try:
                current = store.load(board)
            except model.BoardError as exc:
                return self._send(500, {"error": str(exc)})
            if route == "data":
                return self._send(200, build.payload(current, now(), server=True))
            self._send(200, build.render(current, now(), server=True).encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            try:
                self._unread = max(0, int(self.headers.get("Content-Length") or 0))
            except ValueError:
                self._unread = 0
            bad = self._refused()
            if bad:
                return self._send(bad)
            if self.path[len(prefix):] != "answers":
                return self._send(404)
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                return self._send(415)
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= MAX_BODY:
                    raise ValueError("size")
                raw = self.rfile.read(size)
                self._unread = 0
                body = json.loads(raw)
                new = tray.enqueue(answers, body.get("msg_id"), body.get("row"), body.get("text"), now())
            except (ValueError, AttributeError):
                return self._send(400)
            self._send(200, {"state": "queued", "new": new})

    return ThreadingHTTPServer(("127.0.0.1", settings.port), Handler)


def serve(board, port: int | None = None) -> None:  # pragma: no cover - a blocking loop
    settings = load_or_create(settings_path(board))
    if port:
        settings = Settings(port, settings.secret)
    httpd = make_server(board, settings)
    print(f"panoptic-board: http://127.0.0.1:{settings.port}/{settings.secret}/   (Ctrl+C stops it)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
