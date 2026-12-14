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
    data = json.loads(board.read_text(encoding="utf-8"))
    assert data["title"] == "Orbit" and data["decisions"] == [] and data["version"] == 1


def test_init_refuses_to_overwrite(board, capsys):
    code, _, err = run(capsys, "--board", str(board), *NOW, "init", "--title", "Other")
    assert code == 2 and "already exists" in err
    assert json.loads(board.read_text(encoding="utf-8"))["title"] == "Orbit"


def test_init_sample_moves_the_dates_to_today(tmp_path, capsys):
    p = tmp_path / "board.json"
    assert run(capsys, "--board", str(p), "--now", "2026-04-01 09:00", "init", "--sample")[0] == 0
    data = json.loads(p.read_text(encoding="utf-8"))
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
    assert "<title>Orbit · panoptic-board</title>" in page.read_text(encoding="utf-8")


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
    assert "panoptic-board 0.2.0" in capsys.readouterr().out


def test_shift_dates_moves_dates_and_leaves_other_text_alone():
    value = {"a": "2026-03-02", "b": "2026-03-02 10:00", "c": ["2026-02-28"], "d": "2026-03-02 is a date", "e": 3}
    assert build.shift_dates(value, 2) == {"a": "2026-03-04", "b": "2026-03-04 10:00", "c": ["2026-03-02"],
                                           "d": "2026-03-02 is a date", "e": 3}


# ------------------------------------------------------------------ the sections around the loop
@pytest.fixture
def sample(tmp_path, capsys):
    p = tmp_path / "board.json"
    b = ["--board", str(p), *NOW]
    assert run(capsys, *b, "init", "--sample")[0] == 0
    return p, b


def test_card_set_takes_an_icon_a_priority_and_a_typed_blocker(sample, capsys):
    p, b = sample
    assert run(capsys, *b, "card", "set", "ORBIT-API", "--status", "blocked", "--icon", "🛰️", "--priority", "high",
               "--blocked-by", "person", "--blocker", "the data vendor")[0] == 0
    card = model.find_card(store.load(p), "ORBIT-API")
    assert card["blocker"] == {"kind": "person", "by": "the data vendor"} and card["icon"] == "🛰️"


def test_a_blocker_on_a_moving_card_fails_and_writes_nothing(sample, capsys):
    p, b = sample
    before = p.read_bytes()
    code, _, err = run(capsys, *b, "card", "set", "ORBIT-API", "--status", "wip", "--blocked-by", "tool", "--blocker", "CI")
    assert code == 2 and "stopped" in err and p.read_bytes() == before


def test_inbox_star_and_unstar(sample, capsys):
    p, b = sample
    assert run(capsys, *b, "inbox", "star", "IN-2026-03-01-a")[0] == 0
    assert model.find_in(store.load(p), "inbox", "IN-2026-03-01-a")["star"] is True
    assert run(capsys, *b, "inbox", "unstar", "IN-2026-03-01-a")[0] == 0
    assert "star" not in model.find_in(store.load(p), "inbox", "IN-2026-03-01-a")


def test_outbox_add_and_set(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "outbox", "add", "OUT-VENDOR", "--to", "Vendor support", "--text", "Please raise our limit.",
               "--channel", "email")[0] == 0
    assert run(capsys, *b, "outbox", "set", "OUT-VENDOR", "--status", "sent")[0] == 0
    assert model.find_in(store.load(board), "outbox", "OUT-VENDOR")["status"] == "sent"


def test_progress_add_and_stage(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "progress", "add", "RELEASE", "--title", "Spring release", "--card", "ORBIT-API")[0] == 0
    assert run(capsys, *b, "progress", "stage", "RELEASE", "--text", "Freeze the branch", "--status", "todo")[0] == 0
    assert run(capsys, *b, "progress", "stage", "RELEASE", "--n", "1", "--status", "done")[0] == 0
    front = model.find_in(store.load(board), "progress", "RELEASE")
    assert model.front_done(front) == (1, 1) and front["card"] == "ORBIT-API"


def test_brief_add_and_close(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "brief", "add", "BRIEF-CDN", "--title", "Which CDN?", "--urgency", "high", "--problem", "Late tiles.",
               "--recommendation", "Keep it.", "--option", "Keep", "--option", "Switch")[0] == 0
    assert run(capsys, *b, "brief", "close", "BRIEF-CDN", "--text", "Kept.")[0] == 0
    brief = model.find_in(store.load(board), "briefs", "BRIEF-CDN")
    assert brief["options"] == ["Keep", "Switch"] and brief["closed"]["text"] == "Kept."


def test_agent_set_and_drop(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "agent", "set", "a1", "--title", "Build the index", "--state", "working", "--steps-done", "1",
               "--steps-total", "4", "--last-step", "Measured")[0] == 0
    assert store.load(board)["agents"][0]["steps_total"] == 4
    assert run(capsys, *b, "agent", "drop", "a1")[0] == 0
    assert store.load(board)["agents"] == []


def test_health_set_and_clear(board, capsys):
    b = ["--board", str(board), *NOW]
    assert run(capsys, *b, "health", "set", "BACKUP-STALE", "--severity", "high", "--title", "Backup older than 48 h",
               "--source", "heartbeats", "--command", "tail backup.log")[0] == 0
    assert store.load(board)["health"][0]["severity"] == "high"
    assert run(capsys, *b, "health", "clear", "BACKUP-STALE")[0] == 0
    assert store.load(board)["health"] == []


def test_chat_add_and_star(board, capsys):
    b = ["--board", str(board), *NOW]
    code, out, _ = run(capsys, *b, "chat", "add", "--who", "you", "--text", "Ship it on Friday.")
    assert code == 0 and "C-1" in out
    assert run(capsys, *b, "chat", "star", "C-1")[0] == 0
    assert store.load(board)["chats"][0]["star"] is True


def test_the_tray_lists_and_delivers_what_the_page_sent(board, capsys):
    from panoptic_board import tray
    b = ["--board", str(board), *NOW]
    tray.enqueue(tray.path_for(board), "m-12345678", "DB-INDEX", "go", "2026-03-02 09:59")
    code, out, _ = run(capsys, *b, "tray", "list")
    assert code == 0 and out.strip() == "m-12345678\tDB-INDEX, go"
    code, out, _ = run(capsys, *b, "tray", "deliver", "--all", "--by", "builder")
    assert code == 0 and "1 delivered" in out
    assert run(capsys, *b, "tray", "list")[1].strip() == ""
    assert tray.states(tray.path_for(board))["m-12345678"]["by"] == "builder"


def test_serve_is_a_command_and_the_version_moved(capsys):
    with pytest.raises(SystemExit):
        cli.main(["serve", "--help"])
    assert "--port" in capsys.readouterr().out
