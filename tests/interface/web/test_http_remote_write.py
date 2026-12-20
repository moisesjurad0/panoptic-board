"""The tailnet listener writes (from a phone) behind the very gate the local one has; `--remote-readonly` keeps it read only.

A write over the tailnet needs everything a local one needs: a tailnet peer, the Host of that listener (its Tailscale address or its
MagicDNS name), the secret in the path, no Origin or exactly `http://<that Host>`, JSON, small, and no cross-site fetch."""
import pytest

from panoptic_board.interface.http import security

from conftest import PORT, SECRET, make_client, url

ANSWER = {"msg_id": "abcdefgh12", "fila": "API-INDEX", "texto": "hola desde el celular"}
HOST = f"100.64.0.9:{PORT}"
NAME = f"mac.tail1234.ts.net:{PORT}"


def test_a_tailnet_peer_answers_a_row_and_the_tray_takes_it(stack, remote):
    for path in ("/api/v1/answers", "/respuestas"):
        stack["tray"].rows.clear()
        r = remote.post(url(path), json=ANSWER, headers={"Origin": f"http://{HOST}"})
        assert r.status_code == 200 and r.json() == {"estado": "en_cola", "nuevo": True}, path
        assert stack["tray"].rows["abcdefgh12"]["text"] == "hola desde el celular"


def test_the_tray_is_visible_to_a_writing_tailnet(stack, remote):
    stack["tray"].rows["abcdefgh12"] = {"row": "API-INDEX", "text": "x", "state": "queued", "received": "t"}
    assert "abcdefgh12" in remote.get(url("/envios")).json()
    assert "abcdefgh12" in remote.get(url("/api/v1/answers")).json()


def test_a_post_by_the_magicdns_name_needs_that_same_name_as_origin(stack):
    named = make_client(stack, remote=True, peer="100.64.0.77", names=("mac.tail1234.ts.net",), host=NAME)
    assert named.post(url("/respuestas"), json=ANSWER, headers={"Origin": f"http://{NAME}"}).status_code == 200
    assert named.post(url("/respuestas"), json={**ANSWER, "msg_id": "zzzzzzzz22"}, headers={"Origin": f"http://{HOST}"}).status_code == 403


def test_a_post_with_no_origin_is_taken_like_a_local_script(stack, remote):
    assert remote.post(url("/respuestas"), json=ANSWER).status_code == 200


@pytest.mark.parametrize("origin", ["null", "file://", "https://evil.example", f"http://127.0.0.1:{PORT}", f"http://100.64.0.9:{PORT + 1}", "http://100.64.0.10:%d" % PORT])
def test_a_post_from_another_origin_is_a_403(stack, remote, origin):
    assert remote.post(url("/respuestas"), json=ANSWER, headers={"Origin": origin}).status_code == 403
    assert stack["tray"].rows == {}


def test_a_post_without_the_secret_or_with_a_wrong_one_is_a_404(stack, remote):
    assert remote.post("/respuestas", json=ANSWER).status_code == 404
    assert remote.post(f"/{SECRET}x/respuestas", json=ANSWER).status_code == 404
    assert stack["tray"].rows == {}


def test_a_post_for_a_foreign_host_or_peer_is_a_403(stack):
    stranger = make_client(stack, remote=True, peer="192.168.1.5")
    assert stranger.post(url("/respuestas"), json=ANSWER).status_code == 403
    tailnet = make_client(stack, remote=True, peer="100.64.0.77")
    assert tailnet.post(url("/respuestas"), json=ANSWER, headers={"Host": f"evil.example:{PORT}"}).status_code == 403
    assert stack["tray"].rows == {}


def test_a_remote_post_must_be_json_and_small(stack, remote):
    assert remote.post(url("/respuestas"), content=b"{}", headers={"Content-Type": "text/plain"}).status_code == 415
    big = {**ANSWER, "texto": "x" * (security.MAX_BODY + 1)}
    assert remote.post(url("/respuestas"), json=big).status_code == 413
    assert stack["tray"].rows == {}


def test_a_cross_site_post_over_the_tailnet_is_a_403(stack, remote):
    for site in ("cross-site", "same-site"):
        r = remote.post(url("/respuestas"), json=ANSWER, headers={"Sec-Fetch-Site": site, "Sec-Fetch-Mode": "cors"})
        assert r.status_code == 403, site
    assert stack["tray"].rows == {}


def test_the_preflight_of_the_served_origin_is_granted_and_a_stranger_gets_nothing(remote):
    ok = remote.options(url("/respuestas"), headers={"Origin": f"http://{HOST}", "Access-Control-Request-Method": "POST"})
    assert ok.status_code == 204 and ok.headers["access-control-allow-origin"] == f"http://{HOST}"
    other = remote.options(url("/respuestas"), headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert other.status_code == 403


@pytest.mark.parametrize("verb", ["put", "delete", "patch"])
def test_the_other_verbs_are_still_refused_on_a_writing_tailnet(remote, verb):
    assert remote.request(verb.upper(), url("/respuestas"), json=ANSWER).status_code == 405


def test_starting_an_editor_on_this_machine_stays_local_even_when_the_tailnet_writes(stack):
    class Opener:
        opened = []

        def open(self, path, data):
            self.opened.append(path)
            return True
    opener = Opener()
    r = make_client(stack, remote=True, peer="100.64.0.77", opener=opener).post(url("/api/v1/abrir"), json={"path": "D:/docs/x.html"})
    assert r.status_code == 405 and opener.opened == []


def test_the_usage_batch_of_the_page_may_be_posted_over_the_tailnet(stack):
    class Usage:
        def append(self, events, now):
            return {"recibidos": len(events)}

        def summary(self, dias, now):
            return {}
    client = make_client(stack, remote=True, peer="100.64.0.77", usage=Usage())
    assert client.post(url("/telemetria"), json={"eventos": [{"k": 1}]}).status_code == 200


# ---- `--remote-readonly`: the old behaviour, still there
def test_a_read_only_remote_refuses_the_answer_with_a_405_and_still_reads(stack, remote_ro):
    assert remote_ro.post(url("/respuestas"), json=ANSWER).status_code in (404, 405)
    assert stack["tray"].rows == {}
    assert remote_ro.get(url("/api/v1/board")).status_code == 200


def test_read_only_is_a_remote_only_setting():
    assert security.Listener(bind="100.64.0.9", port=PORT, remote=True).read_only is False
    assert security.Listener(bind="100.64.0.9", port=PORT, remote=True, read_only=True).read_only is True
    with pytest.raises(ValueError):
        security.Listener(bind="127.0.0.1", port=PORT, read_only=True)
