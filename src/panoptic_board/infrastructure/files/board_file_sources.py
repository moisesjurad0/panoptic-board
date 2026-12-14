"""The public `board.json` as a source of pending rows (decisions and actions) and of card states."""
from __future__ import annotations

from pathlib import Path

from ... import model, store
from ...application.ports import PendingSnapshot


class BoardFilePending:
    def __init__(self, board):
        self.board = Path(board)

    def read(self) -> PendingSnapshot:
        data = store.load(self.board)
        rows = []
        for kind, section in model.ROW_SECTIONS.items():
            for row in data.get(section, []):
                rows.append({"id": row["id"], "kind": kind, "grp": row.get("group"), "closed": bool(row.get("closed")),
                             "since": row.get("since"), "data": row})
        return PendingSnapshot(str(data.get("version", "")), rows)


class BoardFileCards:
    def __init__(self, board):
        self.board = Path(board)

    def read(self) -> list[dict]:
        data = store.load(self.board)
        return [{"id": c["id"], "estado": c.get("status"), "data": c} for c in data.get("cards", [])]
