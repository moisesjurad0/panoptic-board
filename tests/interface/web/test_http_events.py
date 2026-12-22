"""The live stream (`/api/v1/events`, server-sent events) and the page the server itself serves (`/<secret>/`).

Streams cannot be read through the in-process test client (it waits for the whole body), so these tests talk to a real
socket. Everything the Gate decides for a JSON route is asserted again here: the stream is not a way around it.
"""
import http.client
import json
import socket
import threading
import time

import pytest

from panoptic_board.application.events import EventBus
from panoptic_board.interface.http import security, serve
from panoptic_board.interface.http.app import create_app

from conftest import SECRET, make_client, url

EVENTS = f"/{SECRET}/api/v1/events"


class FakePage:
    def __init__(self):
        self.calls = []

    def render(self, data: bytes, *, version: str, base: str) -> str:
        self.calls.append((version, base))
        return f"<!doctype html><html><head><title>t</title></head><body><main id='m'>{json.loads(data)['conteo']}</main></body></html>"


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def server(stack):
    """The application on a real socket, with a bus and a page. Yields (port, bus, page)."""
    started = []

    def start(bus=None, page="fake", heartbeat=15.0, framing="vscode"):
        port = free_port()
        listener = security.Listener(bind="127.0.0.1", port=port)
        bus = bus if bus is not None else EventBus()
        page = FakePage() if page == "fake" else page
        app = create_app(secret=SECRET, listener=listener, queries=stack["queries"], board=stack["service"], tray=stack["tray"],
                         bus=bus, page=page, heartbeat=heartbeat, framing=framing)
        srv = serve.make_server(app, listener)
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        deadline = time.time() + 10
        while not srv.started and time.time() < deadline:
            time.sleep(0.05)
        assert srv.started
        started.append((srv, thread, bus))
        return port, bus, page

    yield start
    for srv, thread, bus in started:
        bus.close()
        srv.should_exit = True
        thread.join(10)


def open_stream(port, path=EVENTS, headers=None, host=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}", **(headers or {})})
    return conn, conn.getresponse()


def read_blocks(response, n, deadline=5.0):
    """The first `n` blocks (separated by a blank line) of an event stream."""
    blocks, buf, end = [], b"", time.time() + deadline
    while len(blocks) < n and time.time() < end:
        line = response.readline()
        if not line:
            break
        if line in (b"\n", b"\r\n"):
            if buf:
                blocks.append(buf.decode("utf-8").rstrip("\n"))
            buf = b""
        else:
            buf += line
    return blocks


# ---------------------------------------------------------------- the stream
def test_the_stream_announces_its_retry_then_the_current_state_then_what_happens(server):
    port, bus, _ = server()
    bus.publish("board", {"version": "v1"})
    conn, r = open_stream(port)
    assert r.status == 200 and r.getheader("content-type").startswith("text/event-stream")
    assert r.getheader("cache-control") == "no-store" and r.getheader("x-content-type-options") == "nosniff"
    assert r.getheader("x-accel-buffering") == "no"
    first = read_blocks(r, 2)
    assert first[0] == "retry: 3000"
    assert first[1].splitlines()[1:] == ["event: board", 'data: {"version":"v1"}'] and first[1].startswith("id: ")
    bus.publish("chats", {"day": "2026-12-14", "last_id": 7})
    [chats] = read_blocks(r, 1)
    assert chats.splitlines()[1:] == ["event: chats", 'data: {"day":"2026-12-14","last_id":7}']
    conn.close()


def test_a_quiet_stream_sends_a_heartbeat_comment(server):
    port, _, _ = server(heartbeat=0.3)
    conn, r = open_stream(port)
    blocks = read_blocks(r, 3)
    assert blocks[0] == "retry: 3000" and blocks[1:] == [": hb", ": hb"]
    conn.close()


def test_a_closed_connection_frees_its_place(server):
    port, bus, _ = server()
    conn, r = open_stream(port)
    read_blocks(r, 1)
    assert bus.clients() == 1
    conn.close()
    deadline = time.time() + 5
    while bus.clients() and time.time() < deadline:
        time.sleep(0.1)
    assert bus.clients() == 0


