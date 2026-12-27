"""The FastAPI application: `/api/v1` over the board service, the chat queries and the answers tray.

Handlers are plain functions on a thread pool: the queries are blocking SQLite and the board computation is a blocking
build, and the cache's single-flight is built on threads. A value from the path is checked against a fixed pattern
before anything is asked of the queries, so a bad one is a 404 that goes nowhere near the disk.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import anyio
from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ...application.events import EventBus, TooManyClients
from ...application.ports import AnswerTray, AssetSource, EditorOpener, PageShell, UsageLog
from ...application.queries.board import BoardService, BoardUnavailable
from ...application.queries.chats import ChatQueries, InvalidQuery
from . import shell
from .security import Gate, Listener

_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
_JSON = "application/json"
_READ = ["GET", "HEAD"]


def _accepts_gzip(request: Request) -> bool:
    for part in request.headers.get("accept-encoding", "").split(","):
        name, _, q = part.strip().partition(";")
        if name.strip().lower() in ("gzip", "*") and q.replace(" ", "").lower() not in ("q=0", "q=0.0", "q=0.00", "q=0.000"):
            return True
    return False


def _matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    tags = [t.strip() for t in header.split(",")]
    return "*" in tags or any((t[2:] if t.startswith("W/") else t) == etag for t in tags)


def _int(value: str | None, default: int | None) -> int | None:
    if value is None or value == "":
        return default
    if not re.fullmatch(r"[0-9]{1,12}", value):
        raise InvalidQuery("not a number")
    return int(value)


class _Cpu:
    """CPU seconds the process used in the last minute (cheap: sampled when somebody asks)."""

    def __init__(self):
        self.samples: list[tuple[float, float]] = []

    def last_minute(self) -> float:
        now, used = time.monotonic(), time.process_time()
        self.samples = [s for s in self.samples if now - s[0] <= 60] + [(now, used)]
        return round(used - self.samples[0][1], 2)


def _rss_mb() -> float | None:
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / 1_048_576, 1)
    except Exception:
        pass
    try:
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except Exception:
        return None


_SSE = "text/event-stream"
_MAX_ASSET_NAME, _MAX_ASSET_PARTS = 300, 12


def _safe_asset_name(name: str) -> bool:
    """A name that stays inside the profile's folders: relative, `/`-separated, no `.`/`..`/empty/hidden part, no drive, no control character."""
    if not name or len(name) > _MAX_ASSET_NAME or "\\" in name or ":" in name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        return False
    parts = name.split("/")
    return len(parts) <= _MAX_ASSET_PARTS and all(p and not p.startswith(".") for p in parts)


_MAX_OPEN_PATH = 1024
_DRIVE = re.compile(r"[A-Za-z]:/")


def _openable_shape(path) -> bool:
    """A document path as the board writes it: an absolute drive path (a letter, a colon, a slash) or a relative one, `/` or `\\` separated, with no `.`/`..`/empty
    part, no UNC or rooted start, no scheme or drive-relative `C:x`, no control character. Whether the board links it is the profile's call."""
    if not isinstance(path, str) or not path or len(path) > _MAX_OPEN_PATH or any(ord(c) < 32 or ord(c) == 127 for c in path):
        return False
    norm = path.replace("\\", "/")
    if norm.startswith("/"):
        return False                                                   # UNC (`//host`) or rooted without a drive
    body = norm[3:] if _DRIVE.match(norm) else norm
    if ":" in body:
        return False                                                   # a scheme (`file:`), a drive-relative `C:x`, an alternate stream
    return all(p not in ("", ".", "..") for p in body.split("/"))


def _not_found() -> Response:
    """The same empty 404 the gate gives a wrong secret: a route that does not exist says nothing about itself."""
    return Response(b"", status_code=404, media_type=_JSON)


def _needs_board(assets, name: str) -> bool:
    """Whether a lookup must be told which board is being served. A source that does not say, says something other than `False`, or fails
    saying, gets the board: the board is only skipped when the source itself answered `False` (fail closed)."""
    ask = getattr(assets, "needs_board", None)
    if ask is None:
        return True
    try:
        return ask(name) is not False
    except Exception:
        return True


