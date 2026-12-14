"""The read model (DESIGN 5.3): a projection of the files, always rebuildable from them.

Tables are declared with SQLAlchemy Core; the full-text index (FTS5) and its triggers are plain DDL because
SQLAlchemy does not model virtual tables. `meta` keeps the whole header as JSON, so the five header shapes coexist
without migrations and can be queried with `json_extract`.
"""
from __future__ import annotations

from sqlalchemy import CheckConstraint, Column, Index, Integer, MetaData, Table, Text, text
from sqlalchemy.engine import Engine

from .engine import set_user_version

SCHEMA_VERSION = 2          # 2: message.marks (what a visibility policy says about a message it keeps)

metadata = MetaData()

message = Table(
    "message", metadata,
    Column("seq", Integer, primary_key=True, autoincrement=False),
    Column("id", Text, nullable=False, unique=True),
    Column("ts", Text, nullable=False),
    Column("day", Text, nullable=False),
    Column("author", Text), Column("author_source", Text), Column("type", Text), Column("source", Text),
    Column("session_id", Text), Column("project", Text), Column("cwd", Text), Column("card", Text), Column("link", Text),
    Column("duplicate_of", Text),
    Column("shown", Integer, nullable=False),
    Column("marks", Text, nullable=False, server_default=""),
    Column("meta", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("file_mtime_ns", Integer, nullable=False),
    Column("file_size", Integer, nullable=False),
    CheckConstraint("json_valid(meta)", name="meta_is_json"),
)
Index("message_day", message.c.day, message.c.seq)
Index("message_session", message.c.session_id, message.c.ts)

session = Table("session", metadata, Column("session_id", Text, primary_key=True), Column("title", Text),
                Column("first_ts", Text), Column("last_ts", Text), Column("n", Integer))

pending_row = Table(
    "pending_row", metadata,
    Column("id", Text, primary_key=True), Column("kind", Text, nullable=False), Column("grp", Text),
    Column("closed", Integer, nullable=False), Column("since", Text),
    Column("data", Text, nullable=False), Column("board_version", Text, nullable=False),
    CheckConstraint("json_valid(data)", name="data_is_json"),
)

card_state = Table("card_state", metadata, Column("id", Text, primary_key=True), Column("estado", Text),
                   Column("data", Text, nullable=False), CheckConstraint("json_valid(data)", name="card_data_is_json"))

answer = Table("answer", metadata, Column("msg_id", Text, primary_key=True), Column("row_id", Text), Column("state", Text),
               Column("queued_at", Text), Column("delivered_at", Text), Column("session_id", Text), Column("text", Text))

doc = Table("doc", metadata, Column("path", Text, primary_key=True), Column("title", Text), Column("created", Text),
            Column("modified", Text), Column("card_id", Text), Column("open_ficha", Integer))

projection_state = Table("projection_state", metadata, Column("name", Text, primary_key=True), Column("watermark", Text),
                         Column("fingerprint", Text), Column("updated_at", Text), Column("last_ms", Integer),
                         Column("last_error", Text))

_FTS = [
    """CREATE VIRTUAL TABLE IF NOT EXISTS message_fts USING fts5(
         body, content='message', content_rowid='seq', tokenize='unicode61 remove_diacritics 2')""",
    """CREATE TRIGGER IF NOT EXISTS message_ai AFTER INSERT ON message BEGIN
         INSERT INTO message_fts(rowid, body) VALUES (new.seq, new.body); END""",
    """CREATE TRIGGER IF NOT EXISTS message_ad AFTER DELETE ON message BEGIN
         INSERT INTO message_fts(message_fts, rowid, body) VALUES ('delete', old.seq, old.body); END""",
    # Only a change of the text re-indexes it: flipping `shown` must not re-tokenize a 5 MB feed.
    """CREATE TRIGGER IF NOT EXISTS message_au AFTER UPDATE OF body ON message BEGIN
         INSERT INTO message_fts(message_fts, rowid, body) VALUES ('delete', old.seq, old.body);
         INSERT INTO message_fts(rowid, body) VALUES (new.seq, new.body); END""",
]


def create_all(engine: Engine) -> None:
    metadata.create_all(engine)
    with engine.begin() as con:
        for ddl in _FTS:
            con.execute(text(ddl))
    set_user_version(engine, SCHEMA_VERSION)
