"""The security contract of the HTTP layer, ported from the server that runs today and written as tests first.

Every rule here exists because a browser tab on the same machine, a page on another origin or a device on the wrong
network can reach a local port. The checks run in the order the old server ran them: host, origin, secret, then the verb.
"""
import ipaddress
import json

import pytest

from panoptic_board.interface.http import security

from conftest import PORT, SECRET, make_client, url

HEALTH = url("/api/v1/health")


# ---------------------------------------------------------------- local listener: host, origin, secret
@pytest.mark.parametrize("host", ["evil.example.com", "evil.example.com:41234", "127.0.0.1:1", "localhost", "127.0.0.1.evil.com:41234",
                                  "0.0.0.0:41234", "[::1]:41234", ""])
def test_a_foreign_host_is_refused_even_with_the_right_secret(stack, host):
    client = make_client(stack)
    assert client.get(HEALTH, headers={"Host": host}).status_code == 403


@pytest.mark.parametrize("host", [f"127.0.0.1:{PORT}", f"localhost:{PORT}"])
def test_the_loopback_hosts_are_answered(stack, host):
    assert make_client(stack).get(HEALTH, headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "http://evil.example", "http://127.0.0.1.evil.example",
                                    "http://localhost.evil.example:41234", "https://127.0.0.1", "http://127.0.0.1@evil.example",
                                    "http://[::1]:41234", "ftp://127.0.0.1", "HTTP://EVIL.EXAMPLE"])
def test_a_foreign_origin_is_refused(local, origin):
    assert local.get(HEALTH, headers={"Origin": origin}).status_code == 403


