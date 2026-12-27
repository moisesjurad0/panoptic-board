"""The files a profile hands to the page beside it (history days, usage figures, document previews): read-only, behind the same Gate,
and only what the profile's own lookup returns; a path that tries to leave its folder never reaches the profile."""
import pytest

from panoptic_board.application.ports import Asset

from conftest import SECRET, make_client, url


class FakeAssets:
    def __init__(self):
        self.asked = []

    def lookup(self, name):
        self.asked.append(name)
        if name == "historial/2026-12-14.js":
            return Asset(b"window.__HIST_DIA['2026-12-14']={};", "application/javascript; charset=utf-8")
        if name == "vista/ai/doc.md.html":
            return Asset(b"<html>preview</html>", "text/html; charset=utf-8", headers={"Content-Security-Policy": "default-src 'none'; script-src https://cdn.example"})
        return None


def test_a_profile_asset_is_served_with_its_type_and_the_hardening_headers(stack):
    c = make_client(stack, assets=FakeAssets())
    r = c.get(url("/historial/2026-12-14.js"))
    assert r.status_code == 200 and r.content.startswith(b"window.__HIST_DIA")
    assert r.headers["content-type"].startswith("application/javascript") and r.headers["x-content-type-options"] == "nosniff"
    assert "no-" in r.headers["cache-control"]
    assert c.head(url("/historial/2026-12-14.js")).status_code == 200


def test_an_asset_may_bring_its_own_policy(stack):
    r = make_client(stack, assets=FakeAssets()).get(url("/vista/ai/doc.md.html"))
    assert r.status_code == 200 and "cdn.example" in r.headers["content-security-policy"]


def test_a_name_the_profile_does_not_know_is_the_empty_404(stack):
    c = make_client(stack, assets=FakeAssets())
    missing = c.get("/not/a/route/at/all")
    got = c.get(url("/historial/1999-01-01.js"))
    assert (got.status_code, got.content) == (missing.status_code, missing.content) == (404, b"")


@pytest.mark.parametrize("name", ["historial/../../etc/passwd", "historial/%2e%2e/secret", "historial/..%2f..%2fx", "historial\\..\\x", "vista//x",
                                  "vista/ai/%00.md.html", "/etc/passwd", "historial/" + "a" * 400, "historial/.hidden", "C:/Windows/win.ini"])
def test_a_path_that_tries_to_leave_its_folder_never_reaches_the_profile(stack, name):
    assets = FakeAssets()
    r = make_client(stack, assets=assets).get(url("/" + name))
    assert r.status_code == 404 and r.content == b"" and assets.asked == []


def test_assets_obey_the_gate_secret_host_and_verb(stack):
    c = make_client(stack, assets=FakeAssets())
    assert c.get("/historial/2026-12-14.js").status_code == 404                    # no secret
    assert c.get("/x" * 1 + SECRET[1:] + "/historial/2026-12-14.js").status_code == 404
    assert c.post(url("/historial/2026-12-14.js"), json={}).status_code in (404, 405)
    assert make_client(stack, remote=True, peer="100.64.0.77", assets=FakeAssets()).post(url("/historial/2026-12-14.js"), json={}).status_code == 405
    assert c.get(url("/historial/2026-12-14.js"), headers={"host": "evil.example"}).status_code == 403


def test_without_a_profile_source_no_asset_exists(stack):
    assert make_client(stack).get(url("/historial/2026-12-14.js")).status_code == 404


def test_the_named_routes_still_win_over_the_asset_route(stack):
    r = make_client(stack, assets=FakeAssets()).get(url("/api/v1/chats/index"))
    assert r.status_code == 200


class BoardAwareAssets(FakeAssets):
    """A profile that lets only what the board links be previewed: the server tells it which board answer it is serving."""
    def __init__(self):
        super().__init__()
        self.boards = []

    def see_board(self, snapshot):
        self.boards.append(snapshot.version if snapshot is not None else None)


def test_the_source_is_told_which_board_answer_the_server_serves_before_it_is_asked_for_a_file(stack):
    assets = BoardAwareAssets()
    c = make_client(stack, assets=assets)
    assert c.get(url("/vista/ai/doc.md.html")).status_code == 200
    assert assets.boards == [stack["service"].get().version]
    assert c.get(url("/vista/ai/unknown.md.html")).status_code == 404 and len(assets.boards) == 2


def test_a_source_that_does_not_care_about_the_board_is_not_asked(stack):
    assert make_client(stack, assets=FakeAssets()).get(url("/vista/ai/doc.md.html")).status_code == 200


def test_when_the_board_is_unavailable_the_source_is_told_there_is_none_so_it_can_stop_serving_what_the_last_one_linked(stack, monkeypatch):
    from panoptic_board.application.queries.board import BoardUnavailable

    def down():
        raise BoardUnavailable("down")
    assets = BoardAwareAssets()
    c = make_client(stack, assets=assets)
    assert c.get(url("/vista/ai/doc.md.html")).status_code == 200
    monkeypatch.setattr(stack["service"], "get", down)
    c.get(url("/vista/ai/doc.md.html"))
    assert assets.boards[-1] is None, "fail closed: the source learns that no board is being served"


class SelectiveAssets(BoardAwareAssets):
    """A source that says which names need the board: the history days and the usage figures do not."""
    def __init__(self, answer=False):
        super().__init__()
        self.answer, self.asked_needs = answer, []

    def needs_board(self, name):
        self.asked_needs.append(name)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer(name) if callable(self.answer) else self.answer


def _count_board_reads(stack, monkeypatch):
    reads = []
    real = stack["service"].get
    monkeypatch.setattr(stack["service"], "get", lambda: reads.append(1) or real())
    return reads


def test_a_name_that_does_not_need_the_board_is_served_without_recomputing_it(stack, monkeypatch):
    reads, assets = _count_board_reads(stack, monkeypatch), SelectiveAssets(False)
    r = make_client(stack, assets=assets).get(url("/historial/2026-12-14.js"))
    assert r.status_code == 200 and reads == [] and assets.boards == [] and assets.asked_needs == ["historial/2026-12-14.js"]


def test_a_name_that_needs_the_board_still_learns_which_board_this_is(stack, monkeypatch):
    reads, assets = _count_board_reads(stack, monkeypatch), SelectiveAssets(lambda name: name.startswith("vista/"))
    c = make_client(stack, assets=assets)
    assert c.get(url("/historial/2026-12-14.js")).status_code == 200 and reads == []
    assert c.get(url("/vista/ai/doc.md.html")).status_code == 200 and len(reads) == 1 and len(assets.boards) == 1


def test_a_source_that_cannot_say_or_fails_saying_gets_the_board_as_before(stack, monkeypatch):
    reads = _count_board_reads(stack, monkeypatch)
    for answer in (True, RuntimeError("cannot tell"), None):          # yes, an error and a non-answer all fail closed
        before = len(reads)
        assets = SelectiveAssets(answer)
        assert make_client(stack, assets=assets).get(url("/vista/ai/doc.md.html")).status_code == 200
        assert len(reads) == before + 1 and len(assets.boards) == 1, answer


def test_a_name_that_does_not_need_the_board_is_served_even_when_the_board_is_down(stack, monkeypatch):
    from panoptic_board.application.queries.board import BoardUnavailable

    def down():
        raise BoardUnavailable("down")
    monkeypatch.setattr(stack["service"], "get", down)
    assets = SelectiveAssets(False)
    assert make_client(stack, assets=assets).get(url("/historial/2026-12-14.js")).status_code == 200 and assets.boards == []
