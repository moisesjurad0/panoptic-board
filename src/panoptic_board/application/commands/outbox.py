"""The commands on the answers: QueueAnswer (the page sent one) and MarkDelivered (an agent read some).

The handlers hold the rules; the log only holds the lines and takes the turn: everything a handler reads and writes happens
inside one `transaction()`, so two writers never both believe an answer is new.
"""
from __future__ import annotations

from dataclasses import dataclass

from panoptic_board.application.ports import AnswerLog
from panoptic_board.domain.outbox.answer import Answer, fold


@dataclass(frozen=True)
class QueueAnswer:
    msg_id: str
    row: str
    text: str


@dataclass(frozen=True)
class MarkDelivered:
    msg_ids: tuple[str, ...]
    by: str = ""


def handle_queue_answer(cmd: QueueAnswer, log: AnswerLog, now: str) -> bool:
    """True when the answer is new, False when this msg_id was already received (nothing is written then)."""
    answer = Answer.queue(cmd.msg_id, cmd.row, cmd.text, now)       # refused before the log is even opened
    with log.transaction() as tx:
        if answer.msg_id in fold(tx.events()):
            return False
        tx.append({"ev": "queued", "msg_id": answer.msg_id, "row": answer.row, "text": answer.text, "at": now})
    return True


def handle_mark_delivered(cmd: MarkDelivered, log: AnswerLog, now: str) -> list[str]:
    """Only an answer still queued changes state: the first delivery stands. Returns the ids it marked."""
    done: list[str] = []
    with log.transaction() as tx:
        current = fold(tx.events())
        for mid in cmd.msg_ids:
            if current.get(mid) is not None and current[mid].state == "queued" and mid not in done:
                tx.append({"ev": "delivered", "msg_id": mid, "by": cmd.by, "at": now})
                done.append(mid)
    return done
