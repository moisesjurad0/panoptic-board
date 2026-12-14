"""The answers tray: an append-only file of what the human sent from the page, and of its delivery to an agent.

Two events, one JSON object per line:
  {"ev":"queued","msg_id":…,"row":…,"text":…,"at":…}       written by the local server when the page posts
  {"ev":"delivered","msg_id":…,"by":…,"at":…}               written by whoever read it (`panoptic-board tray deliver`)
The page makes ``msg_id`` on the click, so a repeated post adds nothing. A broken line is skipped.
"""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

from .. import locks
from ...application.commands.outbox import MarkDelivered, QueueAnswer, handle_mark_delivered, handle_queue_answer
from ...domain.outbox.answer import MAX_TEXT, fold  # noqa: F401  (MAX_TEXT stays importable from here)


def path_for(board) -> Path:
    board = Path(board)
    return board.with_name(board.stem + ".answers.jsonl")


def _lock(path: Path):
    return locks.exclusive(path.with_name(f".{path.name}.lock"))


def _events(path: Path) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and isinstance(event.get("msg_id"), str):
            out.append(event)
    return out


def _append(path: Path, event: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


class FileAnswerLog:
    """The `AnswerLog` port over the tray file: one lock file per tray, one JSON object per line, a broken line skipped."""

    def __init__(self, path):
        self.path = Path(path)

    @contextlib.contextmanager
    def transaction(self):
        with _lock(self.path):
            yield self

    def events(self) -> list[dict]:
        return _events(self.path)

    def append(self, event: dict) -> None:
        _append(self.path, event)


def states(path) -> dict[str, dict]:
    """msg_id -> {row, text, state: queued|delivered, received, delivered?, by?}, in arrival order."""
    out: dict[str, dict] = {}
    for mid, a in fold(_events(Path(path))).items():
        out[mid] = {"row": a.row, "text": a.text, "state": a.state, "received": a.received}
        if a.state == "delivered":
            out[mid].update(delivered=a.delivered, by=a.by)
    return out


def queued(path) -> list[dict]:
    return [{"msg_id": mid, **st} for mid, st in states(path).items() if st["state"] == "queued"]


def enqueue(path, msg_id, row, text, now: str) -> bool:
    """True when the answer is new, False when this msg_id was already received (nothing is written then)."""
    return handle_queue_answer(QueueAnswer(msg_id, row, text), FileAnswerLog(path), now)


def mark_delivered(path, msg_ids, now: str, by: str = "") -> list[str]:
    """Only an answer still queued changes state: the first delivery stands. Returns the ids it marked."""
    return handle_mark_delivered(MarkDelivered(tuple(msg_ids), by), FileAnswerLog(path), now)


class FileAnswerTray:
    """The `AnswerTray` port over the tray file: what the HTTP layer writes through."""

    def __init__(self, path):
        self.path = Path(path)

    def enqueue(self, msg_id, row, text, now: str) -> bool:
        return enqueue(self.path, msg_id, row, text, now)

    def states(self) -> dict[str, dict]:
        return states(self.path)
