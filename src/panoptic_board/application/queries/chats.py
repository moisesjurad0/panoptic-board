"""The read handlers over the indexed conversations (the query side of CQRS).

Every handler validates its input, clamps the number of rows, and keeps the whole answer under a byte budget, so no
question can fill an agent's context. A cut answer says so (`truncated`) and carries the cursor (`next`) to go on.
"""
from __future__ import annotations

import json
import re

from ..ports import MessageIndex, MessagePresenter
from . import view_models

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
MAX_BYTES = 60_000
MAX_BODY = 256 * 1024
MAX_QUERY = 500
# fullmatch + ASCII: `$` also matches before a trailing newline and `\d` matches the digits of other scripts
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
_KIND = re.compile(r"[a-z]{1,20}")


class InvalidQuery(ValueError):
    """The question cannot be answered as asked; the message says why, in words an agent can act on."""


def _limit(value: int, default: int = DEFAULT_LIMIT) -> int:
    return max(1, min(MAX_LIMIT, int(value if value is not None else default)))


def _id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise InvalidQuery(f"{what} no válido: usa letras, números, «-» y «_» (hasta 80)")
    return value


def _fit(items: list[dict], budget: int = MAX_BYTES) -> tuple[list[dict], bool]:
    """The longest prefix of `items` whose JSON fits the budget (at least one item), and whether it was cut."""
    used, kept = 0, []
    for item in items:
        size = len(json.dumps(item, ensure_ascii=False).encode("utf-8"))
        if kept and used + size > budget:
            return kept, True
        kept.append(item)
        used += size
    return kept, False


class ChatQueries:
    def __init__(self, index: MessageIndex, presenter: MessagePresenter | None = None):
        self.index = index
        self.presenter = presenter

    def _paged(self, items, nxt) -> dict:
        kept, cut = _fit(items)
        if cut:
            nxt = kept[-1]["seq"]
        return {"items": kept, "next": nxt, "truncated": cut}

    def search_messages(self, q: str, limit: int = DEFAULT_LIMIT, before: int | None = None) -> dict:
        if not isinstance(q, str) or len(q) > MAX_QUERY:
            raise InvalidQuery(f"la búsqueda debe ser texto de hasta {MAX_QUERY} caracteres")
        items, nxt = self.index.search(q, _limit(limit), before)
        return self._paged(items, nxt)

    def get_message(self, id: str) -> dict:
        found = self.index.get_message(_id(id), MAX_BODY)
        if found is None:
            raise InvalidQuery(f"el mensaje {id} no existe")
        return found

    def get_thread(self, session_id: str, limit: int = DEFAULT_LIMIT, before: int | None = None) -> dict:
        items, nxt = self.index.get_thread(_id(session_id, "session_id"), _limit(limit), before)
        return self._paged(items, nxt)

    def get_day(self, day: str, limit: int = DEFAULT_LIMIT, before: int | None = None) -> dict:
        if not isinstance(day, str) or not _DAY.fullmatch(day):
            raise InvalidQuery("el día debe ser AAAA-MM-DD")
        items, nxt = self.index.get_day(day, _limit(limit), before)
        paged = self._paged(items, nxt)
        whole = {}
        if self.presenter is not None:           # a notice is told by its closing tag, which a cut preview may not have
            for item in paged["items"]:
                if item.get("truncated"):
                    found = self.index.get_message(item["id"], MAX_BODY)
                    if found is not None:
                        whole[item["seq"]] = found["body"]
        view = view_models.day_view(day, paged["items"], self.presenter, whole)
        return {**view, "next": paged["next"], "truncated": paged["truncated"]}

    def list_days(self) -> list[dict]:
        return self.index.list_days()

    def history_index(self, generated: str) -> dict:
        sessions = [{"nombre": s["title"] or s["session_id"][:8], "carpeta": s["carpeta"], "n": s["n"], "dias": s["dias"]}
                    for s in self.index.list_sessions()]
        return view_models.index_view(self.index.list_days(), sessions, generated)

    def list_pending(self, kind: str | None = None, open_only: bool = True, limit: int = 50) -> list[dict]:
        if kind is not None and (not isinstance(kind, str) or not _KIND.fullmatch(kind)):
            raise InvalidQuery("kind debe ser una palabra en minúsculas (decision, action, inbox, doc)")
        return _fit(self.index.list_pending(kind, bool(open_only), _limit(limit, 50)))[0]

    def get_row(self, id: str) -> dict:
        found = self.index.get_row(_id(id))
        if found is None:
            raise InvalidQuery(f"la fila {id} no existe")
        return found

    def list_cards(self, limit: int = 100) -> list[dict]:
        return _fit(self.index.list_cards(_limit(limit, 100)))[0]

    def status(self) -> dict:
        return self.index.status()
