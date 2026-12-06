"""The rules of the loop: a question is not an order, a «go» starts work, and only evidence closes it."""
import pytest

from panoptic_board import model
from panoptic_board.model import BoardError

TODAY = "2026-03-02"
NOW = "2026-03-02 10:00"


@pytest.fixture
def board():
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the composite index now?", TODAY,
                  recommendation="Yes: the slow query is 80 % of p95.")
    model.add_row(b, "action", "ROTATE-KEY", "ORBIT-API", "Rotate the staging API key in the vault.", TODAY)
    return b


def test_new_board_is_empty_and_valid():
    b = model.new_board("Orbit")
    assert b["title"] == "Orbit"
    assert b["version"] == 0
    for section in model.SECTIONS:
        assert b[section] == []
    model.validate(b)


def test_added_rows_start_open(board):
    assert model.state(model.find(board, "DB-INDEX")) == "open"
    assert model.state(model.find(board, "ROTATE-KEY")) == "open"


def test_add_rejects_a_duplicate_id(board):
    with pytest.raises(BoardError, match="already exists"):
        model.add_row(board, "action", "DB-INDEX", "ORBIT-API", "again", TODAY)


@pytest.mark.parametrize("bad", ["", "lower-case", "HAS SPACE", "-LEADING"])
def test_add_rejects_a_malformed_id(board, bad):
    with pytest.raises(BoardError, match="id"):
        model.add_row(board, "action", bad, "ORBIT-API", "x", TODAY)


def test_add_rejects_an_unknown_kind(board):
    with pytest.raises(BoardError, match="kind"):
        model.add_row(board, "wish", "NEW-ONE", "ORBIT-API", "x", TODAY)


def test_add_requires_a_question(board):
    with pytest.raises(BoardError, match="question"):
        model.add_row(board, "decision", "EMPTY-Q", "ORBIT-API", "  ", TODAY)


def test_go_moves_a_decision_to_running_without_closing_it(board):
    model.go(board, "DB-INDEX", NOW)
    row = model.find(board, "DB-INDEX")
    assert model.state(row) == "running"
    assert row["running_since"] == NOW
    assert "closed" not in row


def test_go_only_applies_to_decisions(board):
    with pytest.raises(BoardError, match="decision"):
        model.go(board, "ROTATE-KEY", NOW)


def test_a_decision_cannot_close_without_evidence(board):
    with pytest.raises(BoardError, match="evidence"):
        model.close(board, "DB-INDEX", "done", NOW)
    assert model.state(model.find(board, "DB-INDEX")) == "open"


@pytest.mark.parametrize("ev", ["commit:4f2a9c1", "pr:42", "run:1187", "https://example.com/build/7"])
def test_a_decision_closes_with_evidence(board, ev):
    model.close(board, "DB-INDEX", "Index created.", NOW, evidence=[ev])
    row = model.find(board, "DB-INDEX")
    assert model.state(row) == "closed"
    assert row["closed"] == {"at": NOW, "text": "Index created.", "evidence": [ev]}


@pytest.mark.parametrize("ev", ["abc", "commit:", "ftp://x", "commit:has space"])
def test_malformed_evidence_is_rejected(board, ev):
    with pytest.raises(BoardError, match="evidence"):
        model.close(board, "DB-INDEX", "x", NOW, evidence=[ev])


def test_an_action_closes_on_the_humans_word(board):
    model.close(board, "ROTATE-KEY", "Done, rotated.", NOW)
    assert model.state(model.find(board, "ROTATE-KEY")) == "closed"


def test_closing_twice_fails(board):
    model.close(board, "ROTATE-KEY", "Done.", NOW)
    with pytest.raises(BoardError, match="already closed"):
        model.close(board, "ROTATE-KEY", "Again.", NOW)


def test_note_appends_and_keeps_the_state(board):
    model.note(board, "DB-INDEX", "Measured: 1.9 s p95.", NOW, evidence=["run:77"])
    model.note(board, "DB-INDEX", "Second look.", NOW)
    row = model.find(board, "DB-INDEX")
    assert [n["text"] for n in row["notes"]] == ["Measured: 1.9 s p95.", "Second look."]
    assert row["notes"][0]["evidence"] == ["run:77"]
    assert model.state(row) == "open"


