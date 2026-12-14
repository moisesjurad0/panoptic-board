"""The public board file as a source of pending rows and cards."""
from panoptic_board import model, store
from panoptic_board.infrastructure.files.board_file_sources import BoardFileCards, BoardFilePending

NOW = "2026-03-02 10:00"


def test_decisions_and_actions_become_pending_rows(tmp_path):
    b = model.new_board("T")
    model.add_row(b, "decision", "DB-INDEX", "API", "Add the index?", "2026-03-01", recommendation="yes")
    model.add_row(b, "action", "ROTATE", "OPS", "Rotate the key.", "2026-03-01")
    model.add_row(b, "decision", "OLD", "API", "Old one?", "2026-02-01")
    model.close(b, "OLD", "done", NOW, ["commit:abc123"])
    store.save(tmp_path / "board.json", b, NOW)
    snap = BoardFilePending(tmp_path / "board.json").read()
    by_id = {r["id"]: r for r in snap.rows}
    assert by_id["DB-INDEX"]["kind"] == "decision" and by_id["DB-INDEX"]["closed"] is False and by_id["DB-INDEX"]["grp"] == "API"
    assert by_id["ROTATE"]["kind"] == "action" and by_id["OLD"]["closed"] is True
    assert by_id["DB-INDEX"]["data"]["question"] == "Add the index?" and by_id["DB-INDEX"]["since"] == "2026-03-01"
    assert snap.version == "1"


def test_cards_become_card_states(tmp_path):
    b = model.new_board("T")
    model.set_card(b, "K-1", "wip", NOW, title="Uno")
    store.save(tmp_path / "board.json", b, NOW)
    [card] = BoardFileCards(tmp_path / "board.json").read()
    assert card["id"] == "K-1" and card["estado"] == "wip" and card["data"]["title"] == "Uno"
