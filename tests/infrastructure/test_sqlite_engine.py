"""One writer connection (WAL) and read-only connections that cannot write."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from panoptic_board.infrastructure.sqlite import engine as eng


def test_the_writer_uses_wal_and_normal_sync(db_path):
    e = eng.open_writer(db_path)
    with e.connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert c.execute(text("PRAGMA synchronous")).scalar() == 1      # NORMAL
    e.dispose()


def test_the_writer_creates_the_directory(db_path):
    eng.open_writer(db_path).dispose()
    assert db_path.is_file()


def test_user_version_round_trips(db_path):
    e = eng.open_writer(db_path)
    assert eng.user_version(e) == 0
    eng.set_user_version(e, 7)
    assert eng.user_version(e) == 7
    e.dispose()


def test_a_read_only_connection_reads_but_cannot_write(db_path):
    w = eng.open_writer(db_path)
    with w.begin() as c:
        c.execute(text("CREATE TABLE t (x INTEGER)"))
        c.execute(text("INSERT INTO t VALUES (1)"))
    r = eng.open_readonly(db_path)
    with r.connect() as c:
        assert c.execute(text("SELECT x FROM t")).scalar() == 1
        with pytest.raises(OperationalError):
            c.execute(text("INSERT INTO t VALUES (2)"))
        with pytest.raises(OperationalError):
            c.execute(text("DROP TABLE t"))
    r.dispose(), w.dispose()


def test_opening_a_database_that_does_not_exist_read_only_fails_clearly(tmp_path):
    with pytest.raises(eng.NoDatabase) as err:
        eng.open_readonly(tmp_path / "nope.sqlite")
    assert "panoptic-board index" in str(err.value)
