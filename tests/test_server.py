"""The local server: it serves the page and takes answers into the tray. It runs nothing and approves nothing."""
import json
import sys
import threading
import urllib.error
import urllib.request

import pytest

from panoptic_board import model, server, store, tray

NOW = "2026-03-02 10:00"
SECRET = "s" * 40


@pytest.fixture
def board(tmp_path):
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", "2026-03-01")
    p = tmp_path / "board.json"
    store.save(p, b, NOW)
    return p


@pytest.fixture
def base(board):
    httpd = server.make_server(board, server.Settings(0, SECRET), now=lambda: NOW)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(url, body=None, headers=None, method=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    head = {"Content-Type": "application/json"} if body is not None else {}
    head.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, res.read().decode(), dict(res.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(), dict(exc.headers)


def test_the_page_is_served_fresh_and_knows_it_can_send(base, board):
    status, html, headers = call(f"{base}/{SECRET}/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    assert "<title>Orbit · panoptic-board</title>" in html and '"server":true' in html
    store.mutate(board, lambda b: model.go(b, "DB-INDEX", NOW), target="DB-INDEX", now=NOW)
    assert json.loads(call(f"{base}/{SECRET}/data")[1])["line"]["running"] == 1


def test_an_answer_lands_in_the_tray(base, board):
    status, body, _ = call(f"{base}/{SECRET}/answers", {"msg_id": "m-12345678", "row": "DB-INDEX", "text": "go"})
    assert status == 200 and json.loads(body) == {"state": "queued", "new": True}
    assert json.loads(call(f"{base}/{SECRET}/answers", {"msg_id": "m-12345678", "row": "DB-INDEX", "text": "go"})[1])["new"] is False
    assert json.loads(call(f"{base}/{SECRET}/sent")[1])["m-12345678"]["state"] == "queued"
    assert tray.queued(tray.path_for(board))[0]["row"] == "DB-INDEX"


def test_an_answer_never_changes_the_board(base, board):
    before = board.read_bytes()
    call(f"{base}/{SECRET}/answers", {"msg_id": "m-12345678", "row": "DB-INDEX", "text": "go"})
    assert board.read_bytes() == before


def test_without_the_secret_there_is_nothing(base):
    assert call(f"{base}/")[0] == 404
    assert call(f"{base}/wrong/sent")[0] == 404
    assert call(f"{base}/wrong/answers", {"msg_id": "m-12345678", "row": "DB-INDEX", "text": "go"})[0] == 404


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Origin": "https://evil.example"}])
def test_requests_from_elsewhere_are_refused(base, headers):
    assert call(f"{base}/{SECRET}/sent", headers=headers)[0] == 403
    assert call(f"{base}/{SECRET}/answers", {"msg_id": "m-12345678", "row": "DB-INDEX", "text": "go"}, headers)[0] == 403


def test_a_malformed_answer_is_refused(base, board):
    url = f"{base}/{SECRET}/answers"
    assert call(url, {"msg_id": "m-12345678", "row": "DB-INDEX", "text": ""})[0] == 400
    assert call(url, b"not json")[0] == 400
    assert call(url, b'{"msg_id":"m-12345678","row":"DB-INDEX","text":"go"}', {"Content-Type": "text/plain"})[0] == 415
    assert call(url, b"x" * 20000)[0] == 400
    assert not tray.path_for(board).exists()


def test_unknown_routes_are_not_found(base):
    assert call(f"{base}/{SECRET}/nope")[0] == 404
    assert call(f"{base}/{SECRET}/nope", {"a": 1})[0] == 404


def test_settings_are_created_once_and_kept_private(tmp_path):
    path = tmp_path / "board.server.json"
    first = server.load_or_create(path)
    assert len(first.secret) >= 32 and 20000 <= first.port < 60000
    assert server.load_or_create(path) == first
    if sys.platform == "win32":
        # No POSIX modes here: the secret is protected by the ACL of the user profile it lives under.
        assert path.is_file() and path.read_text(encoding="utf-8")
    else:
        assert path.stat().st_mode & 0o777 == 0o600


def test_broken_settings_are_replaced(tmp_path):
    path = tmp_path / "board.server.json"
    path.write_text('{"port": 80, "secret": "short"}')
    assert len(server.load_or_create(path).secret) >= 32


def test_the_settings_live_next_to_the_board(tmp_path):
    assert server.settings_path(tmp_path / "board.json") == tmp_path / "board.server.json"


def test_a_query_string_picks_the_view_and_does_not_hide_the_page(base):
    status, html, _ = call(f"{base}/{SECRET}/?view=pending&lang=es")
    assert status == 200 and "<title>Orbit · panoptic-board</title>" in html
    assert call(f"{base}/{SECRET}/sent?x=1")[0] == 200


@pytest.mark.parametrize("headers, path, want", [
    ({"Host": "evil.example"}, f"/{SECRET}/answers", 403),
    ({"Origin": "https://evil.example"}, f"/{SECRET}/answers", 403),
    ({}, "/wrong/answers", 404),
    ({}, f"/{SECRET}/nope", 404),
    ({"Content-Type": "text/plain"}, f"/{SECRET}/answers", 415),
])
def test_a_refused_post_with_a_body_always_gets_its_answer(base, headers, path, want):
    """The server must read (or drop) the body it refuses: answering and closing on an unread body resets the
    connection on Windows and the client sees ConnectionAbortedError instead of the status (flaky ~1 in 8)."""
    for _ in range(40):
        assert call(f"{base}{path}", b"x" * 20000, headers)[0] == want
