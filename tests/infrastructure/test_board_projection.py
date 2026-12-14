"""The open questions/actions and the card states are projected so an agent can list them without reading the page."""
import json

import pytest

from panoptic_board.application.ports import PendingSnapshot
from panoptic_board.infrastructure.sqlite import engine as eng
from panoptic_board.infrastructure.sqlite.ingest import Indexer
from panoptic_board.infrastructure.sqlite.message_index import SqliteMessageIndex

from feedkit import T0


class Pending:
    def __init__(self, rows, version="v1"):
        self.snap = PendingSnapshot(version, rows)

    def read(self):
        return self.snap


class Cards:
    def __init__(self, cards):
        self.cards = cards

    def read(self):
        return self.cards


ROWS = [
    {"id": "DB-INDEX", "kind": "decision", "grp": "API", "closed": False, "since": "2026-12-01", "data": {"q": "¿Indexo?", "reco": "sí"}},
    {"id": "OLD-ONE", "kind": "decision", "grp": "API", "closed": True, "since": "2026-11-01", "data": {"q": "viejo"}},
    {"id": "ROTATE", "kind": "action", "grp": "OPS", "closed": False, "since": "2026-12-05", "data": {"q": "rota la llave"}},
]
CARDS = [{"id": "K-1", "estado": "wip", "data": {"titulo": "uno"}}, {"id": "K-2", "estado": "done", "data": {"titulo": "dos"}}]


@pytest.fixture
def index(db_path, feeds):
    feeds.write(1)
    Indexer(db_path, feeds.source, clock=lambda: T0, pending=Pending(ROWS), cards=Cards(CARDS)).run()
    e = eng.open_readonly(db_path)
    yield SqliteMessageIndex(e)
    e.dispose()


def test_open_rows_of_a_kind(index):
    rows = index.list_pending(kind="decision", open_only=True, limit=50)
    assert [r["id"] for r in rows] == ["DB-INDEX"] and rows[0]["data"]["reco"] == "sí" and rows[0]["closed"] is False


def test_all_rows_including_closed(index):
    assert {r["id"] for r in index.list_pending(None, False, 50)} == {"DB-INDEX", "OLD-ONE", "ROTATE"}
    assert {r["id"] for r in index.list_pending("action", True, 50)} == {"ROTATE"}


def test_a_row_by_id_with_its_whole_data(index):
    row = index.get_row("ROTATE")
    assert row["kind"] == "action" and row["data"] == {"q": "rota la llave"} and row["board_version"] == "v1"
    assert index.get_row("NOPE") is None


def test_cards(index):
    assert [c["id"] for c in index.list_cards(50)] == ["K-1", "K-2"]
    assert index.list_cards(1)[0]["data"] == {"titulo": "uno"}


def test_a_second_run_replaces_the_projection_not_appends(db_path, feeds):
    feeds.write(1)
    Indexer(db_path, feeds.source, clock=lambda: T0, pending=Pending(ROWS), cards=Cards(CARDS)).run()
    Indexer(db_path, feeds.source, clock=lambda: T0, pending=Pending(ROWS[:1], "v2"), cards=Cards([])).run(mode="incremental")
    e = eng.open_readonly(db_path)
    ix = SqliteMessageIndex(e)
    assert [r["id"] for r in ix.list_pending(None, False, 50)] == ["DB-INDEX"] and ix.list_cards(50) == []
    e.dispose()


def test_without_sources_the_tables_stay_empty(db_path, feeds):
    feeds.write(1)
    Indexer(db_path, feeds.source, clock=lambda: T0).run()
    e = eng.open_readonly(db_path)
    ix = SqliteMessageIndex(e)
    assert ix.list_pending(None, False, 50) == [] and ix.list_cards(50) == []
    e.dispose()