def test_unknown_row_is_an_error(board):
    with pytest.raises(BoardError, match="NOPE"):
        model.note(board, "NOPE", "x", NOW)


def test_board_line_counts_what_waits_on_whom(board):
    model.add_row(board, "decision", "CACHE-TTL", "ORBIT-WEB", "Lower the cache TTL?", TODAY)
    model.go(board, "CACHE-TTL", NOW)
    board["inbox"].append({"id": "IN-1", "from": "scout", "date": TODAY, "text": "Report ready."})
    assert model.board_line(board) == {"decisions": 1, "running": 1, "actions": 1, "inbox": 1}


def test_inbox_read_marks_only_that_message(board):
    board["inbox"] += [{"id": "IN-1", "from": "a", "date": TODAY, "text": "x"},
                       {"id": "IN-2", "from": "b", "date": TODAY, "text": "y"}]
    model.read_inbox(board, "IN-1", NOW)
    assert board["inbox"][0]["read"] == NOW
    assert "read" not in board["inbox"][1]
    assert model.board_line(board)["inbox"] == 1


def test_card_set_creates_and_moves_a_card(board):
    model.set_card(board, "ORBIT-API", "wip", NOW, title="Orbit API", note="Two rows open.")
    card = model.find_card(board, "ORBIT-API")
    assert card == {"id": "ORBIT-API", "title": "Orbit API", "status": "wip", "note": "Two rows open.", "status_since": NOW,
                    "updated": NOW}
    model.set_card(board, "ORBIT-API", "done", NOW)
    assert model.find_card(board, "ORBIT-API")["status"] == "done"


def test_card_set_rejects_an_unknown_status(board):
    with pytest.raises(BoardError, match="status"):
        model.set_card(board, "ORBIT-API", "maybe", NOW, title="Orbit API")


def test_a_new_card_needs_a_title(board):
    with pytest.raises(BoardError, match="title"):
        model.set_card(board, "NEW-CARD", "todo", NOW)


@pytest.mark.parametrize("status,column", [("todo", "todo"), ("wip", "wip"), ("waiting", "stopped"),
                                           ("blocked", "stopped"), ("deferred", "stopped"),
                                           ("done", "done"), ("dropped", "done")])
def test_every_status_falls_in_one_column(status, column):
    assert model.column_of(status) == column


def test_mismatch_wip_card_with_no_live_rows(board):
    model.set_card(board, "ORBIT-WEB", "wip", NOW, title="Orbit web")
    issues = model.mismatches(board, NOW)
    assert ("ORBIT-WEB", "wip-without-rows") in [(i["card"], i["kind"]) for i in issues]


def test_mismatch_open_card_whose_rows_are_all_closed(board):
    model.set_card(board, "ORBIT-API", "wip", NOW, title="Orbit API")
    model.close(board, "DB-INDEX", "ok", NOW, evidence=["pr:9"])
    model.close(board, "ROTATE-KEY", "ok", NOW)
    kinds = [i["kind"] for i in model.mismatches(board, NOW)]
    assert "all-rows-closed" in kinds


def test_mismatch_running_for_more_than_a_day(board):
    model.set_card(board, "ORBIT-API", "wip", NOW, title="Orbit API")
    model.go(board, "DB-INDEX", "2026-02-28 09:00")
    issues = model.mismatches(board, NOW)
    assert any(i["kind"] == "running-too-long" and i["row"] == "DB-INDEX" for i in issues)


def test_a_consistent_board_has_no_mismatches(board):
    model.set_card(board, "ORBIT-API", "wip", NOW, title="Orbit API")
    assert model.mismatches(board, NOW) == []


def test_validate_rejects_a_closed_decision_without_evidence(board):
    model.find(board, "DB-INDEX")["closed"] = {"at": NOW, "text": "x", "evidence": []}
    with pytest.raises(BoardError, match="evidence"):
        model.validate(board)


def test_validate_rejects_duplicate_ids_across_sections(board):
    board["actions"].append(dict(board["decisions"][0]))
    with pytest.raises(BoardError, match="duplicate"):
        model.validate(board)
