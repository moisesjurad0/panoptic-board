"""The read side over the indexed chats. It holds a read-only engine, so nothing here can change a byte."""
from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .engine import user_version

PREVIEW_CHARS = 4000
_WORD = re.compile(r"\w+", re.UNICODE)

_HIT = ("m.seq, m.id, m.ts, m.author, m.type, m.day, m.session_id, m.shown, "
        "snippet(message_fts, 0, '«', '»', '…', 16)")
_LIST = ("m.seq, m.id, m.ts, m.author, m.type, m.day, m.session_id, m.shown, substr(m.body, 1, :pv), length(m.body), "
         "(SELECT title FROM session s WHERE s.session_id = m.session_id), m.marks")


def match_expression(q: str) -> str | None:
    """Every word of the question as its own quoted token (AND). Nothing the user types can reach the FTS5 syntax."""
    words = _WORD.findall(q or "")
    return " ".join(f'"{w}"' for w in words) if words else None


def _hit(r) -> dict:
    return {"seq": r[0], "id": r[1], "ts": r[2], "author": r[3], "type": r[4], "day": r[5], "session_id": r[6],
            "shown": bool(r[7]), "snippet": r[8]}


def _item(r) -> dict:
    return {"seq": r[0], "id": r[1], "ts": r[2], "author": r[3], "type": r[4], "day": r[5], "session_id": r[6],
            "shown": bool(r[7]), "text": r[8], "text_chars": r[9], "truncated": r[9] > len(r[8]), "session_title": r[10], "marks": r[11].split()}


def _page(rows, limit: int):
    more = len(rows) > limit
    rows = rows[:limit]
    return rows, (rows[-1][0] if more and rows else None)


class SqliteMessageIndex:
    def __init__(self, engine: Engine):
        self.engine = engine

    def _all(self, sql: str, **params) -> list:
        with self.engine.connect() as con:
            return con.execute(text(sql), params).all()

    def search(self, q: str, limit: int, before: int | None) -> tuple[list[dict], int | None]:
        expr = match_expression(q)
        if expr is None:
            return [], None
        rows = self._all(
            f"SELECT {_HIT} FROM message_fts JOIN message m ON m.seq = message_fts.rowid "
            "WHERE message_fts MATCH :q AND (:b IS NULL OR m.seq < :b) ORDER BY message_fts.rowid DESC LIMIT :n",
            q=expr, b=before, n=limit + 1)
        rows, nxt = _page(rows, limit)
        return [_hit(r) for r in rows], nxt

    def get_message(self, id: str, max_body: int) -> dict | None:
        rows = self._all(
            "SELECT seq, id, ts, day, author, author_source, type, source, session_id, project, cwd, card, link, duplicate_of, "
            "shown, meta, substr(body, 1, :n), length(body) FROM message WHERE id=:i", n=max_body, i=id)
        if not rows:
            return None
        r = rows[0]
        keys = ("seq", "id", "ts", "day", "author", "author_source", "type", "source", "session_id", "project", "cwd", "card", "link", "duplicate_of")
        out: dict[str, Any] = dict(zip(keys, r[:14]))
        out.update(shown=bool(r[14]), meta=json.loads(r[15]), body=r[16], body_chars=r[17], truncated=r[17] > len(r[16]))
        return out

    def get_thread(self, session_id: str, limit: int, before: int | None) -> tuple[list[dict], int | None]:
        rows = self._all(f"SELECT {_LIST} FROM message m WHERE m.session_id=:s AND (:b IS NULL OR m.seq < :b) "
                         "ORDER BY m.seq DESC LIMIT :n", s=session_id, b=before, n=limit + 1, pv=PREVIEW_CHARS)
        rows, nxt = _page(rows, limit)
        return [_item(r) for r in rows], nxt

    def get_day(self, day: str, limit: int, before: int | None) -> tuple[list[dict], int | None]:
        rows = self._all(f"SELECT {_LIST} FROM message m WHERE m.day=:d AND m.shown=1 AND (:b IS NULL OR m.seq < :b) "
                         "ORDER BY m.seq DESC LIMIT :n", d=day, b=before, n=limit + 1, pv=PREVIEW_CHARS)
        rows, nxt = _page(rows, limit)
        return [_item(r) for r in rows], nxt

    def list_days(self) -> list[dict]:
        rows = self._all("SELECT day, min(seq), max(seq), count(*) FROM message WHERE shown=1 GROUP BY day ORDER BY day DESC")
        return [{"day": r[0], "first": r[1], "last": r[2], "n": r[3]} for r in rows]

    def list_sessions(self) -> list[dict]:
        """Each session with its shown-message count and the days it spoke on, most recently active first."""
        rows = self._all("SELECT m.session_id, s.title, m.day, count(*), (SELECT cwd FROM message c WHERE c.session_id = m.session_id "
                         "AND c.cwd <> '' ORDER BY c.ts LIMIT 1) FROM message m LEFT JOIN session s ON s.session_id = m.session_id "
                         "WHERE m.shown = 1 AND m.session_id <> '' GROUP BY m.session_id, m.day ORDER BY m.session_id, m.day")
        out: dict[str, dict] = {}
        for sid, title, day, n, cwd in rows:
            s = out.setdefault(sid, {"session_id": sid, "title": title, "carpeta": cwd or "", "n": 0, "dias": []})
            s["n"] += n
            s["dias"].append(day)
        return sorted(out.values(), key=lambda s: (s["dias"][-1], s["n"]), reverse=True)

    def list_pending(self, kind: str | None, open_only: bool, limit: int) -> list[dict]:
        rows = self._all("SELECT id, kind, grp, closed, since, data, board_version FROM pending_row "
                         "WHERE (:k IS NULL OR kind=:k) AND (:o = 0 OR closed = 0) ORDER BY since DESC, id LIMIT :n",
                         k=kind, o=1 if open_only else 0, n=limit)
        return [self._pending(r) for r in rows]

    def get_row(self, id: str) -> dict | None:
        rows = self._all("SELECT id, kind, grp, closed, since, data, board_version FROM pending_row WHERE id=:i", i=id)
        return self._pending(rows[0]) if rows else None

    @staticmethod
    def _pending(r) -> dict:
        return {"id": r[0], "kind": r[1], "grp": r[2], "closed": bool(r[3]), "since": r[4], "data": json.loads(r[5]), "board_version": r[6]}

    def list_cards(self, limit: int) -> list[dict]:
        rows = self._all("SELECT id, estado, data FROM card_state ORDER BY id LIMIT :n", n=limit)
        return [{"id": r[0], "estado": r[1], "data": json.loads(r[2])} for r in rows]

    def status(self) -> dict:
        n = self._all("SELECT count(*), count(*) FILTER (WHERE shown=1) FROM message")[0]
        states = {r[0]: {"watermark": r[1], "updated_at": r[2], "last_ms": r[3], "last_error": r[4]}
                  for r in self._all("SELECT name, watermark, updated_at, last_ms, last_error FROM projection_state")}
        mark = states.get("messages", {}).get("watermark")
        return {"messages": n[0], "shown": n[1], "watermark": int(mark) if mark not in (None, "") else None,
                "schema_version": user_version(self.engine), "projections": states}
