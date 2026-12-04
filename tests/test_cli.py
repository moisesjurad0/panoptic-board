"""The command line, through its public entry point: exit codes, messages and the file it leaves behind."""
import json
import subprocess

import pytest

from panoptic_board import build, cli, model, store

NOW = ["--now", "2026-03-02 10:00"]


def run(capsys, *argv):
    code = cli.main([*argv])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture
def board(tmp_path, capsys):
    p = tmp_path / "board.json"
    assert run(capsys, "--board", str(p), *NOW, "init", "--title", "Orbit")[0] == 0
    return p


def test_init_creates_an_empty_board(board):
    data = json.loads(board.read_text())
    assert data["title"] == "Orbit" and data["decisions"] == [] and data["version"] == 1


def test_init_refuses_to_overwrite(board, capsys):
    code, _, err = run(capsys, "--board", str(board), *NOW, "init", "--title", "Other")
    assert code == 2 and "already exists" in err
    assert json.loads(board.read_text())["title"] == "Orbit"


def test_init_sample_moves_the_dates_to_today(tmp_path, capsys):
    p = tmp_path / "board.json"
    assert run(capsys, "--board", str(p), "--now", "2026-04-01 09:00", "init", "--sample")[0] == 0
    data = json.loads(p.read_text())
    first = model.find(data, "ORBIT-DB-INDEX")
    assert first["since"] == "2026-03-31"     # one day old on the anchor day, one day old today


def test_add_note_go_close_round_trip(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "add", "--kind", "decision", "--id", "DB-INDEX", "--group", "ORBIT-API",
               "--question", "Add the index?", "--recommendation", "Yes.")[0] == 0
    assert run(capsys, *b, "note", "DB-INDEX", "--text", "Measured.", "--evidence", "run:7")[0] == 0
    assert run(capsys, *b, "go", "DB-INDEX")[0] == 0
    code, out, _ = run(capsys, *b, "close", "DB-INDEX", "--text", "Created.", "--evidence", "pr:12")
    assert code == 0 and "DB-INDEX" in out
    row = model.find(store.load(board), "DB-INDEX")
    assert model.state(row) == "closed" and row["closed"]["evidence"] == ["pr:12"]
    assert store.load(board)["version"] == 5


def test_closing_a_decision_without_evidence_fails_and_writes_nothing(board, capsys):
    b = ["--board", str(board), *NOW]
    run(capsys, *b, "add", "--kind", "decision", "--id", "DB-INDEX", "--group", "G", "--question", "Q?")
    before = board.read_bytes()
    code, _, err = run(capsys, *b, "close", "DB-INDEX", "--text", "done")
    assert code == 2
    assert "needs evidence" in err
    assert board.read_bytes() == before


def test_the_board_line_prints_the_measured_counts(board, capsys):
    b = ["--board", str(board), *NOW]
    run(capsys, *b, "add", "--kind", "action", "--id", "KEY", "--group", "G", "--question", "Rotate.")
    code, out, _ = run(capsys, *b, "line")
    assert code == 0
    assert out.strip() == "0 decisions open, 0 running, 1 actions for you, 0 unread"


def test_card_set_and_inbox_and_docs_read(tmp_path, capsys):
    p = tmp_path / "board.json"
    b = ["--board", str(p), "--now", "2026-03-02 10:00"]
    run(capsys, *b, "init", "--sample")
    assert run(capsys, *b, "card", "set", "ORBIT-DOCS", "--status", "wip", "--note", "Started.")[0] == 0
    assert run(capsys, *b, "inbox", "read", "IN-2026-03-02-a")[0] == 0
    assert run(capsys, *b, "docs", "read", "DOC-RELEASE-PLAN")[0] == 0
    data = store.load(p)
    assert model.find_card(data, "ORBIT-DOCS")["status"] == "wip"
    assert data["inbox"][0]["read"] == "2026-03-02 10:00"
    assert data["docs"][0]["read"] == "2026-03-02 10:00"


def test_unknown_ids_exit_with_a_message(board, capsys):
    code, _, err = run(capsys, "--board", str(board), *NOW, "note", "NOPE", "--text", "x")
    assert code == 2 and "NOPE" in err


def test_build_writes_the_page_next_to_the_board(board, capsys):
    code, out, _ = run(capsys, "--board", str(board), *NOW, "build")
    page = board.with_suffix(".html")
    assert code == 0 and page.exists() and str(page) in out
    assert "<title>Orbit · panoptic-board</title>" in page.read_text()


def test_build_to_a_chosen_output(board, tmp_path, capsys):
    out = tmp_path / "site" / "index.html"
    out.parent.mkdir()
    assert run(capsys, "--board", str(board), *NOW, "build", "--out", str(out))[0] == 0
    assert out.exists()


def test_git_is_off_by_default_and_opt_in(board, capsys):
    repo = board.parent
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True)
    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    b = ["--board", str(board), *NOW]
    run(capsys, *b, "add", "--kind", "action", "--id", "KEY", "--group", "G", "--question", "Rotate.")
    assert subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True).returncode != 0
    assert run(capsys, *b, "--git", "note", "KEY", "--text", "Soon.")[0] == 0
    assert git("log", "--format=%s").stdout.strip() == "chore(board): note KEY"


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert "panoptic-board 0.1.0" in capsys.readouterr().out


def test_shift_dates_moves_dates_and_leaves_other_text_alone():
    value = {"a": "2026-03-02", "b": "2026-03-02 10:00", "c": ["2026-02-28"], "d": "2026-03-02 is a date", "e": 3}
    assert build.shift_dates(value, 2) == {"a": "2026-03-04", "b": "2026-03-04 10:00", "c": ["2026-03-02"],
                                           "d": "2026-03-02 is a date", "e": 3}