def test_past_the_cap_the_stream_is_a_503_and_the_rest_keep_working(server):
    port, bus, _ = server(bus=EventBus(max_clients=1))
    c1, r1 = open_stream(port)
    read_blocks(r1, 1)
    c2, r2 = open_stream(port)
    assert r2.status == 503 and r2.read() in (b"", b'{"error":"too many open pages"}')
    c2.close()
    assert read_blocks(r1, 0) == [] and bus.clients() == 1
    c1.close()


def test_head_on_the_stream_gives_the_headers_and_does_not_open_one(server):
    port, bus, _ = server()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("HEAD", EVENTS, headers={"Host": f"127.0.0.1:{port}"})
    r = conn.getresponse()
    assert r.status == 200 and r.getheader("content-type").startswith("text/event-stream") and r.read() == b""
    assert bus.clients() == 0
    conn.close()


# ---------------------------------------------------------------- the same Gate in front of the stream
def test_the_stream_obeys_the_gate_secret_host_origin_and_verb(server):
    port, bus, _ = server()
    wrong = open_stream(port, path=f"/{'x' * len(SECRET)}/api/v1/events")
    assert wrong[1].status == 404 and wrong[1].read() == b""
    assert open_stream(port, host="evil.example")[1].status == 403
    assert open_stream(port, headers={"Origin": "https://evil.example"})[1].status == 403
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("POST", EVENTS, body=b"{}", headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"})
    assert conn.getresponse().status == 405
    assert bus.clients() == 0


def test_the_stream_gives_cors_only_to_the_origin_of_its_own_host(server):
    port, _, _ = server()
    conn, r = open_stream(port, headers={"Origin": f"http://127.0.0.1:{port}"})
    assert r.getheader("access-control-allow-origin") == f"http://127.0.0.1:{port}"
    conn.close()
    conn, r = open_stream(port, headers={"Origin": "null"})
    assert r.status == 200 and r.getheader("access-control-allow-origin") is None
    conn.close()


def test_the_remote_listener_streams_read_only(stack):
    bus = EventBus()
    client = make_client(stack, remote=True, peer="100.64.0.77", bus=bus)
    assert client.post(url("/api/v1/events"), json={}).status_code == 405
    assert client.get("/api/v1/events").status_code == 404                       # no secret: the gate's 404
    foreign = make_client(stack, remote=True, peer="192.168.1.5", bus=bus)
    assert foreign.get(url("/api/v1/events")).status_code == 403


def test_an_application_without_a_bus_has_no_stream(stack):
    client = make_client(stack, bus=None)
    assert client.get(url("/api/v1/events")).status_code == 404


# ---------------------------------------------------------------- the page the server itself serves
def test_the_server_serves_the_page_with_the_data_it_has_and_the_live_script(stack):
    page = FakePage()
    client = make_client(stack, page=page, bus=EventBus())
    r = client.get(f"/{SECRET}/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "<main id='m'>{'decisiones': 2}</main>" in r.text
    version, base = page.calls[-1]
    assert version == "fp-1" and base == f"http://127.0.0.1:41234/{SECRET}"
    assert f"/{SECRET}/api/v1/events" in r.text and "new EventSource" in r.text and "fp-1" in r.text
    assert r.text.index("EventSource") < r.text.index("</body>")
    assert client.get(f"/{SECRET}").status_code == 200                             # the bare secret leads to the same page
    assert client.head(f"/{SECRET}/").status_code == 200 and client.head(f"/{SECRET}/").content == b""


def test_the_page_answers_with_a_csp_that_keeps_it_on_this_server_and_framing_for_vscode(stack):
    r = make_client(stack, page=FakePage(), bus=EventBus()).get(f"/{SECRET}/")
    csp = r.headers["content-security-policy"]
    for directive in ("default-src 'none'", "script-src 'self' 'unsafe-inline'", "connect-src 'self'", "img-src 'self' data:",
                      "base-uri 'none'", "form-action 'none'", "object-src 'none'", "frame-ancestors 'self' vscode-webview: vscode-file:"):
        assert directive in csp.split("; "), directive
    assert "x-frame-options" not in r.headers                                      # it cannot name a webview: the CSP does the framing
    assert r.headers["cache-control"] == "no-store" and r.headers["referrer-policy"] == "no-referrer"


@pytest.mark.parametrize("framing, ancestors, xfo", [("none", "frame-ancestors 'none'", "DENY"), ("any", None, None)])
def test_framing_can_be_closed_or_opened_without_touching_the_rest(stack, framing, ancestors, xfo):
    r = make_client(stack, page=FakePage(), bus=EventBus(), framing=framing).get(f"/{SECRET}/")
    csp = r.headers["content-security-policy"].split("; ")
    assert ("frame-ancestors" in " ".join(csp)) == (ancestors is not None)
    if ancestors:
        assert ancestors in csp
    assert r.headers.get("x-frame-options") == xfo
    assert "default-src 'none'" in csp


def test_an_unknown_framing_is_refused_at_start(stack):
    with pytest.raises(ValueError):
        make_client(stack, page=FakePage(), framing="whatever")


def test_without_a_page_the_root_is_the_same_404_as_any_missing_route(stack):
    client = make_client(stack, page=None)
    assert (client.get(f"/{SECRET}/").status_code, client.get(f"/{SECRET}/").content) == (404, b"")


def test_the_page_is_a_503_while_the_board_cannot_be_computed(stack):
    stack["board"].fail = True
    r = make_client(stack, page=FakePage(), bus=EventBus()).get(f"/{SECRET}/")
    assert r.status_code == 503


def test_the_page_needs_the_secret_and_the_right_host(stack):
    client = make_client(stack, page=FakePage(), bus=EventBus())
    assert client.get(f"/{'x' * len(SECRET)}/").status_code == 404
    assert client.get(f"/{SECRET}/", headers={"Host": "evil.example"}).status_code == 403


def test_the_server_file_names_the_base_of_the_host_that_was_reached(stack):
    """The page looks for `servidor-local.js` next to itself; the server answers it, from the Host the gate already checked."""
    client = make_client(stack, page=FakePage(), bus=EventBus())
    r = client.get(f"/{SECRET}/servidor-local.js")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/javascript")
    assert r.text == f'window.__TABLERO_SERVIDOR={{"base":"http://127.0.0.1:41234/{SECRET}"}};'
    other = client.get(f"/{SECRET}/servidor-local.js", headers={"Host": "localhost:41234"})
    assert f"http://localhost:41234/{SECRET}" in other.text
    assert make_client(stack, page=None).get(f"/{SECRET}/servidor-local.js").status_code == 404


def test_the_remote_listener_serves_the_page_with_its_own_host(stack):
    page = FakePage()
    client = make_client(stack, remote=True, peer="100.64.0.77", page=page, bus=EventBus())
    assert client.get(f"/{SECRET}/").status_code == 200
    assert page.calls[-1][1] == f"http://100.64.0.9:41234/{SECRET}"


def _can_bind(address):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((address, 0))
        except OSError:
            return False
    return True


@pytest.mark.skipif(not _can_bind("127.0.0.2"), reason="macOS gives loopback only 127.0.0.1, so there is no second peer address")
def test_thirty_streams_from_one_peer_do_not_lock_another_peer_out(server):
    port, bus, _ = server(bus=EventBus(max_clients=16, max_per_peer=4, loopback_per_peer=4))
    mine = []
    for _ in range(30):
        c, r = open_stream(port)
        mine.append((c, r))
    ok = [r for _, r in mine if r.status == 200]
    assert len(ok) == 4 and all(r.status == 503 for _, r in mine if r not in ok)
    other = http.client.HTTPConnection("127.0.0.1", port, timeout=5, source_address=("127.0.0.2", 0))
    other.request("GET", EVENTS, headers={"Host": f"127.0.0.1:{port}"})
    r2 = other.getresponse()
    assert r2.status == 200                            # a different peer address still has a place
    other.close()
    for c, _ in mine:
        c.close()


# ---------------------------------------------------------------- the F4 verifier's probe forms, kept as regression tests
@pytest.mark.parametrize("path", ["/", "/api/v1/events", "/servidor-local.js"])
def test_a_wrong_or_missing_secret_on_the_page_the_stream_and_the_server_file_is_the_empty_404_of_a_missing_route(stack, path):
    client = make_client(stack, bus=EventBus(), page=FakePage())
    missing = client.get("/not/a/route/at/all")
    for secret in ("", "x" * len(SECRET), SECRET[:-1] + ("a" if SECRET[-1] != "a" else "b")):
        got = client.get(f"/{secret}{path}" if secret else path)
        assert (got.status_code, got.content) == (missing.status_code, missing.content) == (404, b"")
        assert dict(got.headers) == dict(missing.headers)


@pytest.mark.parametrize("verb", ["POST", "PUT", "DELETE", "PATCH"])
def test_a_read_only_remote_peer_cannot_write_to_the_stream_and_cannot_even_preflight_the_tray(stack, verb):
    client = make_client(stack, remote=True, read_only=True, peer="100.64.0.77", bus=EventBus(), page=FakePage())
    assert client.request(verb, url("/api/v1/events"), json={}).status_code == 405
    preflight = client.options(url("/api/v1/answers"), headers={"Origin": "http://100.64.0.9:41234", "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 404 and preflight.content == b""


@pytest.mark.parametrize("origin", ["null", "https://evil.example", "http://localhost", "http://127.0.0.1.evil.example"])
def test_the_page_and_the_stream_give_no_cors_to_an_origin_that_is_not_the_host_reached(stack, origin):
    client = make_client(stack, bus=EventBus(), page=FakePage())
    for path in (url("/api/v1/health"), url("/")):       # the stream itself is probed on a real socket (a test client waits for its end)
        got = client.get(path, headers={"Origin": origin})
        assert "access-control-allow-origin" not in got.headers, (path, origin)
        if origin not in ("null",):
            assert got.status_code in (200, 403) and (got.status_code == 403 or origin == "http://localhost")


@pytest.mark.parametrize("framing,header", [("vscode", None), ("none", "DENY"), ("any", None)])
def test_framing_modes_fill_the_csp_and_frame_options_table_for_the_page_and_its_head(stack, framing, header):
    client = make_client(stack, bus=EventBus(), page=FakePage(), framing=framing)
    for req in (client.get, client.head):
        got = req(url("/"))
        csp = got.headers["content-security-policy"]
        assert got.headers.get("x-frame-options") == header
        assert ("frame-ancestors 'none'" in csp) == (framing == "none")
        assert ("frame-ancestors 'self' vscode-webview: vscode-file:" in csp) == (framing == "vscode")
        assert ("frame-ancestors" in csp) == (framing != "any")


# ---------------------------------------------------------------- the page is filled once per board version, not once per request
def test_the_page_is_rendered_once_per_version_and_host(stack):
    page = FakePage()
    client = make_client(stack, bus=EventBus(), page=page)
    first, second = client.get(f"/{SECRET}/"), client.get(f"/{SECRET}/")
    assert first.status_code == second.status_code == 200 and first.content == second.content and len(page.calls) == 1
    assert client.head(f"/{SECRET}/").status_code == 200 and len(page.calls) == 1


def test_a_new_board_version_renders_the_page_again_and_never_serves_the_old_one(stack):
    page = FakePage()
    client = make_client(stack, bus=EventBus(), page=page)
    old = client.get(f"/{SECRET}/")
    stack["board"].fingerprint_value = "fp-2"
    stack["board"].data = {"conteo": {"decisiones": 9}, "cards": []}
    stack["clock"]["t"] += 120                                  # past the board cache's own freshness
    new = client.get(f"/{SECRET}/")
    assert len(page.calls) == 2 and page.calls[0][0] != page.calls[1][0] and b"{'decisiones': 9}" in new.content and new.content != old.content


def test_a_page_rendered_for_one_host_is_not_served_to_another(stack):
    page = FakePage()
    client = make_client(stack, bus=EventBus(), page=page)
    client.get(f"/{SECRET}/")
    client.get(f"/{SECRET}/", headers={"host": "localhost:%d" % client.base_url.port})
    assert [base for _, base in page.calls] == [f"http://127.0.0.1:{client.base_url.port}/{SECRET}", f"http://localhost:{client.base_url.port}/{SECRET}"]
