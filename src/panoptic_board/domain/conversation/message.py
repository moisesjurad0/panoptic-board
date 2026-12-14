"""The message: one entry of a conversation feed. Its id is `feed-<seq>` and never changes."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from ..shared import timestamp

_ID = re.compile(r"^feed-(\d+)$")


class InvalidMessage(ValueError):
    pass


@dataclass(frozen=True)
class Message:
    seq: int
    id: str
    ts: str
    day: str
    body: str
    meta: dict = field(default_factory=dict)
    author: str = ""
    author_source: str = ""
    type: str = ""
    source: str = ""
    session_id: str = ""
    project: str = ""
    cwd: str = ""
    card: str = ""
    link: str = ""
    duplicate_of: str = ""
    shown: bool = True

    @classmethod
    def create(cls, *, id: str, ts: str, body: str, meta: dict | None = None, **fields) -> "Message":
        match = _ID.match(id or "")
        if not match:
            raise InvalidMessage(f"a message id is feed-<number>, got {id!r}")
        try:
            moment = timestamp.normalize(ts)
        except timestamp.InvalidTimestamp as exc:
            raise InvalidMessage(str(exc)) from exc
        return cls(seq=int(match.group(1)), id=id, ts=moment, day=timestamp.local_day(ts), body=body,
                   meta=dict(meta or {}), **fields)

    def with_shown(self, shown: bool) -> "Message":
        return replace(self, shown=shown)
