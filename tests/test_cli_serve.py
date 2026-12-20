"""`panoptic-board serve --profile …` builds the new server; without `--profile` the single-board server is untouched."""
import json

import pytest
from fastapi.testclient import TestClient

from panoptic_board import cli, composition, profiles
from panoptic_board.application.queries.board import BoardService
from panoptic_board.interface.http import security, serve
from panoptic_board.tray import FileAnswerTray

from feedkit import feed_text


@pytest.fixture
def setup(tmp_path):
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    for n in (1, 2, 3):
        (feeds / f"feed-{n}.md").write_text(feed_text(n, body=f"mensaje {n} tailscale"), encoding="utf-8")
    opts = ["--profile", "generic", "--feeds", str(feeds), "--db", str(tmp_path / "x.sqlite"), "--settings", str(tmp_path / "s.json")]
    composition.build_indexer(profiles.load("generic", feeds=feeds, db=tmp_path / "x.sqlite")).run()
    return tmp_path, opts


def run(capsys, *argv):
    code = cli.main([*argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_print_link_makes_the_settings_and_prints_the_local_address(setup, capsys):
    tmp, opts = setup
    code, out, _ = run(capsys, "serve", *opts, "--print-link")
    settings = json.loads((tmp / "s.json").read_text(encoding="utf-8"))
    assert code == 0 and out.strip() == f"http://127.0.0.1:{settings['port']}/{settings['secret']}/"


def test_the_new_server_never_touches_the_settings_of_the_old_one(setup, capsys):
    tmp, opts = setup
    old = tmp / "old.json"
    old.write_text('{"port": 58839, "secret": "' + "q" * 43 + '"}\n', encoding="utf-8")
    before = old.read_bytes()
    run(capsys, "serve", *opts, "--print-link")
    assert old.read_bytes() == before


def test_the_default_settings_file_is_named_after_the_profile_and_lives_in_the_data_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PANOPTIC_BOARD_DATA", str(tmp_path / "data"))
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    run(capsys, "serve", "--profile", "generic", "--feeds", str(feeds), "--db", str(tmp_path / "x.sqlite"), "--print-link")
    assert (tmp_path / "data" / "generic-server.json").is_file()


def test_serve_starts_the_new_server_with_the_loopback_listener_only_by_default(setup, monkeypatch, capsys):
    _, opts = setup
    seen = {}
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(build=build, listeners=listeners, kw=kw))
    code, out, _ = run(capsys, "serve", *opts)
    assert code == 0 and [(l.bind, l.remote) for l in seen["listeners"]] == [("127.0.0.1", False)]
    assert "/<secret>/" in out and "settings" in out
    link = f"/{serve.load_or_create(opts[opts.index('--settings') + 1]).secret}/"
    assert link not in out, "the secret must not be printed on a normal start"


def test_remote_adds_one_tailscale_listener_on_the_same_port(setup, monkeypatch, capsys):
    _, opts = setup
    seen = {}
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(listeners=listeners))
    monkeypatch.setattr("panoptic_board.interface.http.tailscale.magicdns_name", lambda *a, **k: "mac.tail1.ts.net")
    code, _, _ = run(capsys, "serve", *opts, "--remote", "100.64.0.9")
    local, far = seen["listeners"]
    assert code == 0 and far.remote and far.bind == "100.64.0.9" and far.port == local.port and far.names == ("mac.tail1.ts.net",)


def test_the_remote_listener_writes_unless_asked_to_be_read_only(setup, monkeypatch, capsys):
    _, opts = setup
    seen = {}
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(listeners=listeners))
    monkeypatch.setattr("panoptic_board.interface.http.tailscale.magicdns_name", lambda *a, **k: None)
    code, out, _ = run(capsys, "serve", *opts, "--remote", "100.64.0.9")
    assert code == 0 and seen["listeners"][1].read_only is False and "read only" not in out
    code, out, _ = run(capsys, "serve", *opts, "--remote", "100.64.0.9", "--remote-readonly")
    assert code == 0 and seen["listeners"][1].read_only is True and "remote read only" in out


def test_remote_readonly_without_remote_is_a_usage_error(setup, monkeypatch, capsys):
    _, opts = setup
    monkeypatch.setattr(serve, "run_servers", lambda *a, **k: pytest.fail("must not start"))
    code, _, err = run(capsys, "serve", *opts, "--remote-readonly")
    assert code == 2 and "--remote" in err


def test_a_remote_address_that_is_not_tailscale_is_refused(setup, monkeypatch, capsys):
    _, opts = setup
    monkeypatch.setattr(serve, "run_servers", lambda *a, **k: pytest.fail("must not start"))
    code, _, err = run(capsys, "serve", *opts, "--remote", "192.168.1.5")
    assert code == 2 and "tailscale" in err.lower()


def test_without_a_profile_serve_is_still_the_single_board_server(tmp_path, monkeypatch, capsys):
    board = tmp_path / "board.json"
    assert cli.main(["--board", str(board), "init", "--title", "x"]) == 0
    called = {}
    monkeypatch.setattr("panoptic_board.server.serve", lambda path, port: called.update(path=str(path), port=port))
    assert cli.main(["--board", str(board), "serve", "--port", "34567"]) == 0
    assert called == {"path": str(board), "port": 34567}


