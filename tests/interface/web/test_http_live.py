"""What a client sees on a real socket: a refusal is always answered, and the server does not say what it is."""
import http.client
import json

import pytest

from conftest import SECRET


def call(port, method, path, body=b"", headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        conn.close()


@pytest.mark.parametrize("headers,expected", [
    ({"Content-Type": "text/plain"}, 415),
    ({"Content-Type": "application/json", "Origin": "https://evil.example"}, 403),
    ({"Content-Type": "application/json"}, 413),
])
def test_a_refused_post_with_a_body_always_gets_its_answer(live, headers, expected):
    port, stack = live
    body = b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"' + b"x" * 20_000 + b'"}'
    for _ in range(15):
        status, _, _ = call(port, "POST", f"/{SECRET}/api/v1/answers", body, headers)
        assert status == expected
    assert stack["tray"].rows == {}


def test_a_refusal_for_a_foreign_host_with_a_body_is_answered_too(live):
    port, _ = live
    for _ in range(10):
        status, _, _ = call(port, "POST", f"/{SECRET}/api/v1/answers", b"{}" * 9000,
                            {"Content-Type": "application/json", "Host": "evil.example.com"})
        assert status == 403


def test_the_server_header_and_the_date_do_not_tell_what_answers(live):
    port, _ = live
    status, body, headers = call(port, "GET", f"/{SECRET}/api/v1/health")
    assert status == 200 and json.loads(body)["listening"] is True
    lowered = {k.lower() for k in headers}
    assert "server" not in lowered


def test_a_post_that_keeps_the_connection_open_still_works_afterwards(live):
    port, stack = live
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    good = b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"hola"}'
    conn.request("POST", f"/{SECRET}/api/v1/answers", b"x" * 20_000, {"Content-Type": "text/plain"})
    assert conn.getresponse().read() is not None
    try:
        conn.request("POST", f"/{SECRET}/api/v1/answers", good, {"Content-Type": "application/json"})
        assert conn.getresponse().status == 200
    except (http.client.HTTPException, ConnectionError):
        conn.close()      # the server may close a connection it refused on; a new one must work
        assert call(port, "POST", f"/{SECRET}/api/v1/answers", good, {"Content-Type": "application/json"})[0] == 200
    assert "abcdefgh12" in stack["tray"].rows
