"""Only one indexer writes at a time: the second one says so and leaves, it never waits and never interleaves."""
import subprocess
import sys
import textwrap

import pytest

from panoptic_board.infrastructure import locks
from panoptic_board.infrastructure.sqlite.ingest import Indexer, IndexerBusy

from feedkit import T0


def test_a_second_indexer_is_refused_while_the_first_holds_the_lock(db_path, feeds):
    feeds.write(1)
    ix = Indexer(db_path, feeds.source, clock=lambda: T0)
    with locks.exclusive(ix.lock_path):
        with pytest.raises(IndexerBusy) as err:
            Indexer(db_path, feeds.source, clock=lambda: T0).run()
    assert "otro indexador está corriendo" in str(err.value)
    assert not db_path.exists()


def test_the_lock_is_released_when_a_run_ends_or_fails(db_path, feeds):
    feeds.write(1)
    Indexer(db_path, feeds.source, clock=lambda: T0).run()
    feeds.source.read = lambda seq: (_ for _ in ()).throw(RuntimeError("x"))
    feeds.write(2)
    with pytest.raises(RuntimeError):
        Indexer(db_path, feeds.source, clock=lambda: T0).run(mode="incremental")
    with locks.try_exclusive(Indexer(db_path, feeds.source).lock_path):
        pass


def test_a_run_in_another_process_is_refused_too(db_path, feeds):
    feeds.write(1)
    code = textwrap.dedent(f"""
        import sys
        from panoptic_board.infrastructure.files.markdown_feed_source import MarkdownFeedSource
        from panoptic_board.infrastructure.sqlite.ingest import Indexer, IndexerBusy
        try:
            Indexer({str(db_path)!r}, MarkdownFeedSource({str(feeds.folder)!r})).run()
        except IndexerBusy:
            sys.exit(9)
    """)
    ix = Indexer(db_path, feeds.source)
    with locks.exclusive(ix.lock_path):
        busy = subprocess.run([sys.executable, "-c", code], capture_output=True)
    assert busy.returncode == 9
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0