@pytest.mark.parametrize("origin", [None, "null", "file://", f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}", "http://127.0.0.1", "http://localhost:3000"])
def test_a_file_page_a_script_and_a_loopback_page_are_answered(local, origin):
    headers = {} if origin is None else {"Origin": origin}
    assert local.get(HEALTH, headers=headers).status_code == 200


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_only_the_origin_of_the_host_it_was_reached_on_may_read_the_answer(stack, name):
    origin = f"http://{name}:{PORT}"
    response = make_client(stack).get(HEALTH, headers={"Host": f"{name}:{PORT}", "Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin and "Origin" in response.headers["vary"]


@pytest.mark.parametrize("host, origin", [("127.0.0.1", "localhost"), ("localhost", "127.0.0.1")])
def test_the_other_loopback_name_is_answered_but_never_allowed_to_read(stack, host, origin):
    """F3 verifier: `localhost:p` got CORS when the page was reached on `127.0.0.1:p`. The origin must be the Host."""
    response = make_client(stack).get(HEALTH, headers={"Host": f"{host}:{PORT}", "Origin": f"http://{origin}:{PORT}"})
    assert response.status_code == 200 and "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("origin", ["null", "file://", "http://127.0.0.1", "http://localhost:3000", f"http://127.0.0.1:{PORT + 1}"])
def test_an_origin_that_is_not_the_served_one_is_answered_but_never_allowed_to_read(local, origin):
    response = local.get(HEALTH, headers={"Origin": origin})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_a_foreign_origin_gets_no_cors_headers_at_all(local):
    response = local.get(HEALTH, headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("path", ["/api/v1/health", "/", "/not-the-secret/api/v1/health", f"/{SECRET}x/api/v1/health",
                                  f"/{SECRET[:-1]}/api/v1/health", f"/x{SECRET}/api/v1/health", "/docs", "/openapi.json", "/redoc"])
def test_without_the_secret_there_is_nothing_to_find(local, path):
    assert local.get(path).status_code == 404


def test_a_wrong_secret_and_no_secret_answer_the_same_bytes(local):
    a, b = local.get("/api/v1/health"), local.get("/" + "z" * 43 + "/api/v1/health")
    assert (a.status_code, a.content) == (b.status_code, b.content) == (404, a.content)


def test_the_host_is_checked_before_the_secret(local):
    assert local.get("/api/v1/health", headers={"Host": "evil.example.com"}).status_code == 403


def test_the_documentation_routes_do_not_exist_even_under_the_secret(local):
    for route in ("/docs", "/redoc", "/openapi.json"):
        assert local.get(url(route)).status_code == 404


def test_every_answer_carries_the_hardening_headers(local):
    for response in (local.get(HEALTH), local.get(url("/nope")), local.get("/nada")):
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cache-control"] == "no-store"


# ---------------------------------------------------------------- posts: json only, small, same origin
def post(client, body=b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"hola"}', ctype="application/json", **kw):
    headers = {"Content-Type": ctype, **kw.pop("headers", {})}
    return client.post(url("/api/v1/answers"), content=body, headers=headers, **kw)


def test_a_json_post_is_taken_into_the_tray(stack, local):
    response = post(local)
    assert response.status_code == 200 and response.json() == {"estado": "en_cola", "nuevo": True}
    assert "abcdefgh12" in stack["tray"].rows
    assert post(local).json() == {"estado": "en_cola", "nuevo": False}


@pytest.mark.parametrize("ctype", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data", "text/html", ""])
def test_a_post_that_is_not_json_is_unsupported(stack, local, ctype):
    assert post(local, ctype=ctype).status_code == 415
    assert stack["tray"].rows == {}


def test_a_json_charset_parameter_is_fine(local):
    assert post(local, ctype="application/json; charset=utf-8").status_code == 200


def test_a_body_over_16_kb_is_refused_by_its_declared_size(stack, local):
    response = post(local, body=json.dumps({"msg_id": "abcdefgh12", "fila": "API-INDEX", "texto": "x" * 17_000}).encode())
    assert response.status_code == 413 and stack["tray"].rows == {}


def test_a_body_over_16_kb_is_refused_even_when_nobody_declares_its_size(stack, local):
    def chunks():
        for _ in range(6):
            yield b" " * 4096
        yield b"{}"
    assert post(local, body=chunks()).status_code == 413 and stack["tray"].rows == {}


def test_a_body_of_exactly_16_kb_still_passes_the_size_gate(local):
    head = b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"y"}'
    body = head + b" " * (16 * 1024 - len(head))
    assert len(body) == 16 * 1024 and post(local, body=body).status_code == 200


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b'{"msg_id": 1}', b'{"msg_id":"abcdefgh12","fila":"no way","texto":"x"}'])
def test_a_bad_post_is_a_400_and_writes_nothing(stack, local, body):
    assert post(local, body=body).status_code == 400 and stack["tray"].rows == {}


def test_a_post_from_a_foreign_origin_never_reaches_the_tray(stack, local):
    assert post(local, headers={"Origin": "https://evil.example"}).status_code == 403
    assert stack["tray"].rows == {}


def test_a_post_with_a_foreign_host_never_reaches_the_tray(stack, local):
    assert post(local, headers={"Host": "evil.example.com"}).status_code == 403 and stack["tray"].rows == {}


def test_a_post_to_an_unknown_route_is_a_404(local):
    assert local.post(url("/api/v1/nothing"), content=b"{}", headers={"Content-Type": "application/json"}).status_code == 404


def test_other_verbs_on_the_data_routes_are_not_allowed(local):
    for verb in ("put", "delete", "patch"):
        assert getattr(local, verb)(url("/api/v1/board")).status_code == 405


def test_the_preflight_of_the_json_post_is_answered_for_the_served_origin(local):
    response = local.options(url("/api/v1/answers"), headers={"Origin": f"http://127.0.0.1:{PORT}", "Access-Control-Request-Method": "POST"})
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == f"http://127.0.0.1:{PORT}"
    assert response.headers["access-control-allow-private-network"] == "true"
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("origin", ["null", "file://", "http://localhost:3000"])
def test_the_preflight_of_any_other_local_origin_grants_nothing(local, origin):
    response = local.options(url("/api/v1/answers"), headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert response.status_code == 204
    assert not [h for h in response.headers if h.startswith("access-control-")]


def test_the_preflight_of_a_foreign_origin_is_refused(local):
    assert local.options(url("/api/v1/answers"), headers={"Origin": "https://evil.example"}).status_code == 403


def test_the_old_names_of_the_tray_answer_like_the_new_ones(stack, local):
    sent = local.post(url("/respuestas"), content=b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"hola"}',
                      headers={"Content-Type": "application/json"})
    assert sent.status_code == 200 and sent.json()["nuevo"] is True
    assert "abcdefgh12" in local.get(url("/envios")).json() and "abcdefgh12" in local.get(url("/api/v1/answers")).json()


# ---------------------------------------------------------------- the remote (tailnet) listener: reads and writes; `--remote-readonly` only reads
def test_only_a_tailnet_peer_is_answered(stack):
    for peer in ("192.168.1.5", "127.0.0.1", "10.0.0.2", "100.128.0.1", "100.63.255.255", "8.8.8.8", "::1", "not-an-ip"):
        client = make_client(stack, remote=True, peer=peer)
        assert client.get(HEALTH).status_code == 403, peer
    for peer in ("100.64.0.1", "100.100.100.100", "100.127.255.254"):
        assert make_client(stack, remote=True, peer=peer).get(HEALTH).status_code == 200, peer


def test_the_remote_host_must_be_the_tailscale_address_or_the_magicdns_name(stack):
    ok = make_client(stack, remote=True, peer="100.64.0.77", names=("mac.tail1234.ts.net",))
    assert ok.get(HEALTH).status_code == 200
    assert ok.get(HEALTH, headers={"Host": f"mac.tail1234.ts.net:{PORT}"}).status_code == 200
    for host in ("evil.example.com", f"evil.example.com:{PORT}", f"127.0.0.1:{PORT}", f"100.64.0.10:{PORT}", "mac.tail1234.ts.net"):
        assert ok.get(HEALTH, headers={"Host": host}).status_code == 403, host


def test_the_remote_listener_has_the_same_secret_path(remote):
    assert remote.get("/api/v1/health").status_code == 404
    assert remote.get(f"/{SECRET}x/api/v1/health").status_code == 404


def test_the_remote_origin_must_be_that_same_host(remote):
    assert remote.get(HEALTH, headers={"Origin": f"http://100.64.0.9:{PORT}"}).status_code == 200
    for origin in ("null", "file://", f"http://127.0.0.1:{PORT}", "https://evil.example", f"http://100.64.0.9:{PORT + 1}"):
        assert remote.get(HEALTH, headers={"Origin": origin}).status_code == 403, origin


@pytest.mark.parametrize("verb", ["post", "put", "delete", "patch"])
def test_the_read_only_remote_listener_never_writes(stack, remote_ro, verb):
    kw = {"content": b'{"msg_id":"abcdefgh12","fila":"API-INDEX","texto":"hola"}', "headers": {"Content-Type": "application/json"}}
    assert remote_ro.request(verb.upper(), url("/api/v1/answers"), **kw).status_code == 405
    assert stack["tray"].rows == {}


def test_a_remote_post_from_a_stranger_is_a_403_not_a_405(stack):
    stranger = make_client(stack, remote=True, peer="192.168.1.5")
    assert stranger.post(url("/api/v1/answers"), content=b"{}", headers={"Content-Type": "application/json"}).status_code == 403


def test_the_remote_listener_reads_the_board(remote):
    assert remote.get(url("/api/v1/board")).status_code == 200


# ---------------------------------------------------------------- where it may listen
@pytest.mark.parametrize("bind", ["0.0.0.0", "::", "", "192.168.1.5", "127.0.0.1", "100.128.0.1", "example.com"])
def test_the_remote_listener_binds_to_one_tailscale_address_only(bind):
    with pytest.raises(ValueError):
        security.Listener(bind=bind, port=PORT, remote=True)


def test_the_local_listener_binds_to_loopback_only():
    security.Listener(bind="127.0.0.1", port=PORT)
    for bind in ("0.0.0.0", "::", "192.168.1.5", "100.64.0.9", "localhost"):
        with pytest.raises(ValueError):
            security.Listener(bind=bind, port=PORT)


def test_the_tailscale_range_is_the_cgnat_block():
    assert security.TAILSCALE_NET == ipaddress.ip_network("100.64.0.0/10")


# ---------------------------------------------------------------- the secret never travels in a log
def test_the_uvicorn_config_binds_loopback_and_keeps_the_access_log_off(stack):
    from panoptic_board.interface.http import serve
    config = serve.uvicorn_config(app=object(), listener=security.Listener(bind="127.0.0.1", port=PORT))
    assert config.host == "127.0.0.1" and config.port == PORT and config.access_log is False


def test_a_real_socket_listens_on_127_0_0_1_and_nowhere_else(stack):
    import threading
    import time
    import urllib.request
    from panoptic_board.interface.http import serve
    from panoptic_board.interface.http.app import create_app

    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    listener = security.Listener(bind="127.0.0.1", port=free)
    app = create_app(secret=SECRET, listener=listener, queries=stack["queries"], board=stack["service"], tray=stack["tray"])
    server = serve.make_server(app, listener)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 10
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        assert server.started
        sockets = [s for srv in server.servers for s in srv.sockets]
        assert {s.getsockname()[0] for s in sockets} == {"127.0.0.1"}
        port = free
        assert sockets[0].getsockname()[1] == free
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/{SECRET}/api/v1/health", timeout=5) as r:
            assert r.status == 200 and json.loads(r.read())["listening"] is True
    finally:
        server.should_exit = True
        thread.join(10)


# ---------------------------------------------------------------- F2 follow-ups (verifier): redirect, tray over the tailnet, HEAD
@pytest.mark.parametrize("path", ["/api/v1/board/", "/api/v1/health/", "/api/v1/chats/index/", "/api/v1/answers/"])
def test_a_trailing_slash_is_a_plain_404_and_never_a_redirect_that_drops_the_secret(local, path):
    response = local.get(url(path), follow_redirects=False)
    assert response.status_code == 404
    assert "location" not in response.headers
    assert SECRET not in response.text


@pytest.mark.parametrize("path", ["/api/v1/answers", "/envios", "/respuestas"])
def test_the_read_only_remote_listener_does_not_show_the_tray(stack, remote_ro, local, path):
    stack["tray"].rows["abcdefgh12"] = {"row": "API-INDEX", "text": "secret words", "state": "queued", "received": "x"}
    gone = remote_ro.get(url(path))
    nothing = remote_ro.get("/api/v1/health")             # the gate's own 404: no secret, nothing to find
    assert (gone.status_code, gone.content) == (nothing.status_code, nothing.content) == (404, nothing.content)
    assert local.get(url("/envios")).status_code == 200            # the local listener still reads its own tray


@pytest.mark.parametrize("path", ["/api/v1/health", "/api/v1/chats/index", "/api/v1/chats/search?q=tailscale", "/api/v1/answers", "/envios"])
def test_head_answers_like_get_without_a_body(local, path):
    got, head = local.get(url(path)), local.head(url(path))
    assert head.status_code == got.status_code == 200
    assert head.content == b""
    assert head.headers["content-type"] == got.headers["content-type"]
    assert head.headers["cache-control"] == "no-store"


def test_head_on_a_missing_route_is_the_same_404_as_get(local):
    assert local.head(url("/api/v1/nothing")).status_code == 404
    assert local.head("/api/v1/health").status_code == 404


# ---------------------------------------------------------------- F3 verifier follow-ups: one 404, and the tray's preflight
@pytest.mark.parametrize("path", ["/api/v1/nothing", "/nada", "/api/v1/board/x"])
def test_a_missing_route_with_the_secret_is_the_very_same_404_as_a_wrong_secret(local, path):
    """The two must be byte for byte the same (status, body and headers): a different body tells the caller which half was wrong."""
    wrong = local.get(f"/{'x' * len(SECRET)}{path}")
    missing = local.get(url(path))
    assert (missing.status_code, missing.content) == (wrong.status_code, wrong.content) == (404, b"")
    assert dict(missing.headers) == dict(wrong.headers)


def test_a_wrong_method_on_a_route_with_the_secret_is_still_a_405_that_names_the_verbs(local):
    assert local.delete(url("/api/v1/health")).status_code == 405


def test_the_preflight_of_the_tray_is_a_404_on_a_read_only_tailnet_and_a_204_here(remote_ro, local):
    """Documented behaviour: the read-only remote listener hides the tray before it looks at the verb, so even OPTIONS is the gate's 404."""
    headers = {"Origin": f"http://100.64.0.9:{PORT}", "Access-Control-Request-Method": "POST"}
    assert remote_ro.options(url("/api/v1/answers"), headers=headers).status_code == 404
    assert local.options(url("/api/v1/answers"), headers={"Origin": f"http://127.0.0.1:{PORT}", "Access-Control-Request-Method": "POST"}).status_code == 204


# ---------------------------------------------------------------- Fetch Metadata: another site may open a page, never pull a file out of it
# A `<script src=".../<secret>/historial/indice.js">` on another site is not stopped by CORS (a script runs, it is not read) and the file
# assigns globals: with the secret, any page could read every chat. The browser says who asks (`Sec-Fetch-Site`) and how (`Sec-Fetch-Mode`).
class _Files:
    def lookup(self, name):
        from panoptic_board.application.ports import Asset
        if name in ("historial/indice.js", "vendor/mermaid.min.js"):
            return Asset(b"window.__X={};", "application/javascript; charset=utf-8")
        return None


def fetched(site, mode, dest):
    return {"Sec-Fetch-Site": site, "Sec-Fetch-Mode": mode, "Sec-Fetch-Dest": dest}


@pytest.fixture
def files(stack):
    return make_client(stack, assets=_Files())


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
@pytest.mark.parametrize("mode, dest", [("no-cors", "script"), ("cors", "empty"), ("no-cors", "image"), ("no-cors", "style"), ("no-cors", "empty")])
@pytest.mark.parametrize("path", ["/historial/indice.js", "/api/v1/health", "/api/v1/chats/index", "/api/v1/board"])
def test_another_site_cannot_pull_a_file_or_an_answer_out_of_the_server(files, site, mode, dest, path):
    assert files.get(url(path), headers=fetched(site, mode, dest)).status_code == 403


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_another_site_cannot_post_even_as_a_navigation(stack, local, site):
    assert post(local, headers=fetched(site, "navigate", "document")).status_code == 403
    assert stack["tray"].rows == {}


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
@pytest.mark.parametrize("dest", ["document", "iframe"])
def test_another_site_may_still_open_a_page_like_the_editor_that_frames_it(files, site, dest):
    """VS Code's Simple Browser frames the page from a webview: that is a cross-site navigation, and it must keep working."""
    assert files.get(url("/historial/indice.js"), headers=fetched(site, "navigate", dest)).status_code == 200
    assert files.head(url("/api/v1/health"), headers=fetched(site, "navigate", dest)).status_code == 200


@pytest.mark.parametrize("site, mode, dest", [("same-origin", "cors", "empty"), ("same-origin", "no-cors", "script"), ("none", "navigate", "document")])
def test_the_page_itself_and_a_typed_address_are_answered(files, site, mode, dest):
    assert files.get(url("/historial/indice.js"), headers=fetched(site, mode, dest)).status_code == 200


def test_a_client_that_sends_no_fetch_metadata_is_answered_as_before(files):
    """curl, the hooks and old browsers send none of these headers."""
    assert files.get(url("/historial/indice.js")).status_code == 200


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_the_renderers_are_exempt_because_a_sandboxed_preview_loads_them_from_an_opaque_origin(files, site):
    assert files.get(url("/vendor/mermaid.min.js"), headers=fetched(site, "no-cors", "script")).status_code == 200


def test_the_exemption_is_the_vendor_folder_and_nothing_that_merely_starts_like_it(files):
    for path in ("/vendorx/mermaid.min.js", "/vendor", "/api/v1/vendor/x", "/vendor/../historial/indice.js"):
        assert files.get(url(path), headers=fetched("cross-site", "no-cors", "script")).status_code != 200, path


def test_the_remote_listener_refuses_another_site_too(stack):
    remote = make_client(stack, remote=True, peer="100.64.0.77", assets=_Files())
    assert remote.get(url("/historial/indice.js"), headers=fetched("cross-site", "no-cors", "script")).status_code == 403
    assert remote.get(url("/historial/indice.js"), headers=fetched("same-origin", "no-cors", "script")).status_code == 200


# ---------------------------------------------------------------- a post: no Origin, or exactly the page the server serves
@pytest.mark.parametrize("origin", ["null", "file://", "http://localhost:3000", f"http://127.0.0.1:{PORT + 1}", "http://127.0.0.1", f"http://localhost:{PORT}"])
def test_a_post_from_any_origin_but_the_served_one_never_reaches_the_tray(stack, local, origin):
    assert post(local, headers={"Origin": origin}).status_code == 403
    assert stack["tray"].rows == {}


@pytest.mark.parametrize("name", ["127.0.0.1", "localhost"])
def test_a_post_from_the_page_the_server_serves_is_taken(stack, name):
    client = make_client(stack, host=f"{name}:{PORT}")
    assert post(client, headers={"Origin": f"http://{name}:{PORT}"}).status_code == 200
    assert "abcdefgh12" in stack["tray"].rows


def test_a_post_without_an_origin_is_taken_like_before(stack, local):
    assert post(local).status_code == 200


# ---------------------------------------------------------------- verifier probes of the Gate (Fetch Metadata and POST Origin), pinned as they behave today
# These ask the Gate itself (no router behind it), so the verdict is the Gate's alone. They pin behaviour; none was written red first.
def _gate_status(method, path, headers):
    import asyncio

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    gate = security.Gate(app, secret=SECRET, listener=security.Listener(bind="127.0.0.1", port=PORT))
    sent = []

    async def send(message):
        if message["type"] == "http.response.start":
            sent.append(message["status"])

    async def receive():
        return {"type": "http.request", "body": b"{}", "more_body": False}

    scope = {"type": "http", "method": method, "path": path, "headers": [(k.lower().encode(), v.encode("latin-1")) for k, v in headers],
             "client": ("127.0.0.1", 5)}
    asyncio.run(gate(scope, receive, send))
    return sent[0]


_HOST = ("Host", f"127.0.0.1:{PORT}")
_JSON = ("Content-Type", "application/json")
_ROOT = f"/{SECRET}"
_FM_CROSS = [("Sec-Fetch-Site", "cross-site"), ("Sec-Fetch-Mode", "no-cors")]


@pytest.mark.parametrize("method, path, headers, expected", [
    ("GET", "/historial/x.js", [_HOST, ("Sec-Fetch-Site", "cross-site")], 403),                                   # mode missing
    ("GET", "/historial/x.js", [_HOST, ("Sec-Fetch-Site", "CROSS-SITE"), ("Sec-Fetch-Mode", "no-cors")], 403),    # value case does not matter
    ("GET", "/", [_HOST, ("Sec-Fetch-Site", "cross-site"), ("Sec-Fetch-Mode", "NAVIGATE")], 200),
    ("OPTIONS", "/", [_HOST, ("Sec-Fetch-Site", "cross-site"), ("Sec-Fetch-Mode", "navigate")], 403),            # only GET/HEAD navigate
    ("GET", "/", [_HOST, ("Sec-Fetch-Site", "cross-site"), ("Sec-Fetch-Mode", "navigate"), ("Sec-Fetch-Mode", "no-cors")], 403),
    ("GET", "/", [_HOST, ("Sec-Fetch-Site", "same-origin"), ("Sec-Fetch-Site", "cross-site")], 403),             # a repeated header is not trusted
    ("GET", "/historial/x.js", [_HOST, ("Sec-Fetch-Site", "none")], 200),
    ("GET", "/historial/x.js", [_HOST, ("Sec-Fetch-Site", "")], 200),
    ("GET", "/vendor/mermaid.min.js", [_HOST, *_FM_CROSS], 200),
    ("GET", "/vendor/../historial/x.js", [_HOST, *_FM_CROSS], 403),
    ("GET", "/vendor/..\\historial/x.js", [_HOST, *_FM_CROSS], 403),
    ("GET", "/vendor", [_HOST, *_FM_CROSS], 403),
    ("GET", "/vendorx/a", [_HOST, *_FM_CROSS], 403),
    ("GET", "/Vendor/a", [_HOST, *_FM_CROSS], 403),                                                               # the exemption is case sensitive
])
def test_the_gate_fetch_metadata_verdicts(method, path, headers, expected):
    assert _gate_status(method, _ROOT + path, headers) == expected


@pytest.mark.parametrize("headers, expected", [
    ([_HOST, _JSON, ("Origin", f"http://127.0.0.1:{PORT}")], 200),
    ([_HOST, _JSON, ("Origin", f"http://localhost:{PORT}")], 403),                                                # the other loopback name
    ([("Host", f"localhost:{PORT}"), _JSON, ("Origin", f"http://localhost:{PORT}")], 200),
    ([("Host", f"LOCALHOST:{PORT}"), _JSON, ("Origin", f"http://localhost:{PORT}")], 200),
    ([_HOST, _JSON, ("Origin", f"http://127.0.0.1:{PORT}/")], 403),                                               # exact match, no trailing slash
    ([_HOST, _JSON, ("Origin", f"HTTP://127.0.0.1:{PORT}")], 403),
    ([_HOST, _JSON, ("Origin", "http://127.0.0.1")], 403),
    ([_HOST, _JSON, ("Origin", "null")], 403),
    ([_HOST, _JSON, ("Origin", "file://")], 403),
    ([_HOST, _JSON, ("Origin", f"http://127.0.0.1:{PORT + 1}")], 403),
    ([_HOST, _JSON, ("Origin", f"http://127.0.0.1:{PORT}"), ("Origin", f"http://127.0.0.1:{PORT}")], 403),       # two Origin headers
    ([_HOST, _JSON, ("Origin", "")], 403),
    ([("Host", f"[::1]:{PORT}"), _JSON, ("Origin", f"http://[::1]:{PORT}")], 403),                                # the listener is not on ::1
    ([_HOST, _JSON, ("Origin", f"http://127.0.0.1:{PORT}"), ("Sec-Fetch-Site", "same-origin"), ("Sec-Fetch-Mode", "cors")], 200),
])
def test_the_gate_post_origin_verdicts(headers, expected):
    assert _gate_status("POST", _ROOT + "/api/v1/answers", headers) == expected


def test_the_gate_origin_checks_do_not_depend_on_the_verb_or_the_secret():
    assert _gate_status("POST", "/wrong/api", [_HOST, _JSON, ("Origin", "http://evil.example")]) == 403
    assert _gate_status("GET", _ROOT + "/api/v1/health", [_HOST, ("Origin", "http://evil.example")]) == 403
    assert _gate_status("GET", _ROOT + "/api/v1/health", [_HOST, ("Origin", "file://")]) == 200
    assert _gate_status("GET", "/nope/api/v1/health", [_HOST, ("Sec-Fetch-Site", "cross-site"), ("Sec-Fetch-Mode", "navigate")]) == 404


# ---------------------------------------------------------------- verifier probes, end to end: every kind of file behind a cross-site script tag
class _Served:
    """What a real asset source answers for these names; everything else does not exist."""
    def lookup(self, name):
        from panoptic_board.application.ports import Asset
        if name in ("vendor/mermaid.min.js", "vendor/marked.min.js"):
            return Asset(b"window.__V={};", "application/javascript; charset=utf-8")
        if name in ("historial/2026-12-15.js", "telemetria/telemetria.js", "servidor-local.js", "vista/a.md.html", "doc/x.html"):
            return Asset(b"window.__X={};", "application/javascript; charset=utf-8")
        return None


_CROSS_SCRIPT = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Dest": "script"}


@pytest.mark.parametrize("path, status", [
    ("/vendor/mermaid.min.js", 200), ("/vendor/marked.min.js", 200),
    ("/vendor//historial/2026-12-15.js", 404), ("/vendor/%2e%2e/historial/2026-12-15.js", 403),
    ("/vendor/mermaid.min.js/../../historial/2026-12-15.js", 403),
    ("/historial/2026-12-15.js", 403), ("/telemetria/telemetria.js", 403), ("/servidor-local.js", 403), ("/vista/a.md.html", 403),
    ("/doc/x.html", 403), ("/api/v1/health", 403)])
def test_a_cross_site_script_tag_gets_the_renderers_and_nothing_else(stack, path, status):
    assert make_client(stack, assets=_Served()).get(url(path), headers=_CROSS_SCRIPT).status_code == status


def test_the_renderers_by_head_and_same_origin_and_never_by_post(stack):
    client = make_client(stack, assets=_Served())
    assert client.head(url("/vendor/mermaid.min.js"), headers=_CROSS_SCRIPT).status_code == 200
    assert client.get(url("/vendor/mermaid.min.js"), headers={"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "no-cors"}).status_code == 200
    posted = client.post(url("/vendor/mermaid.min.js"), json={}, headers={**_CROSS_SCRIPT, "Sec-Fetch-Mode": "cors"})
    assert posted.status_code in (404, 405)


# ---- the address without its last slash: every relative file of the page (where the server is, the vendored scripts) would be asked one
# level up and refused, so the page would show and its «Send» would not work
@pytest.mark.parametrize("remote", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_the_bare_secret_is_sent_to_the_address_with_the_slash(stack, remote, method):
    c = make_client(stack, remote=True, peer="100.64.0.77") if remote else make_client(stack)
    r = c.request(method, f"/{SECRET}?x=1", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == f"/{SECRET}/?x=1"
    assert r.headers["cache-control"] == "no-store"


def test_a_wrong_secret_is_never_redirected(stack):
    r = make_client(stack).get("/not-the-secret", follow_redirects=False)
    assert r.status_code == 404 and "location" not in r.headers
