"""The server's own log: one JSON object per line, rotating, and never fatal.

Run by the scheduled task (`pythonw`, no console) the server has nowhere to print, so what it would have said goes here: when it started,
when it stopped, what made it stop. A line carries ids and counts, never a request line (those hold the secret). Writing is best effort: a
log that cannot be written (a full disk, a locked file) costs the line, never the server.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
from datetime import datetime
from pathlib import Path


class Logbook:
    def __init__(self, path, *, max_bytes: int = 5 * 1024 * 1024, keep: int = 3):
        self.path = Path(path)
        self._handler = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._handler = logging.handlers.RotatingFileHandler(self.path, maxBytes=max_bytes, backupCount=keep, encoding="utf-8", delay=True)
        except OSError:
            self._handler = None

    def event(self, level: str, msg: str, **fields) -> None:
        if self._handler is None:
            return
        row = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "level": level, "msg": msg, "pid": os.getpid(), **fields}
        try:
            record = logging.LogRecord("panoptic-board", logging.INFO, "", 0, json.dumps(row, ensure_ascii=False), None, None)
            self._handler.handle(record)
        except Exception:                      # noqa: BLE001 - the log must never take the server down
            pass

    def close(self) -> None:
        if self._handler is not None:
            self._handler.close()


class LogbookHandler(logging.Handler):
    """Sends what a library logs (uvicorn's warnings and errors) to the logbook, as lines of its own."""

    def __init__(self, book: "Logbook", level: int = logging.WARNING):
        super().__init__(level)
        self._book = book

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._book.event("error" if record.levelno >= logging.ERROR else "warning", "log", source=record.name, text=record.getMessage()[:500])
        except Exception:                      # noqa: BLE001
            pass


class NoLog:
    """What the server uses when no log file is asked for: the events go nowhere."""

    def event(self, level: str, msg: str, **fields) -> None:
        pass

    def close(self) -> None:
        pass