def create_app(*, secret: str, listener: Listener, queries: ChatQueries, board: BoardService | None = None,
               tray: AnswerTray | None = None, now: Callable[[], str] | None = None, bus: EventBus | None = None,
               page: PageShell | None = None, heartbeat: float = 15.0, framing: str = "vscode",
               assets: AssetSource | None = None, usage: UsageLog | None = None, opener: EditorOpener | None = None) -> FastAPI:
    page_headers = shell.page_headers(framing)           # an unknown framing stops the start, not the first request
    stamp = now or (lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False, title="panoptic-board")
    cpu = _Cpu()
    page_memo: dict = {}
    page_lock = threading.Lock()

    def fail(status: int, message: str) -> JSONResponse:
        return JSONResponse({"error": message}, status_code=status)

    @app.exception_handler(RequestValidationError)
    def _bad_request(_request, _exc):
        return fail(400, "the request is not valid")

    @app.exception_handler(StarletteHTTPException)
    def _http_error(_request, exc):
        if exc.status_code == 404:           # a route that does not exist is the gate's own 404: empty, so nothing tells the two apart
            return _not_found()
        return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(InvalidQuery)
    def _bad_query(_request, exc):
        return fail(400, str(exc))

    # ---- the board
    @app.api_route("/api/v1/board", methods=["GET", "HEAD"])
    def get_board(request: Request):
        if board is None:
            return fail(404, "no board here")
        try:
            snapshot = board.get()
        except BoardUnavailable:
            return fail(503, "the board is not available yet")
        headers = {"ETag": snapshot.etag, "Vary": "Accept-Encoding"}
        if _matches(request.headers.get("if-none-match"), snapshot.etag):
            return Response(status_code=304, headers=headers)
        gz = _accepts_gzip(request)
        if gz:
            headers["Content-Encoding"] = "gzip"
        payload = snapshot.gzipped if gz else snapshot.body
        if request.method == "HEAD":
            return Response(status_code=200, headers={**headers, "Content-Type": _JSON, "Content-Length": str(len(payload))})
        return Response(payload, media_type=_JSON, headers=headers)

    # ---- the page the server serves itself, and the file that tells it where the server is
    @app.api_route("/", methods=_READ)
    def get_page(request: Request):
        if page is None or board is None:
            return _not_found()
        try:
            snapshot = board.get()
        except BoardUnavailable:
            return fail(503, "the board is not available yet")
        base = f"http://{request.headers['host']}/{secret}"           # the gate has already checked this Host
        key = (snapshot.version, base, snapshot.generated_at)
        with page_lock:                                                # filling the page costs a third of a second: once per board answer (its version and the minute it was made) and host
            if page_memo.get("key") != key:
                html = shell.with_live_script(page.render(snapshot.data, version=snapshot.version, base=base), secret, snapshot.version,
                                              snapshot.generated_at[11:16], getattr(page, "offline_label", shell.DEFAULT_OFFLINE))
                page_memo.update(key=key, body=html.encode("utf-8"))
            body = page_memo["body"]
        headers = {**page_headers, "Content-Length": str(len(body))}
        if request.method == "HEAD":
            return Response(status_code=200, media_type="text/html; charset=utf-8", headers=headers)
        return Response(body, media_type="text/html; charset=utf-8", headers=headers)

    @app.api_route("/servidor-local.js", methods=_READ)
    def get_server_file(request: Request):
        if page is None:
            return _not_found()
        return Response(shell.local_server_file(f"http://{request.headers['host']}/{secret}"), media_type="application/javascript; charset=utf-8")

    # ---- the live stream
    @app.api_route("/api/v1/events", methods=_READ)
    async def get_events(request: Request):
        if bus is None:
            return _not_found()
        if request.method == "HEAD":
            return Response(status_code=200, media_type=_SSE, headers={"X-Accel-Buffering": "no"})
        try:
            sub = bus.subscribe(peer=request.client.host if request.client else "")
        except TooManyClients:
            return fail(503, "too many open pages")

        async def stream():
            last = time.monotonic()
            try:
                yield b"retry: 3000\n\n"
                while not sub.closed:
                    event = await anyio.to_thread.run_sync(sub.get, 1.0)
                    if event is not None:
                        yield f"id: {event.id}\nevent: {event.kind}\ndata: {json.dumps(event.data, separators=(',', ':'))}\n\n".encode()
                        last = time.monotonic()
                    elif time.monotonic() - last >= heartbeat:
                        yield b": hb\n\n"
                        last = time.monotonic()
            finally:
                sub.close()
        return StreamingResponse(stream(), media_type=_SSE, headers={"X-Accel-Buffering": "no"})

    # ---- the chats
    @app.api_route("/api/v1/chats/index", methods=_READ)
    def chat_index():
        return queries.history_index(stamp())

    @app.api_route("/api/v1/chats/days/{day}", methods=_READ)
    def chat_day(day: str, limit: str | None = None, before: str | None = None):
        if not _DAY.fullmatch(day):
            return fail(404, "no such day")
        view = queries.get_day(day, _int(limit, 20), _int(before, None))
        if not view["mensajes"] and before is None:
            return fail(404, "no such day")
        return view

    @app.api_route("/api/v1/chats/search", methods=_READ)
    def chat_search(q: str | None = None, limit: str | None = None, before: str | None = None):
        if q is None:
            return fail(400, "q is needed")
        found = queries.search_messages(q, _int(limit, 20), _int(before, None))
        return {"hits": found["items"], "next": found["next"], "truncated": found["truncated"]}

    @app.api_route("/api/v1/messages/{message_id}", methods=_READ)
    def get_message(message_id: str):
        if not _ID.fullmatch(message_id):
            return fail(404, "no such message")
        try:
            return queries.get_message(message_id)
        except InvalidQuery:
            return fail(404, "no such message")

    # ---- health: answered by the listener that serves the page, so it cannot say «ok» with nobody listening
    @app.api_route("/api/v1/health", methods=_READ)
    def health():
        status = queries.status()
        messages = status["projections"].get("messages", {})
        lag = None
        if messages.get("updated_at"):
            try:
                lag = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(messages["updated_at"])).total_seconds()))
            except ValueError:
                pass
        cache = board.stats() if board is not None else {}
        return {"listening": True, "version": cache.get("version"), "ingest_lag_s": lag,
                "watermarks": {"messages": status["watermark"]}, "last_ms": cache.get("last_ms"),
                "cache_hit_ratio": cache.get("hit_ratio"), "cpu_s_last_min": cpu.last_minute(), "rss_mb": _rss_mb()}

    # ---- the answers tray: the only write this server does
    if tray is not None:
        async def take_answer(request: Request):
            try:
                body = json.loads(await request.body())
                if not isinstance(body, dict):
                    raise ValueError("object")
                row = body.get("fila", body.get("row"))
                text = body.get("texto", body.get("text"))
                new = tray.enqueue(body.get("msg_id"), row, text, stamp())
            except (ValueError, AttributeError):
                return fail(400, "the answer is not valid")
            return {"estado": "en_cola", "nuevo": new}

        def list_answers():
            return tray.states()

        for path in ("/api/v1/answers", "/respuestas"):
            app.add_api_route(path, take_answer, methods=["POST"])
        for path in ("/api/v1/answers", "/envios"):
            app.add_api_route(path, list_answers, methods=_READ)

    # ---- the page's usage figures: it posts batches and reads a summary (the tailnet may read, never write: the gate sees to the verb)
    if usage is not None:
        async def take_usage(request: Request):
            try:
                body = json.loads(await request.body())
                events = body.get("eventos") if isinstance(body, dict) else None
                if not isinstance(events, list):
                    raise ValueError("eventos")
                return await anyio.to_thread.run_sync(usage.append, events, stamp())
            except (ValueError, AttributeError):
                return fail(400, "the batch is not valid")

        def usage_summary(dias: str | None = None):
            if dias is None:
                dias = "30"
            if not re.fullmatch(r"[0-9]{1,3}", dias) or not 1 <= int(dias) <= 366:
                return fail(400, "dias must be between 1 and 366")
            return usage.summary(int(dias), stamp())

        app.add_api_route("/telemetria", take_usage, methods=["POST"])
        app.add_api_route("/telemetria", usage_summary, methods=_READ)

    # ---- «open in the editor»: the editor's own browser aborts every editor link, so the server starts the editor (a local post only:
    # the gate refuses it from the tailnet, from another origin and from another site; the profile opens only what the board links)
    if opener is not None:
        log = logging.getLogger("uvicorn.error")

        async def open_in_editor(request: Request):
            try:
                body = json.loads(await request.body())
            except (ValueError, RecursionError):
                return fail(400, "the request is not valid")
            path = body.get("path") if isinstance(body, dict) else None
            if not _openable_shape(path) or board is None:
                return fail(403, "not a document of this board")
            try:
                snapshot = board.get()
            except BoardUnavailable:
                return fail(503, "the board is not available yet")
            if not await anyio.to_thread.run_sync(opener.open, path, snapshot.data):
                return fail(403, "not a document of this board")
            log.info("abrir: %s", path)
            return {"abierto": True}

        def open_needs_post():
            return JSONResponse({"error": "use POST"}, status_code=405, headers={"Allow": "POST"})

        app.add_api_route("/api/v1/abrir", open_in_editor, methods=["POST"])
        app.add_api_route("/api/v1/abrir", open_needs_post, methods=_READ)

    # ---- the files the page asks for beside itself: the last route, so every named one above wins
    if assets is not None:
        @app.api_route("/{name:path}", methods=_READ)
        def get_asset(name: str):
            if not _safe_asset_name(name):
                return _not_found()
            see_board = getattr(assets, "see_board", None)
            if see_board is not None and board is not None and _needs_board(assets, name):       # a source that previews only what the board links learns which board this is
                try:
                    see_board(board.get())
                except BoardUnavailable:
                    see_board(None)                                # no board is being served: a source that previews only what the board links must link nothing (fail closed)
            found = assets.lookup(name)
            if found is None:
                return _not_found()
            headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache", **found.headers}
            return Response(found.body, media_type=found.content_type, headers=headers)

    app.add_middleware(Gate, secret=secret, listener=listener)
    return app
