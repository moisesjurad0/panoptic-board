"""The board commands: each one names the row it moves, and runs through the store's single `mutate`."""
import pytest

from panoptic_board.application.commands import board as commands
from panoptic_board.domain.board import model
from panoptic_board.domain.board.model import BoardError

NOW, TODAY = "2026-03-02 10:00", "2026-03-02"


class FakeStore:
    """Applies the change to an in-memory board the way the real store does: one call, then the target and the `added` flag are known."""

    def __init__(self, board=None):
        self.board = board or model.new_board("t")
        self.calls = []

    def mutate(self, change, *, target, now, added=False, removed=False, upsert=False):
        self.calls.append((target, now, added))
        change(self.board)
        return self.board

    def load(self):
        return self.board


@pytest.fixture
def store():
    s = FakeStore()
    model.add_row(s.board, "decision", "DB-INDEX", "ORBIT", "Add the index?", "2026-03-01")
    model.add_row(s.board, "action", "ROTATE-KEY", "ORBIT", "Rotate it.", "2026-03-01")
    s.board["inbox"].append({"id": "IN-1", "text": "hi"})
    return s


def test_add_row_appends_one_row_and_says_it_was_added(store):
    commands.handle(commands.AddRow("decision", "NEW-1", "ORBIT", " Q? ", recommendation="yes", context="c", doc=None), store, now=NOW)
    assert store.calls[-1] == ("NEW-1", NOW, True)
    assert model.find(store.board, "NEW-1")["question"] == "Q?" and model.find(store.board, "NEW-1")["since"] == TODAY


def test_a_duplicate_id_is_refused_by_the_model_and_nothing_else_happens(store):
    with pytest.raises(BoardError):
        commands.handle(commands.AddRow("action", "DB-INDEX", "ORBIT", "again"), store, now=NOW)


def test_note_go_and_close_name_their_row(store):
    commands.handle(commands.NoteRow("DB-INDEX", "Measured.", evidence=("commit:abc1234",)), store, now=NOW)
    commands.handle(commands.GoRow("DB-INDEX"), store, now=NOW)
    commands.handle(commands.CloseRow("DB-INDEX", "Done.", evidence=("pr:12",)), store, now=NOW)
    assert [c[0] for c in store.calls] == ["DB-INDEX"] * 3 and not any(c[2] for c in store.calls)
    row = model.find(store.board, "DB-INDEX")
    assert row["notes"][0]["evidence"] == ["commit:abc1234"] and row["running_since"] == NOW and row["closed"]["text"] == "Done."


def test_closing_a_decision_without_evidence_is_refused(store):
    with pytest.raises(BoardError, match="evidence"):
        commands.handle(commands.CloseRow("DB-INDEX", "Done."), store, now=NOW)


def test_set_card_creates_a_card_once_and_moves_it_after(store):
    commands.handle(commands.SetCard("ORBIT", "wip", title="Orbit"), store, now=NOW)
    commands.handle(commands.SetCard("ORBIT", "blocked", blocker=("person", "Ana")), store, now=NOW)
    assert [c[2] for c in store.calls] == [True, False]
    assert model.find_card(store.board, "ORBIT")["blocker"] == {"kind": "person", "by": "Ana"}


def test_star_unstar_drop_and_read_work_on_their_section(store):
    commands.handle(commands.Star("inbox", "IN-1", True), store, now=NOW)
    assert model.find_in(store.board, "inbox", "IN-1")["star"] is True
    commands.handle(commands.Star("inbox", "IN-1", False), store, now=NOW)
    assert "star" not in model.find_in(store.board, "inbox", "IN-1")
    commands.handle(commands.MarkRead("inbox", "IN-1"), store, now=NOW)
    assert model.find_in(store.board, "inbox", "IN-1")["read"] == NOW
    commands.handle(commands.Drop("inbox", "IN-1"), store, now=NOW)
    assert store.board["inbox"] == []


def test_an_unknown_command_is_refused():
    with pytest.raises(BoardError, match="unknown command"):
        commands.handle(object(), FakeStore(), now=NOW)