def test_a_profile_option_reaches_the_profile(setup, monkeypatch, capsys):
    _, opts = setup
    got = {}
    real = profiles.load

    def spy(name, **options):
        got.update(options)
        return real(name, **options)
    monkeypatch.setattr(profiles, "load", spy)
    monkeypatch.setattr(serve, "run_servers", lambda *a, **k: None)
    run(capsys, "serve", *opts, "--profile-option", "build_dir=/x/y", "--profile-option", "outbox=/z")
    assert got["build_dir"] == "/x/y" and got["outbox"] == "/z"


def test_a_malformed_profile_option_is_a_usage_error(setup, capsys):
    _, opts = setup
    code, _, err = run(capsys, "serve", *opts, "--profile-option", "nokey")
    assert code == 2 and "KEY=VALUE" in err


def test_the_composition_wires_the_profile_into_an_app_that_answers(setup):
    tmp, opts = setup
    feeds = tmp / "feeds"
    profile = profiles.load("generic", feeds=feeds, db=tmp / "x.sqlite")
    composition.build_indexer(profile).run()
    listener = security.Listener(bind="127.0.0.1", port=40000)
    app = composition.build_http_app(profile, secret="s" * 43, listener=listener)
    client = TestClient(app, base_url="http://127.0.0.1:40000", raise_server_exceptions=False)
    assert client.get("/" + "s" * 43 + "/api/v1/health").json()["watermarks"]["messages"] == 3
    assert client.get("/" + "s" * 43 + "/api/v1/board").status_code == 404      # the generic profile has no board source


def test_a_profile_with_a_board_source_serves_it_through_the_cache(setup):
    tmp, _ = setup

    class Board:
        def fingerprint(self):
            return "v1"

        def compute(self, now):
            return {"hola": now}
    feeds = tmp / "feeds"
    base = profiles.load("generic", feeds=feeds, db=tmp / "x.sqlite")
    profile = profiles.Profile(name="p", db_path=base.db_path, message_source=base.message_source, board=Board())
    composition.build_indexer(profile).run()
    app = composition.build_http_app(profile, secret="s" * 43, listener=security.Listener(bind="127.0.0.1", port=40000))
    client = TestClient(app, base_url="http://127.0.0.1:40000")
    assert client.get("/" + "s" * 43 + "/api/v1/board").json()["data"]["hola"]


def test_the_file_tray_is_the_old_tray_behind_the_port(tmp_path):
    tray = FileAnswerTray(tmp_path / "board.answers.jsonl")
    assert tray.enqueue("abcdefgh12", "API-INDEX", "hola", "2026-12-14 10:00") is True
    assert tray.enqueue("abcdefgh12", "API-INDEX", "hola", "2026-12-14 10:00") is False
    assert tray.states()["abcdefgh12"]["state"] == "queued"
    with pytest.raises(ValueError):
        tray.enqueue("x", "API-INDEX", "hola", "2026-12-14 10:00")


# ---------------------------------------------------------------- F4: the live stream and the page the server serves
class _Board:
    def fingerprint(self):
        return "v1"

    def compute(self, now):
        return {"hola": now}


class _Page:
    def render(self, data, *, version, base):
        return f"<html><body>{version}|{base}</body></html>"


def _live_profile(tmp):
    base = profiles.load("generic", feeds=tmp / "feeds", db=tmp / "x.sqlite")
    return profiles.Profile(name="p", db_path=base.db_path, message_source=base.message_source, board=_Board(), page=_Page())


def test_the_composition_serves_the_profile_page_and_shares_one_bus(setup):
    tmp, _ = setup
    profile = _live_profile(tmp)
    composition.build_indexer(profile).run()
    parts = composition.build_http_parts(profile)
    assert parts.bus is not None and parts.page is profile.page
    app = composition.build_http_app(profile, secret="s" * 43, listener=security.Listener(bind="127.0.0.1", port=40000), parts=parts)
    client = TestClient(app, base_url="http://127.0.0.1:40000")
    r = client.get("/" + "s" * 43 + "/")
    assert r.status_code == 200 and "v1|http://127.0.0.1:40000/" in r.text and "EventSource" in r.text


def test_serve_runs_a_watch_for_the_board_and_one_for_the_chats_and_closes_the_bus_on_stop(setup, monkeypatch, capsys):
    tmp, opts = setup
    seen = {}
    monkeypatch.setattr(cli, "_profile", lambda args: _live_profile(tmp))
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(kw=kw))
    code, _, _ = run(capsys, "serve", *opts)
    assert code == 0 and len(seen["kw"]["tasks"]) == 2 and len(seen["kw"]["on_stop"]) == 1


