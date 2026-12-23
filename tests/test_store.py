"""One write path: lock, change one row, bump the version, prove nothing else moved, write atomically."""
import json
import subprocess
import sys

import pytest

from panoptic_board import model, store
from panoptic_board.model import BoardError

NOW = "2026-03-02 10:00"


@pytest.fixture
def path(tmp_path):
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", "2026-03-01")
    model.add_row(b, "action", "ROTATE-KEY", "ORBIT-API", "Rotate the key.", "2026-03-01")
    p = tmp_path / "board.json"
    store.save(p, b, NOW)
    return p


def test_save_bumps_the_version_and_stamps_it(path):
    data = json.loads(path.read_text())
    assert data["version"] == 1
    assert data["stamp"] == NOW


def test_load_round_trips(path):
    b = store.load(path)
    assert model.find(b, "DB-INDEX")["question"] == "Add the index?"


def test_load_rejects_an_invalid_board(tmp_path):
    p = tmp_path / "board.json"
    p.write_text(json.dumps({"title": "x", "version": 0, "decisions": [{"id": "A"}, {"id": "A"}]}))
    with pytest.raises(BoardError):
        store.load(p)


def test_load_reports_a_missing_file_clearly(tmp_path):
    with pytest.raises(BoardError, match="not found"):
        store.load(tmp_path / "nope.json")


def test_mutate_changes_only_the_target_row(path):
    store.mutate(path, lambda b: model.note(b, "DB-INDEX", "Measured.", NOW), target="DB-INDEX", now=NOW)
    b = store.load(path)
    assert b["version"] == 2
    assert model.find(b, "DB-INDEX")["notes"][0]["text"] == "Measured."


def test_mutate_refuses_when_another_row_changed(path):
    before = path.read_bytes()

    def sneaky(b):
        model.note(b, "DB-INDEX", "ok", NOW)
        model.note(b, "ROTATE-KEY", "not asked", NOW)

    with pytest.raises(BoardError, match="ROTATE-KEY"):
        store.mutate(path, sneaky, target="DB-INDEX", now=NOW)
    assert path.read_bytes() == before


def test_mutate_refuses_a_removed_row(path):
    before = path.read_bytes()
    with pytest.raises(BoardError, match="ROTATE-KEY"):
        store.mutate(path, lambda b: b["actions"].clear(), target="DB-INDEX", now=NOW)
    assert path.read_bytes() == before


def test_mutate_allows_one_added_row(path):
    store.mutate(path, lambda b: model.add_row(b, "action", "NEW-ONE", "ORBIT-API", "x", "2026-03-02"),
                 target="NEW-ONE", added=True, now=NOW)
    assert model.find(store.load(path), "NEW-ONE")


def test_a_failed_rule_leaves_the_file_untouched(path):
    before = path.read_bytes()
    with pytest.raises(BoardError, match="evidence"):
        store.mutate(path, lambda b: model.close(b, "DB-INDEX", "x", NOW), target="DB-INDEX", now=NOW)
    assert path.read_bytes() == before


def test_git_commit_commits_only_the_board_file(path):
    repo = path.parent
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True)
    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (repo / "other.txt").write_text("unrelated")
    git("add", "other.txt")
    store.git_commit(path, "chore(board): note DB-INDEX")
    files = git("show", "--name-only", "--format=", "HEAD").stdout.split()
    assert files == ["board.json"]
    assert "other.txt" in git("diff", "--cached", "--name-only").stdout


POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="os.chmod/umask do not carry POSIX permission bits on Windows")


def test_save_leaves_a_readable_file_and_no_temporary_one_on_any_system(tmp_path):
    p = tmp_path / "board.json"
    store.save(p, model.new_board("Orbit"), NOW)
    assert store.load(p)["title"] == "Orbit"
    assert not [f.name for f in tmp_path.iterdir() if f.name.startswith(".board-")]


