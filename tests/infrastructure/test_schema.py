"""The read model: tables, the full-text index and the guards on what may be stored."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from panoptic_board.infrastructure.sqlite import engine as eng
from panoptic_board.infrastructure.sqlite import schema


@pytest.fixture
def e(db_path):
    e = eng.open_writer(db_path)
    schema.create_all(e)
    yield e
    e.dispose()


def insert(c, seq, body="hola mundo", meta="{}", **kw):
    row = dict(seq=seq, id=f"feed-{seq}", ts="2026-12-12T05:00:00.000000-05:00", day="2026-12-12", shown=1, meta=meta,
               body=body, file_mtime_ns=1, file_size=len(body))
    row.update(kw)
    cols = ", ".join(row)
    c.execute(text(f"INSERT INTO message ({cols}) VALUES ({', '.join(':' + k for k in row)})"), row)


def test_every_table_of_the_design_exists(e):
    with e.connect() as c:
        names = {r[0] for r in c.execute(text("SELECT name FROM sqlite_master WHERE type IN ('table','view')"))}
    assert {"message", "message_fts", "session", "pending_row", "card_state", "answer", "doc", "projection_state"} <= names


def test_create_all_stamps_the_schema_version(e):
    assert eng.user_version(e) == schema.SCHEMA_VERSION


def test_create_all_is_idempotent(e):
    schema.create_all(e)


def test_fts_follows_inserts_updates_and_deletes(e):
    def hits(q):
        with e.connect() as c:
            return [r[0] for r in c.execute(text("SELECT rowid FROM message_fts WHERE message_fts MATCH :q"), {"q": q})]
    with e.begin() as c:
        insert(c, 1, "el servidor responde")
        insert(c, 2, "otro tema")
    assert hits("servidor") == [1]
    with e.begin() as c:
        c.execute(text("UPDATE message SET body='ahora tailscale' WHERE seq=1"))
    assert hits("servidor") == [] and hits("tailscale") == [1]
    with e.begin() as c:
        c.execute(text("DELETE FROM message WHERE seq=1"))
    assert hits("tailscale") == []


def test_diacritics_are_ignored_in_search(e):
    with e.begin() as c:
        insert(c, 1, "configuración del túnel")
    with e.connect() as c:
        assert c.execute(text("SELECT count(*) FROM message_fts WHERE message_fts MATCH 'configuracion'")).scalar() == 1


def test_meta_must_be_valid_json(e):
    with pytest.raises(IntegrityError):
        with e.begin() as c:
            insert(c, 1, meta="{not json")


def test_ids_are_unique(e):
    with pytest.raises(IntegrityError):
        with e.begin() as c:
            insert(c, 1)
            insert(c, 2, id="feed-1")


def test_json_extract_reads_the_whole_header(e):
    with e.begin() as c:
        insert(c, 1, meta='{"author":"Opus","leido":false}')
    with e.connect() as c:
        assert c.execute(text("SELECT json_extract(meta,'$.author') FROM message")).scalar() == "Opus"
