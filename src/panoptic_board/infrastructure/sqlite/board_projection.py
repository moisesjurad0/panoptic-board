"""Pending rows and card states: replaced whole on each run (a few hundred rows), never appended."""
from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.engine import Connection


def replace_pending(con: Connection, snapshot) -> int:
    con.execute(text("DELETE FROM pending_row"))
    rows = [{"id": str(r["id"]), "kind": str(r["kind"]), "grp": r.get("grp"), "closed": 1 if r.get("closed") else 0,
             "since": r.get("since"), "data": json.dumps(r.get("data", {}), ensure_ascii=False), "v": snapshot.version}
            for r in snapshot.rows]
    if rows:
        con.execute(text("INSERT OR REPLACE INTO pending_row (id, kind, grp, closed, since, data, board_version) "
                         "VALUES (:id, :kind, :grp, :closed, :since, :data, :v)"), rows)
    return len(rows)


def replace_cards(con: Connection, cards: list[dict]) -> int:
    con.execute(text("DELETE FROM card_state"))
    rows = [{"id": str(c["id"]), "estado": c.get("estado"), "data": json.dumps(c.get("data", {}), ensure_ascii=False)} for c in cards]
    if rows:
        con.execute(text("INSERT OR REPLACE INTO card_state (id, estado, data) VALUES (:id, :estado, :data)"), rows)
    return len(rows)
