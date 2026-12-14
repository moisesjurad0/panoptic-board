"""Checks that the index is whole: SQLite's own check, and that the text index covers exactly the messages."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine


def problems(engine: Engine) -> list[str]:
    found: list[str] = []
    with engine.connect() as con:
        for (line,) in con.execute(text("PRAGMA integrity_check")):
            if line != "ok":
                found.append(f"sqlite: {line}")
        messages = con.execute(text("SELECT count(*) FROM message")).scalar()
        indexed = con.execute(text("SELECT count(*) FROM message_fts_docsize")).scalar()
        if messages != indexed:
            found.append(f"fts: the text index has {indexed} documents but there are {messages} messages (run `panoptic-board index --rebuild`)")
        orphans = con.execute(text("SELECT count(*) FROM message WHERE NOT json_valid(meta)")).scalar()
        if orphans:
            found.append(f"meta: {orphans} messages have a header that is not JSON")
    return found
