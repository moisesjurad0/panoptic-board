"""«Open in the editor»: the page asks the server to open one document the board links. The browser inside the editor cannot follow an
editor link (it aborts every non-web navigation), so the server spawns the editor itself. It is a process start on this machine: only a
post from the served page or a script, only a path the profile says the board links, and nothing over the tailnet."""
import json

import pytest

from conftest import SECRET, make_client, url

LINKED = "D:/docs/propuesta.html"


class FakeOpener:
    """The EditorOpener port: opens only what the board data it is handed links, and records what it opened."""

    def __init__(self):
        self.opened, self.seen = [], []

    def open(self, path, data) -> bool:
        board = json.loads(data)
        self.seen.append(board)
        if path not in board.get("docs", []):
            return False
        self.opened.append(path)
        return True


@pytest.fixture
def opener(stack):
    stack["board"].data = {**stack["board"].data, "docs": [LINKED, "ai/notas/x.md"]}
    return FakeOpener()


def test_a_linked_document_is_handed_to_the_opener_with_the_board_being_served(stack, opener):
    r = make_client(stack, opener=opener).post(url("/api/v1/abrir"), json={"path": LINKED})
    assert r.status_code == 200 and r.json() == {"abierto": True}
    assert opener.opened == [LINKED] and opener.seen[0]["docs"] == [LINKED, "ai/notas/x.md"]


def test_a_path_the_board_does_not_link_is_a_403(stack, opener):
    r = make_client(stack, opener=opener).post(url("/api/v1/abrir"), json={"path": "D:/docs/otra.html"})
    assert r.status_code == 403 and opener.opened == []


@pytest.mark.parametrize("path", ["D:/docs/../secret.txt", "ai/../../x.md", "./ai/notas/x.md", "\\\\host\\share\\x.md", "//host/share/x.md",
                                  "D:\\docs\\..\\x", "", "D:/docs/a\x00b.html", "x" * 2000, "C:x.md", "file:///D:/docs/propuesta.html"])
def test_traversal_unc_and_odd_paths_never_reach_the_opener(stack, opener, path):
    r = make_client(stack, opener=opener).post(url("/api/v1/abrir"), json={"path": path})
    assert r.status_code == 403 and opener.seen == []


@pytest.mark.parametrize("body", [{"p": LINKED}, {"path": 7}, {"path": None}, [LINKED], "x"])
def test_a_body_without_a_path_string_is_refused(stack, opener, body):
    r = make_client(stack, opener=opener).post(url("/api/v1/abrir"), json=body)
    assert r.status_code in (400, 403) and opener.seen == []


def test_a_deeply_nested_body_is_a_400_not_a_500(stack, opener):
    r = make_client(stack, opener=opener).post(url("/api/v1/abrir"), content="[" * 5000,
                                               headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and opener.seen == []


def test_only_a_post_opens_anything(stack, opener):
    c = make_client(stack, opener=opener)
    r = c.get(url(f"/api/v1/abrir?path={LINKED}"))
    assert r.status_code == 405 and "POST" in r.headers.get("allow", "")
    assert opener.seen == []


def test_a_cross_site_request_is_refused(stack, opener):
    c = make_client(stack, opener=opener)
    evil = c.post(url("/api/v1/abrir"), json={"path": LINKED}, headers={"Origin": "http://evil.example"})
    other_port = c.post(url("/api/v1/abrir"), json={"path": LINKED}, headers={"Origin": "http://127.0.0.1:9999"})
    fetched = c.post(url("/api/v1/abrir"), json={"path": LINKED}, headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"})
    assert (evil.status_code, other_port.status_code, fetched.status_code) == (403, 403, 403)
    assert opener.seen == []


def test_the_served_page_may_ask(stack, opener):
    c = make_client(stack, opener=opener)
    r = c.post(url("/api/v1/abrir"), json={"path": LINKED},
               headers={"Origin": "http://127.0.0.1:41234", "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors"})
    assert r.status_code == 200 and opener.opened == [LINKED]


def test_the_tailnet_never_opens_anything(stack, opener):
    c = make_client(stack, remote=True, peer="100.64.0.77", opener=opener)
    assert c.post(url("/api/v1/abrir"), json={"path": LINKED}).status_code in (404, 405)
    assert opener.seen == []


def test_without_an_opener_the_route_does_not_exist(stack):
    assert make_client(stack).post(url("/api/v1/abrir"), json={"path": LINKED}).status_code == 404


def test_the_wrong_secret_is_the_gate_404(stack, opener):
    r = make_client(stack, opener=opener).post(f"/{'t' * 43}/api/v1/abrir", json={"path": LINKED})
    assert r.status_code == 404 and opener.seen == []
