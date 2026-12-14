"""QueueAnswer and MarkDelivered, over a log that lives in memory: the handlers hold the rules, the file only holds the lines."""
import contextlib

import pytest

from panoptic_board.application.commands.outbox import MarkDelivered, QueueAnswer, handle_mark_delivered, handle_queue_answer
from panoptic_board.domain.outbox.answer import InvalidAnswer

NOW, LATER = "2026-03-02 10:00", "2026-03-02 10:05"


class MemoryLog:
    def __init__(self):
        self.lines, self.opened, self.depth = [], 0, 0

    @contextlib.contextmanager
    def transaction(self):
        self.opened += 1
        self.depth += 1
        assert self.depth == 1, "two transactions at once"
        try:
            yield self
        finally:
            self.depth -= 1

    def events(self):
        return list(self.lines)

    def append(self, event):
        self.lines.append(event)


def test_a_new_answer_is_appended_inside_one_transaction():
    log = MemoryLog()
    assert handle_queue_answer(QueueAnswer("m-12345678", "DB-INDEX", " go "), log, NOW) is True
    assert log.lines == [{"ev": "queued", "msg_id": "m-12345678", "row": "DB-INDEX", "text": "go", "at": NOW}] and log.opened == 1


def test_the_same_msg_id_adds_nothing():
    log = MemoryLog()
    handle_queue_answer(QueueAnswer("m-12345678", "DB-INDEX", "go"), log, NOW)
    assert handle_queue_answer(QueueAnswer("m-12345678", "DB-INDEX", "other"), log, LATER) is False
    assert len(log.lines) == 1


def test_a_bad_answer_is_refused_before_anything_is_opened_or_written():
    log = MemoryLog()
    with pytest.raises(InvalidAnswer):
        handle_queue_answer(QueueAnswer("short", "DB-INDEX", "go"), log, NOW)
    assert log.lines == [] and log.opened == 0


def test_delivery_marks_only_the_answers_still_queued_and_reports_them():
    log = MemoryLog()
    for mid in ("m-aaaaaaaa", "m-bbbbbbbb"):
        handle_queue_answer(QueueAnswer(mid, "A-1", "go"), log, NOW)
    first = handle_mark_delivered(MarkDelivered(("m-aaaaaaaa", "m-aaaaaaaa", "m-unknown00"), by="agent"), log, LATER)
    assert first == ["m-aaaaaaaa"]
    assert handle_mark_delivered(MarkDelivered(("m-aaaaaaaa", "m-bbbbbbbb"), by="agent"), log, LATER) == ["m-bbbbbbbb"]
    assert [e["ev"] for e in log.lines] == ["queued", "queued", "delivered", "delivered"]