def test_the_watches_can_be_turned_off_one_by_one(setup, monkeypatch, capsys):
    tmp, opts = setup
    seen = {}
    monkeypatch.setattr(cli, "_profile", lambda args: _live_profile(tmp))
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(kw=kw))
    run(capsys, "serve", *opts, "--ingest-every", "0")
    assert len(seen["kw"]["tasks"]) == 1
    run(capsys, "serve", *opts, "--ingest-every", "0", "--refresh-every", "0")
    assert len(seen["kw"]["tasks"]) == 0


def test_the_framing_option_reaches_the_page(setup, monkeypatch, capsys):
    tmp, opts = setup
    seen = {}
    monkeypatch.setattr(cli, "_profile", lambda args: _live_profile(tmp))
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: seen.update(build=build, listeners=listeners))
    run(capsys, "serve", *opts, "--framing", "none")
    client = TestClient(seen["build"](seen["listeners"][0]), base_url=f"http://127.0.0.1:{seen['listeners'][0].port}")
    secret = serve.load_or_create(opts[opts.index("--settings") + 1]).secret
    assert client.get(f"/{secret}/").headers["x-frame-options"] == "DENY"


def test_an_unknown_framing_is_a_usage_error(setup, capsys):
    _, opts = setup
    with pytest.raises(SystemExit):
        cli.main(["serve", *opts, "--framing", "whatever"])


def test_run_servers_calls_what_must_happen_on_stop(monkeypatch):
    calls = []

    class Srv:
        should_exit = False

        def run(self):
            calls.append("ran")

    monkeypatch.setattr(serve, "make_server", lambda app, listener: Srv())
    serve.run_servers(lambda listener: None, [security.Listener(bind="127.0.0.1", port=40000)], on_stop=[lambda: calls.append("stopped")])
    assert calls == ["ran", "stopped"]


# ---------------------------------------------------------------- the server's own log: under pythonw there is no console, so a stopped server must leave a trace
def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_serve_writes_a_start_and_a_stop_line_to_its_log_and_never_the_secret(setup, monkeypatch, capsys):
    tmp, opts = setup
    log = tmp / "logs" / "servidor.log"
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: None)
    code, _, _ = run(capsys, "serve", *opts, "--log", str(log))
    secret = json.loads((tmp / "s.json").read_text(encoding="utf-8"))["secret"]
    rows = lines(log)
    assert code == 0 and [r["msg"] for r in rows] == ["start", "stop"] and rows[0]["profile"] == "generic" and rows[0]["pid"] > 0
    assert secret not in log.read_text(encoding="utf-8") and all({"ts", "level", "msg"} <= set(r) for r in rows)


def test_a_server_that_dies_with_an_error_leaves_the_error_in_the_log_too(setup, monkeypatch, capsys):
    tmp, opts = setup
    log = tmp / "servidor.log"

    def boom(build, listeners, **kw):
        raise RuntimeError("port taken")
    monkeypatch.setattr(serve, "run_servers", boom)
    with pytest.raises(RuntimeError):
        run(capsys, "serve", *opts, "--log", str(log))
    rows = lines(log)
    assert [r["msg"] for r in rows] == ["start", "crash"] and "port taken" in rows[1]["error"]


def test_the_log_rotates_so_it_never_grows_without_bound(tmp_path):
    from panoptic_board.infrastructure.logbook import Logbook
    book = Logbook(tmp_path / "s.log", max_bytes=2000, keep=2)
    for i in range(200):
        book.event("info", "tick", n=i, pad="x" * 40)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["s.log", "s.log.1", "s.log.2"] and all(p.stat().st_size < 4000 for p in tmp_path.iterdir())


def test_a_log_that_cannot_be_written_never_stops_the_server(tmp_path):
    from panoptic_board.infrastructure.logbook import Logbook
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    Logbook(blocker / "inside" / "s.log").event("info", "start")          # the folder cannot exist: nothing is raised


def test_the_chat_recheck_is_an_option_and_defaults_to_five_minutes(setup, monkeypatch, capsys):
    _, opts = setup
    seen = {}
    monkeypatch.setattr(cli, "_ingest_task", lambda composition, profile, bus, cadence, busy, **kw: seen.update(kw) or (lambda stop: None))
    monkeypatch.setattr(serve, "run_servers", lambda build, listeners, **kw: None)
    run(capsys, "serve", *opts)
    assert seen["recheck"] == 300.0
    run(capsys, "serve", *opts, "--ingest-recheck", "60")
    assert seen["recheck"] == 60.0


def test_what_uvicorn_warns_goes_to_the_server_log_when_there_is_one(tmp_path):
    import logging
    from panoptic_board.infrastructure.logbook import Logbook, LogbookHandler
    book = Logbook(tmp_path / "s.log")
    logger = logging.getLogger("uvicorn.error.test")
    handler = LogbookHandler(book)
    logger.addHandler(handler)
    try:
        logger.warning("Invalid HTTP request received.")
        logger.info("noise below the level")
    finally:
        logger.removeHandler(handler)
    rows = lines(tmp_path / "s.log")
    assert [(r["level"], r["text"]) for r in rows] == [("warning", "Invalid HTTP request received.")]
