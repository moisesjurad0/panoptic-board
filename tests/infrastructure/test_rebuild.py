"""A schema change builds a new database beside the old one and swaps it in; the old one answers meanwhile."""
import pytest
from sqlalchemy import text

from panoptic_board.infrastructure.sqlite import engine as eng
from panoptic_board.infrastructure.sqlite import schema
from panoptic_board.infrastructure.sqlite.ingest import Indexer

from feedkit import T0


def make(db_path, feeds, **kw):
    return Indexer(db_path, feeds.source, clock=lambda: T0, **kw)


def count(db_path, sql="SELECT count(*) FROM message"):
    e = eng.open_readonly(db_path)
    with e.connect() as c:
        n = c.execute(text(sql)).scalar()
    e.dispose()
    return n


def test_a_database_with_another_schema_version_is_rebuilt(db_path, feeds):
    feeds.write(1)
    make(db_path, feeds).run()
    w = eng.open_writer(db_path)
    with w.begin() as c:
        c.execute(text("CREATE TABLE marker (x)"))
    eng.set_user_version(w, schema.SCHEMA_VERSION + 50)
    w.dispose()
    report = make(db_path, feeds).run()
    assert report.rebuilt is True and count(db_path) == 1
    assert count(db_path, "SELECT count(*) FROM sqlite_master WHERE name='marker'") == 0
    e = eng.open_readonly(db_path)
    assert eng.user_version(e) == schema.SCHEMA_VERSION
    e.dispose()


def test_the_rebuild_flag_rebuilds_even_when_the_version_matches(db_path, feeds):
    feeds.write(1)
    make(db_path, feeds).run()
    feeds.write(1, body="reescrito hace mucho")         # an old feed changed on disk: only a rebuild notices
    assert make(db_path, feeds).run(mode="full").updated == 0
    assert make(db_path, feeds).run(rebuild=True).rebuilt is True
    assert count(db_path, "SELECT count(*) FROM message WHERE body='reescrito hace mucho'") == 1


def test_the_old_database_keeps_answering_while_the_new_one_is_built(db_path, feeds):
    for i in (1, 2):
        feeds.write(i)
    make(db_path, feeds).run()
    feeds.write(3)
    seen = []
    real_read = feeds.source.read

    def read(seq):
        if not seen:
            seen.append(count(db_path))                  # the live file, mid-rebuild
        return real_read(seq)

    feeds.source.read = read
    make(db_path, feeds).run(rebuild=True)
    assert seen == [2] and count(db_path) == 3


def test_a_failed_rebuild_leaves_the_old_database_and_no_leftovers(db_path, feeds):
    feeds.write(1)
    make(db_path, feeds).run()
    feeds.write(2)

    def boom(seq):
        raise RuntimeError("disk on fire")

    feeds.source.read = boom
    with pytest.raises(RuntimeError):
        make(db_path, feeds).run(rebuild=True)
    assert count(db_path) == 1
    assert sorted(p.name for p in db_path.parent.iterdir() if "building" in p.name) == []


def test_a_missing_database_is_built_from_nothing(db_path, feeds):
    feeds.write(1)
    assert not db_path.exists()
    assert make(db_path, feeds).run().rebuilt is True and count(db_path) == 1
