"""The answers tray: an append-only file of what the human sent from the page, and of its delivery to an agent.

Two events, one JSON object per line:
  {"ev":"queued","msg_id":…,"row":…,"text":…,"at":…}       written by the local server when the page posts
  {"ev":"delivered","msg_id":…,"by":…,"at":…}               written by whoever read it (`panoptic-board tray deliver`)
The page makes ``msg_id`` on the click, so a repeated post adds nothing. A broken line is skipped.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .infrastructure import locks

MAX_TEXT = 4000
_MSG_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_ROW_ID = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,79}$")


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


def states(path) -> dict[str, dict]:
    """msg_id -> {row, text, state: queued|delivered, received, delivered?, by?}, in arrival order."""
    out: dict[str, dict] = {}
    for event in _events(Path(path)):
        mid = event["msg_id"]
        if event.get("ev") == "queued" and mid not in out:
            out[mid] = {"row": event.get("row", ""), "text": event.get("text", ""), "state": "queued", "received": event.get("at", "")}
        elif event.get("ev") == "delivered" and mid in out and out[mid]["state"] == "queued":
            out[mid].update(state="delivered", delivered=event.get("at", ""), by=event.get("by", ""))
    return out


def queued(path) -> list[dict]:
    return [{"msg_id": mid, **st} for mid, st in states(path).items() if st["state"] == "queued"]


def enqueue(path, msg_id, row, text, now: str) -> bool:
    """True when the answer is new, False when this msg_id was already received (nothing is written then)."""
    if not (isinstance(msg_id, str) and _MSG_ID.match(msg_id)):
        raise ValueError("msg_id: 8 to 64 letters, digits, - or _")
    if not (isinstance(row, str) and _ROW_ID.match(row)):
        raise ValueError("row: an id like API-INDEX")
    if not (isinstance(text, str) and text.strip() and len(text) <= MAX_TEXT):
        raise ValueError(f"text: 1 to {MAX_TEXT} characters")
    path = Path(path)
    with _lock(path):
        if msg_id in states(path):
            return False
        _append(path, {"ev": "queued", "msg_id": msg_id, "row": row, "text": text.strip(), "at": now})
    return True


def mark_delivered(path, msg_ids, now: str, by: str = "") -> list[str]:
    """Only an answer still queued changes state: the first delivery stands. Returns the ids it marked."""
    path = Path(path)
    done = []
    with _lock(path):
        current = states(path)
        for mid in msg_ids:
            if current.get(mid, {}).get("state") == "queued" and mid not in done:
                _append(path, {"ev": "delivered", "msg_id": mid, "by": by, "at": now})
                done.append(mid)
    return done


class FileAnswerTray:
    """The `AnswerTray` port over the tray file: what the HTTP layer writes through."""

    def __init__(self, path):
        self.path = Path(path)

    def enqueue(self, msg_id, row, text, now: str) -> bool:
        return enqueue(self.path, msg_id, row, text, now)

    def states(self) -> dict[str, dict]:
        return states(self.path)
