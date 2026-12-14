"""Swapping in a freshly built database (DESIGN 5.4): build beside the live file, then `os.replace`.

While the new file is being built the old one keeps answering. The swap is the only moment readers could notice,
and on Windows it is refused while a reader holds the old file open, so it retries for a few seconds and then says so.
"""
from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path
from typing import Callable

from sqlalchemy import text

from . import schema
from .engine import open_writer, open_readonly, NoDatabase, user_version


class RebuildBlocked(RuntimeError):
    pass


def _sidecars(path: Path):
    return [path, *(path.with_name(path.name + s) for s in ("-wal", "-shm", "-journal"))]


def _remove(path: Path) -> None:
    for p in _sidecars(path):
        with contextlib.suppress(FileNotFoundError):
            p.unlink()


def needs_rebuild(db_path) -> bool:
    """True when there is no database or it was made by another version of the schema."""
    try:
        engine = open_readonly(db_path)
    except NoDatabase:
        return True
    try:
        return user_version(engine) != schema.SCHEMA_VERSION
    except Exception:  # noqa: BLE001 - a file that is not a database at all is rebuilt too
        return True
    finally:
        engine.dispose()


def rebuild(db_path, populate: Callable, *, wait: float = 10.0):
    """Builds a new database with `populate(engine)` and swaps it in. The old file stays if anything fails."""
    db_path = Path(db_path)
    building = db_path.with_name(db_path.name + ".building")
    _remove(building)
    engine = open_writer(building)
    try:
        schema.create_all(engine)
        report = populate(engine)
        with engine.connect() as con:                     # one self-contained file, no WAL left behind
            con.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
            con.execute(text("PRAGMA journal_mode=DELETE"))
    except BaseException:
        engine.dispose()
        _remove(building)
        raise
    engine.dispose()
    _swap(building, db_path, wait)
    return report


def _swap(building: Path, db_path: Path, wait: float) -> None:
    if db_path.exists():
        old = open_writer(db_path)                        # fold the old WAL into the file so no stale sidecar outlives it
        with contextlib.suppress(Exception):
            with old.connect() as con:
                con.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
        old.dispose()
    deadline = time.monotonic() + wait
    while True:
        try:
            os.replace(building, db_path)
            break
        except PermissionError as exc:
            if time.monotonic() > deadline:
                _remove(building)
                raise RebuildBlocked(f"something holds {db_path} open; close the readers and run the index again") from exc
            time.sleep(0.1)
    for sidecar in _sidecars(db_path)[1:]:
        with contextlib.suppress(OSError):
            sidecar.unlink()
