"""The answers tray: an append-only file of what the human sent from the page, and of its delivery to an agent."""
import pytest

from panoptic_board import tray

NOW = "2026-03-02 10:00"
LATER = "2026-03-02 10:05"


@pytest.fixture
def path(tmp_path):
    return tmp_path / "board.answers.jsonl"


def test_the_tray_lives_next_to_the_board(tmp_path):
    assert tray.path_for(tmp_path / "board.json") == tmp_path / "board.answers.jsonl"


def test_an_answer_is_queued_once(path):
    assert tray.enqueue(path, "m-12345678", "DB-INDEX", " go ", NOW) is True
    assert tray.enqueue(path, "m-12345678", "DB-INDEX", "go", NOW) is False
    assert tray.states(path) == {"m-12345678": {"row": "DB-INDEX", "text": "go", "state": "queued", "received": NOW}}
    assert len(path.read_text().splitlines()) == 1


@pytest.mark.parametrize("msg_id, row, text", [
    ("short", "DB-INDEX", "go"),
    ("m-12345678", "db index", "go"),
    ("m-12345678", "DB-INDEX", "   "),
    ("m-12345678", "DB-INDEX", "x" * 4001),
    (None, "DB-INDEX", "go"),
])
def test_a_malformed_answer_is_refused_and_nothing_is_written(path, msg_id, row, text):
    with pytest.raises(ValueError):
        tray.enqueue(path, msg_id, row, text, NOW)
    assert not path.exists()


def test_delivery_is_recorded_once_and_only_for_queued_answers(path):
    tray.enqueue(path, "m-12345678", "DB-INDEX", "go", NOW)
    tray.enqueue(path, "m-87654321", "ROTATE-KEY", "done", NOW)
    assert tray.mark_delivered(path, ["m-12345678", "m-unknown00"], LATER, by="builder") == ["m-12345678"]
    assert tray.mark_delivered(path, ["m-12345678"], "2026-03-02 11:00") == []
    state = tray.states(path)["m-12345678"]
    assert (state["state"], state["delivered"], state["by"]) == ("delivered", LATER, "builder")
    assert [q["msg_id"] for q in tray.queued(path)] == ["m-87654321"]


def test_a_broken_line_is_skipped(path):
    tray.enqueue(path, "m-12345678", "DB-INDEX", "go", NOW)
    with path.open("a") as fh:
        fh.write("{not json\n")
    assert list(tray.states(path)) == ["m-12345678"]


def test_a_missing_tray_is_empty(path):
    assert tray.states(path) == {} and tray.queued(path) == []
