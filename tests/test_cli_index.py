"""`index`, `mcp --selftest` and `doctor`: the commands that build and check the read model."""
import os
import subprocess
import sys

import pytest

from panoptic_board import cli
from panoptic_board.infrastructure import locks
from panoptic_board.infrastructure.sqlite.ingest import Indexer

from feedkit import feed_text


@pytest.fixture
def setup(tmp_path):
    feeds = tmp_path / "feeds"
    feeds.mkdir()
    for n in (1, 2, 3):
        (feeds / f"feed-{n}.md").write_text(feed_text(n, body=f"mensaje {n} tailscale"), encoding="utf-8")
    db = tmp_path / "x.sqlite"
    return feeds, db, ["--profile", "generic", "--feeds", str(feeds), "--db", str(db)]


def run(capsys, *argv):
    code = cli.main([*argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_index_builds_the_database_and_reports(setup, capsys):
    _, db, opts = setup
    code, out, _ = run(capsys, "index", *opts)
    assert code == 0 and db.is_file() and "3 messages" in out and "watermark 3" in out


def test_index_twice_adds_nothing(setup, capsys):
    _, _, opts = setup
    run(capsys, "index", *opts)
    code, out, _ = run(capsys, "index", *opts)
    assert code == 0 and "added 0" in out


def test_index_timing_prints_the_milliseconds(setup, capsys):
    _, _, opts = setup
    assert " ms" in run(capsys, "index", "--timing", *opts)[1]


def test_index_rebuild_swaps_in_a_new_database(setup, capsys):
    _, _, opts = setup
    run(capsys, "index", *opts)
    code, out, _ = run(capsys, "index", "--rebuild", *opts)
    assert code == 0 and "rebuilt" in out


def test_index_refuses_when_another_indexer_is_running(setup, capsys):
    feeds, db, opts = setup
    from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource
    with locks.exclusive(Indexer(db, MarkdownFeedSource(feeds)).lock_path):
        code, _, err = run(capsys, "index", *opts)
    assert code == 1 and "otro indexador está corriendo" in err


def test_two_real_processes_never_both_write(setup):
    feeds, db, opts = setup
    from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource
    cmd = [sys.executable, "-m", "panoptic_board", "index", *opts]
    with locks.exclusive(Indexer(db, MarkdownFeedSource(feeds)).lock_path):
        busy = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    free = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert busy.returncode == 1 and "otro indexador" in busy.stderr and free.returncode == 0


def test_a_missing_feeds_option_is_a_clean_error(capsys):
    code, _, err = run(capsys, "index", "--profile", "generic")
    assert code == 2 and "--feeds" in err


def test_the_mcp_selftest_lists_the_tools_and_reads_the_index(setup, capsys):
    _, _, opts = setup
    run(capsys, "index", *opts)
    code, out, _ = run(capsys, "mcp", "--selftest", *opts)
    assert code == 0 and "8 tools" in out and "3 messages" in out


def test_the_mcp_selftest_without_an_index_says_how_to_make_one(setup, capsys):
    _, _, opts = setup
    code, _, err = run(capsys, "mcp", "--selftest", *opts)
    assert code == 2 and "panoptic-board index" in err


def test_doctor_projections_lists_each_projection(setup, capsys):
    _, _, opts = setup
    run(capsys, "index", *opts)
    code, out, _ = run(capsys, "doctor", "--projections", *opts)
    assert code == 0 and "messages" in out and "watermark 3" in out


def test_doctor_integrity_passes_on_a_good_index_and_fails_on_a_damaged_one(setup, capsys):
    _, db, opts = setup
    run(capsys, "index", *opts)
    assert run(capsys, "doctor", "--integrity", *opts)[0] == 0
    from panoptic_board.infrastructure.sqlite import engine as eng
    from sqlalchemy import text
    w = eng.open_writer(db)
    with w.begin() as c:
        c.execute(text("DELETE FROM message_fts WHERE rowid = 2"))    # the text index loses a message the table still has
    w.dispose()
    code, out, err = run(capsys, "doctor", "--integrity", *opts)
    assert code == 1 and ("fts" in (out + err).lower())
