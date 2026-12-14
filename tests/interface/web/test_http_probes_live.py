"""The ways out of a folder and the oversized bodies the F6 verifier tried, replayed against a real uvicorn socket.

The in-process client normalises a path before the server sees it; a raw request does not, so what is sent here is exactly what a hostile
client sends. A refusal is the same empty 404 the gate gives a wrong secret, and the profile's source is never asked for it.
"""
import socket
import threading
import time

import pytest

from panoptic_board.application.ports import Asset
from panoptic_board.interface.http import security, serve
from panoptic_board.interface.http.app import create_app

from conftest import SECRET


class Source:
    def __init__(self):
        self.asked = []

    def lookup(self, name):
        self.asked.append(name)
        return Asset(b"x", "application/javascript") if name == "historial/2026-12-14.js" else None


class Usage:
    def __init__(self):
        self.events = []

    def append(self, events, now):
        self.events.extend(events)
        return {"guardados": len(events), "rechazados": 0}

    def summary(self, days, now):
        return {"dias": days, "eventos": len(self.events)}


@pytest.fixture
def server(stack):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    source, usage = Source(), Usage()
    listener = security.Listener(bind="127.0.0.1", port=port)
    app = create_app(secret=SECRET, listener=listener, queries=stack["queries"], board=stack["service"], tray=stack["tray"], assets=source, usage=usage)
    uv = serve.make_server(app, listener)
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not uv.started and time.time() < deadline:
        time.sleep(0.05)
    assert uv.started
    yield port, source, usage
    uv.should_exit = True
    thread.join(10)


def raw(port, request: bytes, *, send_after_head: bytes = b"") -> tuple[int, bytes]:
    with socket.create_connection(("127.0.0.1", port), timeout=10) as s:
        s.sendall(request)
        if send_after_head:
            try:
                s.sendall(send_after_head)
            except OSError:
                pass                                   # the server already answered and closed: that is the point
        data = b""
        try:
            while b"\r\n\r\n" not in data:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
            head, _, rest = data.partition(b"\r\n\r\n")
            s.settimeout(2)
            try:
                while chunk := s.recv(65536):
                    rest += chunk
            except OSError:
                pass
        except OSError:
            head, rest = data, b""
    return int(head.split(b" ", 2)[1]), rest


def get(port, path: str) -> tuple[int, bytes]:
    return raw(port, f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode("latin-1"))


PROBES = ["vista/..", "vista/../x.md.html", "vista/%2e%2e/x.md.html", "vista/%2E%2E/%2e%2e/x.md.html", "vista/..%2fx.md.html", "historial%5c..%5cx",
          "historial/%5cx.js", "vista/ai/%00.md.html", "vista/ai/doc.md::$DATA", "historial/2026-12-14.js::$DATA", "vista/ai/doc.md.html:stream",
          "vista/C:/Windows/win.ini", "vista/C%3a/x.md.html", "vista//x.md.html", "//etc/passwd", "historial/.hidden.js", "vista/ai/.oculto.md.html",
          "vista/%0a.md.html", "historial/" + "a" * 400 + ".js"]


@pytest.mark.parametrize("probe", PROBES)
def test_a_path_that_tries_to_leave_its_folder_gets_the_empty_404_and_never_reaches_the_profile(server, probe):
    port, source, _ = server
    status, body = get(port, f"/{SECRET}/{probe}")
    assert (status, body) == (404, b"") and source.asked == []


@pytest.mark.parametrize("probe", ["vista/nul", "vista/nul.md.html", "vista/CON.md.html", "vista/aux/x.md.html", "vista/ai/doc.md.html.", "vista/ai/doc.md.html "])
def test_a_reserved_device_name_or_a_trailing_dot_may_reach_the_profile_which_answers_the_same_404(server, probe):
    port, source, _ = server
    assert get(port, f"/{SECRET}/{probe.replace(' ', '%20')}") == (404, b"")


def test_the_one_file_that_exists_is_still_served_over_the_same_socket(server):
    port, _, _ = server
    assert get(port, f"/{SECRET}/historial/2026-12-14.js") == (200, b"x")


def test_a_chunked_body_with_no_length_to_the_usage_route_is_refused_as_too_large(server):
    port, _, usage = server
    head = (f"POST /{SECRET}/telemetria HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
            "Connection: close\r\n\r\n").encode()
    chunk = b"a" * 100_000                                                      # five of them: twice what this route takes, with no length to say so
    body = b"".join(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n" for _ in range(5)) + b"0\r\n\r\n"
    status, _ = raw(port, head, send_after_head=body)
    assert status == 413 and usage.events == []


def test_a_chunked_body_with_no_length_to_a_route_that_takes_little_is_refused_too(server, stack):
    port, _, _ = server
    head = (f"POST /{SECRET}/api/v1/answers HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nTransfer-Encoding: chunked\r\n"
            "Connection: close\r\n\r\n").encode()
    body = b"".join(b"4000\r\n" + b"x" * 0x4000 + b"\r\n" for _ in range(3)) + b"0\r\n\r\n"
    assert raw(port, head, send_after_head=body)[0] == 413 and stack["tray"].rows == {}


def test_the_usage_route_still_takes_a_normal_batch_over_the_real_socket(server):
    port, _, usage = server
    body = b'{"eventos":[{"k":"clic"}]}'
    head = (f"POST /{SECRET}/telemetria HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n").encode()
    assert raw(port, head + body)[0] == 200 and len(usage.events) == 1
