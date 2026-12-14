"""SQLite connections: one writer in WAL mode, and read-only ones that physically cannot write.

Connections are opened per use and closed right after (NullPool), so no handle keeps a database file busy:
on Windows a file that something holds open cannot be swapped by `os.replace` when the index is rebuilt.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool


class NoDatabase(RuntimeError):
    pass


def open_writer(path) -> Engine:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def connect():
        con = sqlite3.connect(str(path), timeout=30)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        return con

    engine = create_engine("sqlite://", creator=connect, poolclass=NullPool)
    engine.connect().close()          # the file (and its WAL mode) exists from the moment the writer does
    return engine


def open_readonly(path) -> Engine:
    path = Path(path)
    if not path.is_file():
        raise NoDatabase(f"no index at {path}: run `panoptic-board index` first")
    uri = path.resolve().as_uri() + "?mode=ro"

    def connect():
        con = sqlite3.connect(uri, uri=True, timeout=10)
        con.execute("PRAGMA query_only=ON")
        return con

    return create_engine("sqlite://", creator=connect, poolclass=NullPool)


def user_version(engine: Engine) -> int:
    with engine.connect() as con:
        return int(con.execute(text("PRAGMA user_version")).scalar())


def set_user_version(engine: Engine, version: int) -> None:
    with engine.connect() as con:
        con.execute(text(f"PRAGMA user_version = {int(version)}"))
