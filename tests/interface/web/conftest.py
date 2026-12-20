"""A small real stack behind the HTTP layer: three feeds indexed into SQLite, a board source that counts, a fake tray."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from panoptic_board import composition, profiles
from panoptic_board.application.queries.board import BoardService
from panoptic_board.interface.http import security
from panoptic_board.interface.http.app import create_app

from feedkit import feed_text

SECRET = "s" * 43
PORT = 41234


class FakeBoard:
    """The BoardSource port: the fingerprint is what the test says it is, and every computation is counted."""

    def __init__(self):
        self.fingerprint_value = "fp-1"
        self.computed = 0
        self.fail = False
        self.data = {"conteo": {"decisiones": 2}, "cards": []}

    def fingerprint(self) -> str:
        return self.fingerprint_value

    def compute(self, now: str) -> dict:
        self.computed += 1
        if self.fail:
            raise RuntimeError("the build blew up")
        return {**self.data, "now": now}


class FakeTray:
    def __init__(self):
        self.rows = {}

    def enqueue(self, msg_id, row, text, now) -> bool:
        if not (isinstance(msg_id, str) and 8 <= len(msg_id) <= 64):
            raise ValueError("msg_id")
        if not (isinstance(row, str) and re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,79}", row)):
            raise ValueError("row")
        if not (isinstance(text, str) and text.strip()):
            raise ValueError("text")
        if msg_id in self.rows:
            return False
        self.rows[msg_id] = {"row": row, "text": text, "state": "queued", "received": now}
        return True

    def states(self) -> dict:
        return dict(self.rows)


@pytest.fixture
def stack(tmp_path):
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    for n, body in enumerate(["hablemos de tailscale", "otra cosa", "tailscale de nuevo"], start=1):
        (feeds / f"feed-{n}.md").write_text(feed_text(n, body=body, session="s1"), encoding="utf-8")
    profile = profiles.load("generic", feeds=feeds, db=tmp_path / "x.sqlite")
    composition.build_indexer(profile).run()
    queries = composition.build_queries(profile)
    board = FakeBoard()
    clock = {"t": 1000.0}
    service = BoardService(board, now=lambda: "2026-12-14 10:00", clock=lambda: clock["t"], retry_after=30)
    return {"queries": queries, "board": board, "service": service, "tray": FakeTray(), "clock": clock, "tmp": tmp_path}


def make_client(stack, *, remote=False, read_only=False, peer="127.0.0.1", host=None, names=(), peers=None, **extra):
    bind = "100.64.0.9" if remote else "127.0.0.1"
    listener = security.Listener(bind=bind, port=PORT, remote=remote, read_only=read_only, names=tuple(names),
                                 **({"peers": peers} if peers is not None else {}))
    app = create_app(secret=SECRET, listener=listener, queries=stack["queries"], board=stack["service"], tray=stack["tray"],
                     now=lambda: "2026-12-14 10:00", **extra)
    host = host or f"{bind}:{PORT}"
    return TestClient(app, base_url=f"http://{host}", client=(peer, 50000), raise_server_exceptions=False)


@pytest.fixture
def local(stack):
    return make_client(stack)


@pytest.fixture
def remote(stack):
    """The tailnet listener as it starts by default: it reads and writes, behind the same gate as the local one."""
    return make_client(stack, remote=True, peer="100.64.0.77")


@pytest.fixture
def remote_ro(stack):
    """The tailnet listener started with `--remote-readonly`."""
    return make_client(stack, remote=True, read_only=True, peer="100.64.0.77")


def url(path: str) -> str:
    return f"/{SECRET}{path}"


@pytest.fixture
def live(stack):
    """The same application on a real socket (uvicorn in a thread): what the loopback client really sees."""
    import socket
    import threading
    import time

    from panoptic_board.interface.http import serve

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    listener = security.Listener(bind="127.0.0.1", port=port)
    app = create_app(secret=SECRET, listener=listener, queries=stack["queries"], board=stack["service"], tray=stack["tray"])
    server = serve.make_server(app, listener)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started
    yield port, stack
    server.should_exit = True
    thread.join(10)
