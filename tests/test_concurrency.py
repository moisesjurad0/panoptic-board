"""Several real processes writing the same files at once: nobody loses a write, nobody leaves a temporary behind."""
import json
import subprocess
import sys
import textwrap

from panoptic_board import model, store, tray

N = 50
NOW = "2026-03-02 10:00"

WRITER = textwrap.dedent("""
    import sys
    from panoptic_board import cli
    board, who, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    for i in range(n):
        code = cli.main(["--board", board, "--now", "2026-03-02 10:00", "note", "DB-INDEX", "--text", f"{who}-{i}"])
        assert code == 0, code
""")

ANSWERER = textwrap.dedent("""
    import sys
    from panoptic_board import tray
    path, who, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
    for i in range(n):
        tray.enqueue(path, f"{who}-msg-{i:04d}", "DB-INDEX", f"answer {who} {i}", "2026-03-02 10:00")
""")


def spawn(code, *args):
    return subprocess.Popen([sys.executable, "-c", code, *map(str, args)], stderr=subprocess.PIPE, text=True)


def finish(procs):
    for p in procs:
        _, err = p.communicate(timeout=240)
        assert p.returncode == 0, err


def test_three_processes_writing_fifty_notes_each_lose_none_and_leave_no_temporary(tmp_path):
    board = tmp_path / "board.json"
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", "2026-03-01")
    store.save(board, b, NOW)
    start = store.load(board)["version"]
    finish([spawn(WRITER, board, who, N) for who in ("a", "b", "c")])
    final = store.load(board)
    notes = [n["text"] for n in model.find(final, "DB-INDEX")["notes"]]
    assert final["version"] == start + 3 * N, "a write was lost or counted twice"
    assert sorted(notes) == sorted(f"{w}-{i}" for w in "abc" for i in range(N))
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".board-") and not p.name.endswith(".lock")] == []
    assert json.loads(board.read_text(encoding="utf-8"))["version"] == final["version"]


def test_three_processes_queueing_answers_never_mix_lines_and_never_repeat_one(tmp_path):
    path = tmp_path / "board.answers.jsonl"
    finish([spawn(ANSWERER, path, who, N) for who in ("a", "b", "c")] + [spawn(ANSWERER, path, "a", N)])    # the last one repeats "a": nothing new
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3 * N and all(json.loads(line)["ev"] == "queued" for line in lines)
    assert len(tray.states(path)) == 3 * N


def test_a_board_writer_and_a_tray_writer_at_the_same_time_do_not_disturb_each_other(tmp_path):
    board = tmp_path / "board.json"
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", "2026-03-01")
    store.save(board, b, NOW)
    answers = tray.path_for(board)
    # two writers per file, so that each file's own lock is what keeps them apart: with a lock removed, this test fails
    finish([spawn(WRITER, board, "w1", N), spawn(WRITER, board, "w2", N), spawn(ANSWERER, answers, "t1", N), spawn(ANSWERER, answers, "t2", N)])
    assert store.load(board)["version"] == 1 + 2 * N and len(tray.states(answers)) == 2 * N
    assert len(answers.read_text(encoding="utf-8").splitlines()) == 2 * N