@POSIX_ONLY
def test_save_keeps_the_file_readable_like_any_other_file(tmp_path):
    import os
    import stat
    p = tmp_path / "board.json"
    old = os.umask(0o022)
    try:
        store.save(p, model.new_board("Orbit"), NOW)
    finally:
        os.umask(old)
    assert stat.S_IMODE(p.stat().st_mode) == 0o644


@POSIX_ONLY
def test_save_keeps_an_existing_files_mode(tmp_path):
    import stat
    p = tmp_path / "board.json"
    store.save(p, model.new_board("Orbit"), NOW)
    p.chmod(0o664)
    store.save(p, store.load(p), NOW)
    assert stat.S_IMODE(p.stat().st_mode) == 0o664


def test_concurrent_writers_lose_nothing_on_any_system(path):
    """Two writers racing on one file: every added row survives (the lock must work on Windows too)."""
    import threading

    errors = []

    def writer(n):
        try:
            for i in range(8):
                rid = f"W{n}-{i}"
                store.mutate(path, lambda b, rid=rid: model.add_row(b, "decision", rid, "G", "q?", "2026-03-01"),
                             target=rid, now="2026-03-02 10:00", added=True)
        except Exception as exc:  # noqa: BLE001 - the test reports whatever broke
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert errors == []
    assert len(store.load(path)["decisions"]) == 33  # 32 added + the fixture row


# ---- Windows refuses to replace a file somebody has open: the write waits for it instead of failing
def _spin_readers(path, n=3):
    import random
    import threading
    stop = threading.Event()

    def spin():
        while not stop.is_set():
            try:
                with open(path, "rb") as fh:
                    fh.read()
                    stop.wait(0.001)      # held long enough for a write without the retry to run into it
            except OSError:
                pass
            # and let go, unevenly: readers in step take turns, the file is never free and no backoff can win
            stop.wait(random.uniform(0.001, 0.006))

    threads = [threading.Thread(target=spin, daemon=True) for _ in range(n)]
    for t in threads:
        t.start()
    return stop, threads


def test_writes_survive_readers_that_keep_the_file_open(path):
    import threading
    stop, threads = _spin_readers(path)
    failures, done = [], []

    def writer(tag):
        for i in range(20):
            try:
                store.mutate(path, lambda b, i=i: model.note(b, "DB-INDEX", f"{tag}{i}", NOW, None), target="DB-INDEX", now=NOW)
                done.append(1)
            except Exception as exc:                                    # noqa: BLE001 - the test counts every kind of failure
                failures.append(repr(exc))

    ws = [threading.Thread(target=writer, args=(t,)) for t in "ab"]
    [w.start() for w in ws]
    [w.join() for w in ws]
    stop.set()
    [t.join() for t in threads]
    assert not failures, failures[:3]
    assert len(done) == 40 and store.load(path)["version"] == 1 + 40


def test_replace_retries_a_permission_error_and_gives_up_loudly(path, monkeypatch):
    real, calls = store.os.replace, []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) < 4:
            raise PermissionError(5, "Access is denied")
        return real(src, dst)

    monkeypatch.setattr(store.os, "replace", flaky)
    monkeypatch.setattr(store, "REPLACE_BACKOFF", (0.0,) * 8)
    store.mutate(path, lambda b: model.note(b, "DB-INDEX", "x", NOW, None), target="DB-INDEX", now=NOW)
    assert len(calls) == 4 and store.load(path)["version"] == 2
    monkeypatch.setattr(store.os, "replace", lambda s, d: (_ for _ in ()).throw(PermissionError(5, "Access is denied")))
    with pytest.raises(PermissionError):
        store.mutate(path, lambda b: model.note(b, "DB-INDEX", "y", NOW, None), target="DB-INDEX", now=NOW)
    assert not [p for p in path.parent.iterdir() if p.name.startswith(".board-") and p.suffix != ".lock"]
