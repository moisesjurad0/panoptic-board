"""An answer the human sent from the page: queued once, delivered once, never back.

`msg_id` is made by the page on the click, so the same click sent twice is the same answer. The aggregate is a value: a
transition returns a new one and the old one stays as it was.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable, Mapping

MAX_TEXT = 4000
_MSG_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_ROW_ID = re.compile(r"^[A-Z0-9][A-Z0-9._-]{0,79}$")


class InvalidAnswer(ValueError):
    """The input cannot be taken as an answer (the message says which part)."""


class AlreadyDelivered(RuntimeError):
    """An answer moves forward only: a delivered one is not delivered again."""


@dataclass(frozen=True)
class Answer:
    msg_id: str
    row: str
    text: str
    received: str
    state: str = "queued"
    delivered: str = ""
    by: str = ""

    @classmethod
    def queue(cls, msg_id, row, text, now: str) -> "Answer":
        if not (isinstance(msg_id, str) and _MSG_ID.match(msg_id)):
            raise InvalidAnswer("msg_id: 8 to 64 letters, digits, - or _")
        if not (isinstance(row, str) and _ROW_ID.match(row)):
            raise InvalidAnswer("row: an id like API-INDEX")
        if not (isinstance(text, str) and text.strip() and len(text) <= MAX_TEXT):
            raise InvalidAnswer(f"text: 1 to {MAX_TEXT} characters")
        return cls(msg_id, row, text.strip(), now)

    def deliver(self, by: str, now: str) -> "Answer":
        if self.state != "queued":
            raise AlreadyDelivered(f"{self.msg_id} was already delivered")
        return replace(self, state="delivered", delivered=now, by=by)


def fold(events: Iterable[Mapping]) -> dict[str, Answer]:
    """msg_id -> Answer, in arrival order. A repeated `queued` adds nothing; only a queued answer can be delivered, and the first delivery stands."""
    out: dict[str, Answer] = {}
    for event in events:
        mid = event.get("msg_id")
        if not isinstance(mid, str):
            continue
        if event.get("ev") == "queued" and mid not in out:
            out[mid] = Answer(mid, event.get("row", ""), event.get("text", ""), event.get("at", ""))
        elif event.get("ev") == "delivered" and mid in out and out[mid].state == "queued":
            out[mid] = out[mid].deliver(event.get("by", ""), event.get("at", ""))
    return out
